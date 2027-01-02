"""Run with python -m unittest test_bus."""

from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import bus


class TaskBusTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name) / "project #1"
        self.project.mkdir()

    def cli(self, *args, rejected=False):
        process = subprocess.run(
            [sys.executable, "-X", "utf8", str(Path(bus.__file__).resolve()), *args],
            cwd=self.project,
            capture_output=True,
            encoding="utf-8",
            timeout=15,
        )
        if rejected:
            self.assertEqual(process.returncode, 2, process.stderr)
            self.assertNotIn("Traceback", process.stderr)
            return
        self.assertEqual(process.returncode, 0, process.stderr)
        return json.loads(process.stdout)

    def test_isolation_and_persistence(self):
        self.assertEqual(self.cli("list"), [])
        self.assertFalse((self.project / ".agent-bus").exists())
        row = self.cli("send", "writer", "Check 'intro' \u2605")
        self.assertEqual(
            row, dict(id=1, name="writer", task="Check 'intro' \u2605", status="queued", result="")
        )
        self.assertEqual(bus.rows(self.project.parent), [])
        self.assertEqual(bus.rows(self.project), [row])
        self.assertEqual(self.cli("list"), [row])

    def test_original_project_keeps_claims_and_results(self):
        folder = self.project / ".agent-bus"
        folder.mkdir()
        path = folder / "tasks.sqlite3"
        db = sqlite3.connect(path)
        db.executescript(
            """
            CREATE TABLE tasks(id INTEGER PRIMARY KEY, name TEXT NOT NULL, task TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued', result TEXT NOT NULL DEFAULT '');
            INSERT INTO tasks VALUES(1,'A','review','done','Original evidence');
            INSERT INTO tasks VALUES(2,'B','check','claimed','');
            INSERT INTO tasks VALUES(3,'C','read','queued','');
        """
        )
        db.close()
        before = path.read_bytes()
        self.assertEqual(bus.rows(self.project, True)[0]["result"], "Original evidence")
        self.assertEqual(path.read_bytes(), before)
        bus.change(self.project, "done", "B", id=2, result="Done on the new version")
        self.assertEqual(bus.change(self.project, "claim", "C")["id"], 3)
        self.assertEqual(bus.rows(self.project, True)[0]["result"], "Original evidence")

    def test_claim_race(self):
        self.cli("send", "worker", "Review")
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = [pool.submit(self.cli, "claim", "worker") for _ in range(4)]
        winners = [job.result() for job in jobs if job.result() is not None]
        self.assertEqual(winners, bus.rows(self.project))
        self.assertEqual(len(winners), 1)
        self.assertEqual(winners[0]["status"], "claimed")

    def test_priority_dependency_and_routing(self):
        self.cli("send", "A", "low", "--priority", "low")
        self.cli("send", "A", "blocked", "--priority", "high", "--after", "1")
        self.cli("send", "A", "normal")
        self.cli("send", "A", "highest", "--priority", "high")
        self.assertEqual(self.cli("claim", "A")["id"], 4)
        self.assertEqual(self.cli("claim", "A")["id"], 3)
        self.cli("claim", "A", "--id", "2", rejected=True)
        self.assertEqual(self.cli("claim", "A")["id"], 1)
        self.assertIsNone(self.cli("claim", "A"))
        self.cli("done", "A", "1", "Ready")
        self.cli("reassign", "A", "2", "B")
        self.assertEqual(self.cli("claim", "B")["id"], 2)
        self.assertEqual([e["action"] for e in self.cli("events", "2")], ["queued", "reassign", "claim"])

    def test_return_and_second_review_gate(self):
        project = self.project
        bus.change(project, "send", "A", task="Build", reviewer="Judge")
        bus.change(project, "send", "B", task="Package", after=1)
        bus.change(project, "claim", "A")
        bus.change(project, "done", "A", id=1, result="Version 1")
        self.assertIsNone(bus.change(project, "claim", "B"))
        with self.assertRaises(ValueError):
            bus.change(project, "pass", "A", id=3)
        with self.assertRaises(ValueError):
            bus.change(project, "fail", "Judge", id=3)
        self.cli("fail", "Judge", "3", "Missing evidence")
        with self.assertRaises(ValueError):
            bus.change(project, "pass", "Judge", id=3)
        self.assertEqual(bus.change(project, "claim", "A")["id"], 1)
        bus.change(project, "done", "A", id=1, result="Version 2")
        self.assertEqual(bus.change(project, "claim", "Judge")["id"], 4)
        bus.change(project, "done", "Judge", id=4, result="Verified")
        self.assertIsNone(bus.change(project, "claim", "B"))
        self.cli("pass", "Judge", "4")
        self.assertEqual(bus.change(project, "claim", "B")["id"], 2)

    def test_assignment_release_and_completion(self):
        self.cli("send", "worker", "Review")
        self.cli("send", "worker", "Publish draft")
        self.assertIsNone(self.cli("claim", "other"))
        self.cli("done", "worker", "1", "too early", rejected=True)
        self.assertEqual(self.cli("claim", "worker")["id"], 1)
        self.cli("release", "other", "1", rejected=True)
        self.cli("done", "other", "1", "wrong worker", rejected=True)
        self.assertEqual(self.cli("release", "worker", "1")["status"], "queued")
        self.assertEqual(self.cli("claim", "worker")["id"], 1)
        self.cli("done", "worker", "1", " ", rejected=True)
        row = self.cli("done", "worker", "1", "Reviewed")
        self.assertEqual((row["status"], row["result"]), ("done", "Reviewed"))
        self.cli("release", "worker", "1", rejected=True)
        self.cli("done", "worker", "1", "replacement", rejected=True)
        self.assertEqual(self.cli("claim", "worker")["id"], 2)
        self.assertEqual(bus.rows(self.project)[0], row)
