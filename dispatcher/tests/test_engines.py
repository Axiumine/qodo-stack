"""Queues of one exclusive group (their models cannot be on the GPU together): whose turn it is, and which models hold the GPU."""

from __future__ import annotations

import unittest

import helpers  # noqa: F401  (puts the dispatcher folder on sys.path)
import engines


class Group(unittest.IsolatedAsyncioTestCase):
    async def test_requests_of_one_queue_share_the_group_and_the_other_waits(self):
        g = engines.ExclusiveGroup()
        a1, a2, b = g.join("A"), g.join("A"), g.join("B")
        self.assertEqual((a1.done(), a2.done(), b.done()), (True, True, False))
        g.leave(a1)
        self.assertFalse(b.done())
        g.leave(a2)
        self.assertTrue(b.done())

    async def test_turns_go_in_the_order_of_arrival(self):
        g = engines.ExclusiveGroup()
        a1, b, a2 = g.join("A"), g.join("B"), g.join("A")
        self.assertFalse(a2.done(), "a later request of the running queue does not overtake the one that waits")
        g.leave(a1)
        self.assertEqual((b.done(), a2.done()), (True, False))
        g.leave(b)
        self.assertTrue(a2.done())

    async def test_leaving_the_line_lets_those_behind_go_on(self):
        g = engines.ExclusiveGroup()
        a1, b, a2 = g.join("A"), g.join("B"), g.join("A")
        g.leave(b)
        self.assertTrue(a2.done())
        g.leave(a1)
        g.leave(a2)
        self.assertEqual(g.holders, 0)


class HeldModels(unittest.TestCase):
    def test_every_status_that_may_hold_memory(self):
        doc = {"data": [{"id": s, "status": {"value": s}} for s in
                        ("unloaded", "loading", "loaded", "sleeping", "unloading", "downloaded", "incomplete", "downloading")]}
        self.assertEqual(engines.held_models(doc), ["loading", "loaded", "sleeping", "unloading"])
        self.assertEqual(engines.held_models({"data": [{"id": "a", "status": "loaded"}]}), ["a"])

    def test_a_server_that_is_not_a_router(self):
        for doc in ({"data": [{"id": "a"}]}, {"error": "x"}, [], None):
            with self.assertRaises(ValueError, msg=str(doc)):
                engines.held_models(doc)


if __name__ == "__main__":
    unittest.main()
