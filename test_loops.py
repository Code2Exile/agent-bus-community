import tempfile
import unittest
from pathlib import Path

import loops


class LoopTests(unittest.TestCase):
    def test_shelf_isolation_and_replace(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            item = dict(name="Review", task="Check spelling", runs=2, interval=30)
            loops.save_entry(root, item)
            self.assertEqual(loops.load_library(root), [item])
            self.assertEqual(loops.load_library(root / "other"), [])
            with self.assertRaises(ValueError):
                loops.save_entry(root, dict(item, name="REVIEW"))
            loops.save_entry(root, dict(item, replace=True, task="Read"))
            self.assertEqual(loops.load_library(root)[0]["task"], "Read")

    def test_bounds(self):
        for invalid in [dict(runs=True), dict(runs=21), dict(runs=0), dict(interval=1)]:
            with self.assertRaises(ValueError):
                loops.schedule(invalid)
        self.assertEqual(loops.schedule({}), (1, 180))

    def test_mixed_intervals_and_failure(self):
        config = {"agents": [dict(name="A", runs=3, interval=5),
                             dict(name="B", runs=2, interval=30),
                             dict(name="C", runs=3), dict(name="D")]}
        ready = {"status": "ready"}
        batch = loops.Batch(config, [ready, ready, ready, {"status": "missing"}], list("ABCD"))
        calls = []

        def execute(plan, expected):
            self.assertEqual([a["name"] for a in plan["agents"]], expected)
            calls.append("".join(expected))
            return [{"status": "failed" if n == "C" else "ok"} for n in expected]

        for t in (0, 1, 5, 6, 12, 30, 60):
            batch.advance(execute, lambda: t)
        self.assertEqual(calls, ["ABC", "A", "A", "B"])
        self.assertEqual(batch.attempts, [3, 2, 1, 0])
        self.assertEqual(batch.wait_ms(), 0)
