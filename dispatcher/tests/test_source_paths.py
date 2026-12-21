"""Repository and pull request in the request path: /r/<owner>/<repo>/<number>/v1/chat/completions."""

from __future__ import annotations

import asyncio
import unittest

from helpers import DispatcherTestCase, text

import dispatcher as dispatcher_module

PATH = "/r/example-org/{repo}/{pr}/v1/chat/completions"


class SourcePaths(DispatcherTestCase):
    async def chat_for(self, repo, pr, tag, **kw):
        return await self.chat("light", text(tag), path=PATH.format(repo=repo, pr=pr), **kw)

    async def test_the_path_is_taken_out_and_the_model_gets_a_plain_request(self):
        await self.boot({"source_paths": True})
        r = await self.chat_for("example-repo", 7, "P")
        self.assertEqual(r.status, 200)
        self.assertEqual(self.light.starts, ["P"])

    async def test_each_repository_is_a_client_of_its_own(self):
        await self.boot({"source_paths": True})
        await self.chat_for("alpha", 1, "A", client="ci:pr-agent")
        await self.chat_for("beta", 2, "B", client="ci:pr-agent")
        m = await self.metrics()
        self.assertEqual(m['dispatcher_client_requests_total{queue="LIGHT",client="ci:example-org/alpha",outcome="served"}'], 1)
        self.assertEqual(m['dispatcher_client_requests_total{queue="LIGHT",client="ci:example-org/beta",outcome="served"}'], 1)

    async def test_each_repository_has_its_own_last_request_time(self):
        await self.boot({"source_paths": True})
        await self.chat_for("alpha", 1, "A", client="ci:pr-agent")
        m = await self.metrics()
        self.assertGreater(m['dispatcher_client_last_request_timestamp_seconds{client="ci:example-org/alpha"}'], 0)
        self.assertNotIn('dispatcher_client_last_request_timestamp_seconds{client="ci:example-org/beta"}', m)       # no request, no row
        await self.chat_for("beta", 2, "B", client="ci:pr-agent")
        m = await self.metrics()
        self.assertGreaterEqual(m['dispatcher_client_last_request_timestamp_seconds{client="ci:example-org/beta"}'],
                                m['dispatcher_client_last_request_timestamp_seconds{client="ci:example-org/alpha"}'])

    async def test_repositories_share_the_model_fairly(self):
        await self.boot({"source_paths": True, "burst": {"max_requests": 1}}, light_delay=0.05)
        z = await self.start_blocker("light", self.light, delay=1.5)
        tasks = [asyncio.ensure_future(self.chat_for("alpha", i + 1, f"A{i}", client="ci:pr-agent")) for i in range(4)]
        await self.until(lambda: self.queued("LIGHT") == 4)
        tasks.append(asyncio.ensure_future(self.chat_for("beta", 9, "B0", client="ci:pr-agent")))
        await self.until(lambda: self.queued("LIGHT") == 5)
        await z
        await asyncio.gather(*tasks)
        order = self.light.starts[1:]
        self.assertEqual(order.index("B0"), 1, order)                      # beta comes second, not last behind four reviews of alpha

    async def test_without_the_setting_the_path_is_not_known(self):
        await self.boot()
        r = await self.chat_for("alpha", 1, "X")
        self.assertIn(r.status, (404, 405))                                # an unknown path, as before
        self.assertEqual(self.light.starts, [])

    async def test_bad_paths_are_404(self):
        await self.boot({"source_paths": True})
        for path in ("/r/example-org/alpha/x/v1/chat/completions", "/r/example-org/alpha/1/v1/other", "/r/example-org//1/v1/chat/completions",
                     "/r/example-org/alpha/1/../../v1/chat/completions", "/r/a b/alpha/1/v1/chat/completions", "/r/example-org/alpha/1234567890/v1/chat/completions",
                     "/r/example-org/alpha/1/v1/models"):
            r = await self.chat("light", text("X"), path=path)
            self.assertIn(r.status, (400, 404), path)
        self.assertEqual(self.light.starts, [])

    async def test_the_key_is_still_needed(self):
        await self.boot({"source_paths": True})
        r = await dispatcher_module_http(self, PATH.format(repo="alpha", pr=1))
        self.assertEqual(r.status, 401)

    async def test_the_source_is_in_the_log_line(self):
        import logging
        await self.boot({"source_paths": True})
        logger = logging.getLogger("dispatcher")
        old = logger.level
        logger.setLevel(logging.INFO)
        records = []
        handler = logging.Handler()
        handler.emit = lambda rec: records.append(rec.getMessage())
        logger.addHandler(handler)
        try:
            await self.chat_for("alpha", 5, "L")
            await self.until(lambda: any("source=example-org/alpha#5" in m for m in records))
        finally:
            logger.removeHandler(handler)
            logger.setLevel(old)

    async def test_wrong_config_value(self):
        from config import ConfigError, parse_config
        cfg = self.base_config()
        cfg["source_paths"] = "yes"
        with self.assertRaises(ConfigError):
            parse_config(cfg)


async def dispatcher_module_http(case, path):
    from helpers import chat_body, http
    return await http("POST", path, body=chat_body("light", text("N")))


if __name__ == "__main__":
    unittest.main()
