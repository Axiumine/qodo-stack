#!/usr/bin/python3
"""The thinking budget of a queue with think_reserve_tokens: context - prompt - reserve, and nothing when that cannot be known.

The LIGHT mock is the model server: 8192 tokens of context, a prompt of 100 tokens."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from helpers import DispatcherTestCase, chat_body, http, sse_content, text

import think_budget
from config import ConfigError, parse_config

MESSAGE = "\nThe thinking budget is used up.\n"
SET = 'dispatcher_think_budget_total{queue="LIGHT",result="set"}'
REACHED = 'dispatcher_think_budget_reached_total{queue="LIGHT"}'


def result_metric(result):
    return f'dispatcher_think_budget_total{{queue="LIGHT",result="{result}"}}'


class Config(unittest.TestCase):
    def cfg(self, **queue):
        q = {"upstream": "http://127.0.0.1:1", "models": ["a"], **queue}
        return parse_config({"auth": {"key_files": ["/k"]}, "queues": {"A": q}})

    def test_off_unless_set(self):
        q = self.cfg().queues["A"]
        self.assertEqual((q.think_reserve_tokens, q.think_reserve_message), (None, ""))
        self.assertIsNone(self.cfg(think_reserve_tokens=None).queues["A"].think_reserve_tokens)
        self.assertEqual(self.cfg(think_reserve_tokens=2048).queues["A"].think_reserve_tokens, 2048)

    def test_wrong_values_are_refused(self):
        for bad in ({"think_reserve_tokens": 0}, {"think_reserve_tokens": -1}, {"think_reserve_tokens": 1.5}, {"think_reserve_tokens": "2048"},
                    {"think_reserve_tokens": True}, {"think_reserve_message": 3}, {"think_reserve_message": "x" * 501}):
            with self.assertRaises(ConfigError, msg=str(bad)):
                self.cfg(**bad)


class BudgetCase(DispatcherTestCase):
    async def boot_budget(self, reserve=1000, message=MESSAGE, **queue):
        return await self.boot({"queues": {"LIGHT": {"think_reserve_tokens": reserve, "think_reserve_message": message, **queue}}})

    async def send(self, content="A", model="light", stream=False, **extra):
        r = await self.chat(model, content, body=chat_body(model, content, stream, **extra))
        self.assertEqual(r.status, 200, r.body)
        return r

    def sent(self):
        return self.light.records[-1]["request"]

    async def count(self, name):
        return (await self.metrics()).get(name, 0)

    def assert_untouched(self):
        self.assertNotIn("reasoning_budget_tokens", self.sent())
        self.assertNotIn("reasoning_budget_message", self.sent())


class Budget(BudgetCase):
    async def test_a_queue_without_a_reserve_is_as_before(self):
        await self.boot()
        await self.send()
        self.assert_untouched()
        self.assertEqual(self.light.counts, [])
        self.assertFalse([k for k in await self.metrics() if k.startswith("dispatcher_think")])

    async def test_the_budget_is_the_context_without_the_prompt_and_the_reserve(self):
        await self.boot_budget(max_tokens=32768)
        self.assertEqual(await self.count(SET), 0, "the series exists before the first request")
        self.assertIn(SET, await self.metrics())
        await self.send()
        self.assertEqual(self.sent()["reasoning_budget_tokens"], 8192 - 100 - 1000)
        self.assertEqual(self.sent()["reasoning_budget_message"], MESSAGE)
        self.assertEqual(self.sent()["max_tokens"], 32768, "the answer length is not changed")
        self.assertEqual(self.light.counts[0]["messages"], self.sent()["messages"])
        self.assertIn("model=light", self.light.props_asked)
        self.assertEqual(self.light.bad_auth, 0)
        self.assertEqual(await self.count(SET), 1)

    async def test_an_answer_length_shorter_than_the_context_is_the_limit(self):
        await self.boot_budget(max_tokens=32768)
        await self.send(max_tokens=3000)
        self.assertEqual(self.sent()["reasoning_budget_tokens"], 2000)
        await self.send(max_tokens=3000, n_predict=2500)          # llama-server prefers n_predict
        self.assertEqual(self.sent()["reasoning_budget_tokens"], 1500)
        await self.send(max_completion_tokens=2000)
        self.assertEqual(self.sent()["reasoning_budget_tokens"], 1000)

    async def test_the_model_name_of_the_upstream_is_asked_about(self):
        await self.boot_budget(upstream_model="org/real model")
        await self.send()
        self.assertEqual(self.light.counts[0]["model"], "org/real model")
        self.assertIn("model=org%2Freal%20model", self.light.props_asked)

    async def test_without_a_message_only_the_number_is_set(self):
        await self.boot_budget(message="")
        await self.send()
        self.assertIn("reasoning_budget_tokens", self.sent())
        self.assertNotIn("reasoning_budget_message", self.sent())

    async def test_a_budget_the_caller_chose_is_kept(self):
        await self.boot_budget()
        for field in ("reasoning_budget_tokens", "thinking_budget_tokens"):
            await self.send(**{field: -1})
            self.assertEqual(self.sent()[field], -1)
            self.assertNotIn("reasoning_budget_message", self.sent())
        self.assertEqual(self.light.counts, [])
        self.assertEqual(await self.count(result_metric("caller")), 2)

    async def test_nothing_is_set_when_nothing_would_be_left(self):
        await self.boot_budget()
        self.light.input_tokens = 8192 - 1000
        await self.send()
        self.assert_untouched()
        self.assertEqual(await self.count(result_metric("no_room")), 1)

    async def test_raw_completions_are_not_looked_at(self):
        await self.boot_budget()
        r = await http("POST", "/v1/completions", key=self.key, body=json.dumps({"model": "light", "prompt": "A"}).encode())
        self.assertEqual(r.status, 200, r.body)
        self.assert_untouched()
        self.assertEqual(self.light.counts, [])


class Failures(BudgetCase):
    async def unchanged(self):
        await self.send()
        self.assert_untouched()
        self.assertEqual(await self.count(result_metric("count_failed")), 1)
        self.assertEqual(await self.count(SET), 0)

    async def test_a_server_that_cannot_count(self):
        await self.boot_budget()
        self.light.input_tokens = None
        await self.unchanged()

    async def test_a_count_that_makes_no_sense(self):
        await self.boot_budget()
        self.light.input_tokens = "many"
        await self.unchanged()

    async def test_a_context_that_is_not_told(self):
        await self.boot_budget()
        self.light.n_ctx = 0                    # what a router answers about itself
        await self.unchanged()

    async def test_a_count_that_does_not_come_back(self):
        await self.boot_budget()
        self.light.count_delay = 1.0
        with mock.patch.object(think_budget, "COUNT_TIMEOUT_S", 0.2):
            await self.unchanged()

    async def test_a_server_that_is_gone_fails_as_without_a_budget(self):
        await self.boot_budget()
        await self.light.stop()
        self.started.remove(self.light)
        r = await self.chat("light", text("A"))
        self.assertIn(r.status, (502, 503), r.body)


class Reached(BudgetCase):
    async def test_an_answer_whose_thinking_was_closed_by_the_engine_is_counted(self):
        await self.boot_budget()
        r = await self.send("B [forced=1]")
        self.assertIn(MESSAGE.strip(), r.json()["choices"][0]["message"]["reasoning_content"], "the answer is relayed as it is")
        await self.send("A")
        self.assertEqual(await self.count(REACHED), 1)

    async def test_a_streamed_answer_is_passed_through_and_not_counted(self):
        await self.boot_budget()
        r = await self.send("A", stream=True)
        self.assertEqual(sse_content(r.body), "answer to A")
        self.assertEqual(self.sent()["reasoning_budget_tokens"], 4096 - 1000, "max_tokens of the queue is the limit")
        self.assertEqual(await self.count(REACHED), 0)

    def test_what_is_seen_in_an_answer(self):
        def answer(**message):
            return json.dumps({"choices": [{"message": message}]}).encode()
        self.assertTrue(think_budget.reached(answer(reasoning_content="x" + MESSAGE, content="y"), MESSAGE))
        self.assertTrue(think_budget.reached(answer(content="x" + MESSAGE), MESSAGE), "a server that does not split the thinking off")
        self.assertFalse(think_budget.reached(answer(reasoning_content="x", content=MESSAGE), MESSAGE), "quoted in the answer only")
        self.assertFalse(think_budget.reached(answer(reasoning_content="x"), ""))
        for junk in (b"", b"[]", b'{"choices": []}', b'{"choices": [{"message": null}]}'):
            self.assertFalse(think_budget.reached(junk, MESSAGE), junk)


if __name__ == "__main__":
    unittest.main()
