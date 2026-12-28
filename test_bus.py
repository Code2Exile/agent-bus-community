"""Run with python -m unittest test_bus."""

from concurrent.futures import ThreadPoolExecutor
import json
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
            [sys.executable, str(Path(bus.__file__).resolve()), *args],
            cwd=self.project, capture_output=True, text=True, timeout=15,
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
        self.assertEqual(row, dict(id=1, name="writer", task="Check 'intro' \u2605",
                                   status="queued", result=""))
        self.assertEqual(bus.rows(self.project.parent), [])
        self.assertEqual(bus.rows(self.project), [row])
        self.assertEqual(self.cli("list"), [row])

    def test_claim_race(self):
        self.cli("send", "worker", "Review")
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = [pool.submit(self.cli, "claim", "worker") for _ in range(4)]
        winners = [job.result() for job in jobs if job.result() is not None]
        self.assertEqual(winners, bus.rows(self.project))
        self.assertEqual(len(winners), 1)
        self.assertEqual(winners[0]["status"], "claimed")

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
