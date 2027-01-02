"""Project inspections, optional AI discovery and named crews."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app import DEFAULT
import fleet
import profiles
import teams


class ToolsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def perform(self, profile, task):
        config = dict(agents=[dict(name="Scout", profile=profile, task=task)])
        return fleet.run(config, self.root, {}, execute=True)[0]

    def test_check_does_not_run_code(self):
        (self.root / "safe.py").write_text("raise RuntimeError('should never execute')", "utf-8")
        (self.root / "other.json").write_text("{!", "utf-8")
        result = self.perform("local-check", "*.py")
        self.assertEqual(result["status"], "ok")
        self.assertIn("1 checked", result["detail"])
        result = self.perform("local-check", "*")
        self.assertEqual(result["status"], "failed")
        self.assertIn("other.json:1", result["detail"])

    def test_reserved_names_cannot_shadow_inspections(self):
        for name in profiles.TOOLS:
            with self.assertRaisesRegex(ValueError, "reserved"):
                fleet.run(DEFAULT, self.root, {name: ["other", "{task}"]})

    def test_find_and_inventory_skip_hidden_state(self):
        private = self.root / ".agent-bus"
        private.mkdir()
        (private / "task.txt").write_text("Private text", "utf-8")
        (self.root / "profiles.local.json").write_text('{"value":"Private"}', "utf-8")
        (self.root / "index.md").write_text("Visible\nPrivate line", "utf-8")
        r = self.perform("local-find", "PRIVATE")
        self.assertIn("index.md:2", r["detail"])
        self.assertNotIn("Private line", r["detail"])
        self.assertNotIn("task.txt", r["detail"])
        self.assertIn("1 matching file", self.perform("local-map", "*")["detail"])

    def test_named_crews_store_no_executable_and_require_replace(self):
        self.assertFalse(teams.names(self.root))
        teams.save(self.root, "Morning review", DEFAULT, {})
        self.assertEqual(teams.names(self.root), ["morning review"])
        self.assertEqual(teams.load(self.root, "Morning Review", {}), DEFAULT)
        with self.assertRaises(ValueError):
            teams.save(self.root, "Morning Review", DEFAULT, {})
        for name in ("../escape", "/abs", "", "..", "Bad ", "A\\B"):
            with self.assertRaises(ValueError):
                teams.save(self.root, name, DEFAULT, {}, True)
        with self.assertRaises(ValueError):
            teams.save(self.root, "Morning review", {"agents": []}, {}, True)
        self.assertEqual(teams.load(self.root, "Morning review", {}), DEFAULT)

    def test_review_team_requires_native_profiles(self):
        self.assertIsNone(teams.review_crew({}))
        self.assertIsNone(teams.review_crew({"codex": ["unknown", "{task}"]}))
        with patch("profiles.native", side_effect=lambda n: "installed" if n == "claude" else None):
            found = profiles.discover()
        self.assertEqual(list(found), ["claude"])
        team = teams.review_crew(found)
        self.assertEqual(team["parallel"], 1)
        self.assertEqual([a["profile"] for a in team["agents"]], ["claude"] * 3)
        with patch("fleet.subprocess.Popen") as popen:
            preview = fleet.run(team, self.root, found)
            self.assertTrue(all(r["status"] == "missing" for r in preview))
            popen.assert_not_called()

    def test_native_cli_argument_contract_without_network(self):
        import sys

        with patch("profiles.native", return_value=sys.executable):
            found = profiles.discover()
            self.assertNotIn("codex-edit", found)
            writable = profiles.discover(allow_edits=True)
            self.assertIn("workspace-write", writable["codex-edit"])
            self.assertNotIn("workspace-write", writable["codex"])
        plan = teams.review_crew(found)
        expected = []
        fleet.run(plan, self.root, found, capture=expected)
        for actual, agent in zip(expected, plan["agents"]):
            self.assertEqual(actual[-2:], ["--", agent["task"]])
        self.assertIn("read-only", expected[0])
        self.assertIn("Read,Grep,Glob", expected[1])
        self.assertNotIn("bypassPermissions", json.dumps(expected))
