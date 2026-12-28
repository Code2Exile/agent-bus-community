"""Offline launcher checks. All subprocesses use the current Python interpreter."""

from pathlib import Path
import sys
import tempfile
import unittest

import fleet


def command(script):
    return [sys.executable, "-I", "-c", script, "{task}"]


def agent(name, profile="demo", task="Review tests"):
    return dict(name=name, profile=profile, task=task)


class FleetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_preview_and_validation_start_nothing(self):
        marker = self.root / "marker"
        profiles = {"touch": command("open('marker','w').close()")}
        config = dict(agents=[agent("A", "touch")])
        self.assertEqual(fleet.run(config, self.root, profiles)[0]["status"], "ready")
        with self.assertRaises(ValueError):
            fleet.run(config, self.root, profiles, "false")
        config["agents"].append(agent("a"))
        with self.assertRaises(ValueError):
            fleet.run(config, self.root, profiles, True)
        self.assertFalse(marker.exists())

    def test_crew_capacity_does_not_raise_parallel_limit(self):
        agents = [agent(f"Crew{i}", task="Inspect", profile="demo") for i in range(16)]
        plan = dict(agents=agents, parallel=8)
        rows = fleet.run(plan, self.root, {}, execute=True)
        self.assertEqual([r["name"] for r in rows], [a["name"] for a in agents])
        self.assertTrue(all(r["status"] == "ok" for r in rows))
        with self.assertRaises(ValueError):
            fleet.run(dict(plan, parallel=9), self.root, {})

    def test_bounds_and_templates(self):
        config = dict(agents=[agent("A", "test")])
        for bad in (dict(agents=[]), dict(agents=[agent(str(i)) for i in range(17)]),
                    dict(parallel=True), dict(timeout=3601), dict(parallel=0),
                    dict(agents=[agent("A", task=" ")]), dict(agents=[agent("A B")])):
            with self.assertRaises(ValueError):
                fleet.run(config | bad, self.root, {})
        for bad in ("not argv", [], ["{task}"], ["cli", "--input={task}"],
                    ["cli", "{task}", "{task}"]):
            with self.assertRaises(ValueError):
                fleet.run(config, self.root, {"test": bad})

    def test_partial_failure_and_literal_task(self):
        task = 'a "quoted" & $HOME; {task} | %PATH%'
        profiles = {
            "echo": command("import sys; assert not sys.stdin.read(); print(sys.argv[1])"),
            "fail": command("import sys; sys.exit(7)"),
            "missing": ["no-such-executable-for-test", "{task}"],
        }
        config = dict(agents=[agent("a", "fail"), agent("b", "missing"),
                              agent("c", "echo", task), agent("d", "unknown")])
        rows = fleet.run(config, self.root, profiles, True)
        self.assertEqual([r["status"] for r in rows], ["failed", "missing", "ok", "missing"])
        self.assertIn("Exit 7", rows[0]["detail"])
        self.assertIn(task, rows[2]["detail"])

    def test_demo_ignores_custom_profile(self):
        (self.root / "private.md").write_text("private content")
        row, = fleet.run(dict(agents=[agent("audit")]), self.root, {"demo": []}, True)
        self.assertEqual(row["status"], "ok")
        self.assertIn("Documentation entries: 1", row["detail"])
        self.assertNotIn("private", row["detail"])

    def test_timeout_and_large_output(self):
        config = dict(agents=[agent("a", "slow"), agent("b", "large")], timeout=1)
        slow, large = fleet.run(config, self.root, {
            "slow": command("import time; time.sleep(20)"),
            "large": command("print('x' * 1000000)"),
        }, True)
        self.assertEqual(slow["status"], "timeout")
        self.assertEqual(large["status"], "ok")
        self.assertLess(len(large["detail"]), 4200)
        self.assertIn("truncated", large["detail"])


if __name__ == "__main__":
    unittest.main()
