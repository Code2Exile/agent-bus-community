import http.client
import json
from pathlib import Path
import re
import tempfile
import threading
import time
import sys
import unittest
from unittest.mock import patch

from app import DEFAULT, server


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.http = server(
            self.root,
            {
                "echo": [sys.executable, "-I", "-c", "import sys; print(sys.argv[1])", "{task}"],
                "fail": [sys.executable, "-I", "-c", "import sys; print('problem'); sys.exit(7)", "{task}"],
                "wait": [
                    sys.executable,
                    "-I",
                    "-c",
                    "import time; print('alive',flush=True); time.sleep(8)",
                    "{task}",
                ],
            },
            0,
        )
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        html = self.call("/")[1]
        self.headers = {"X-Bus": re.search(r'name="bus" content="([^"]+)"', html)[1]}

    def call(self, path, body=None, **extra):
        conn = http.client.HTTPConnection(*self.http.server_address, timeout=5)
        try:
            headers = {**getattr(self, "headers", {}), **extra}
            conn.request(
                "GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers
            )
            res = conn.getresponse()
            data = res.read().decode()
            return res.status, data if path == "/" else json.loads(data)
        finally:
            conn.close()

    def test_saved_arrangement(self):
        agents = [
            dict(
                name=f"Slot{i}",
                task="Décrire",
                profile="demo",
                robot=i % 8 + 1,
                finish="amber",
                runs=2,
                interval=5,
            )
            for i in reversed(range(16))
        ]
        draft = dict(DEFAULT, agents=agents, compact=True)
        self.assertEqual(self.call("/save", draft)[0], 200)
        self.assertEqual(self.call("/state")[1]["config"], draft)
        self.assertEqual(self.call("/save", dict(draft, agents=agents + [agents[0]]))[0], 400)
        self.assertEqual(self.call("/state")[1]["config"], draft)

    def test_explicit_port_cannot_share_a_listener(self):
        with self.assertRaises(OSError):
            with server(self.root, {}, self.http.server_port):
                pass

    def test_busy_default_uses_a_free_loopback_port(self):
        with patch("app.DEFAULT_PORT", self.http.server_port):
            with server(self.root, {}) as second:
                self.assertEqual(second.server_address[0], "127.0.0.1")
                self.assertNotIn(second.server_port, (0, self.http.server_port))
        self.assertEqual(self.call("/state")[0], 200)

    def test_preview_once(self):
        with patch("fleet.subprocess.Popen") as proc:
            plan = self.call("/preview", DEFAULT)[1]
            proc.assert_not_called()
        ticket = {"ticket": plan["ticket"]}
        results = self.call("/run", ticket)[1]["results"]
        self.assertEqual(["ok"] * 3, [r["status"] for r in results])
        self.assertEqual(self.call("/run", ticket)[0], 400)

    def test_denied(self):
        for headers in [{"Origin": "https://example.org"}, {"Host": "example.org"}, {"X-Bus": ""}]:
            self.assertEqual(self.call("/save", DEFAULT, **headers)[0], 403)
        self.assertFalse((self.root / ".agent-bus").exists())

    def test_recover(self):
        self.call("/save", DEFAULT)
        folder = self.root / ".agent-bus"
        (folder / "fleet.json").write_text("bad")
        (folder / "tasks.sqlite3").write_bytes(b"bad database")
        data = self.call("/state")[1]
        self.assertTrue(data["warning"])
        self.assertIsNone(data["tasks"])
        self.assertEqual(data["config"], DEFAULT)
        self.assertEqual((folder / "fleet.json").read_text(), "bad")

    def test_changed_binary(self):
        key = self.call("/preview", DEFAULT)[1]["ticket"]
        with patch("fleet.shutil.which", return_value="changed.exe"), patch("fleet.subprocess.Popen") as proc:
            self.assertEqual(self.call("/run", {"ticket": key})[0], 400)
            proc.assert_not_called()

    def test_stop_loop_and_stale_ticket(self):
        agent = dict(DEFAULT["agents"][0], runs=3, interval=30)
        preview = self.call("/preview", dict(agents=[agent]))[1]
        ticket = {"ticket": preview["ticket"]}
        result = self.call("/run", ticket)[1]
        self.assertEqual(result["attempts"], [1])
        self.assertGreater(result["wait"], 0)
        self.assertEqual(self.call("/run", ticket)[0], 400)
        next_ticket = {"ticket": result["ticket"]}
        self.assertEqual(self.call("/cancel", next_ticket)[0], 200)
        self.assertEqual(self.call("/run", next_ticket)[0], 400)

    def test_library_requires_token(self):
        entry = dict(name="Daily", task="Review")
        self.assertEqual(self.call("/library", entry, **{"X-Bus": ""})[0], 403)
        self.assertEqual(self.call("/library", entry)[0], 200)
        self.assertEqual(self.call("/state")[1]["library"][0]["task"], "Review")

    def post(self, path, **body):
        code, data = self.call("/" + path, body)
        self.assertEqual(code, 200, data)
        return data

    def wait_for(self, key, predicate=lambda j: j["ended"]):
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            data = self.post("job", id=key)
            if predicate(data["job"]) and (not data["job"]["ended"] or not data["active"]):
                return data["job"]
            time.sleep(0.04)
        self.fail(f"Run did not reach expected state: {data}")

    def test_queue_dispatch_review_and_restart(self):
        self.assertEqual(self.call("/task", {}, **{"X-Bus": ""})[0], 403)
        (item,) = self.post("task", action="send", name="Scout", task="specific request", reviewer="Peer")[
            "tasks"
        ]
        body = dict(id=item["id"], version=item["version"], agent=dict(name="Scout", profile="echo", runs=5))
        with patch("fleet.subprocess.Popen") as popen:
            plan = self.post("task-preview", **body)
            self.assertEqual(self.post("queue")["tasks"][0]["status"], "queued")
            popen.assert_not_called()
        key = self.post("start", ticket=plan["ticket"])["id"]
        job = self.wait_for(key)
        self.assertEqual(job["status"], "ok")
        self.assertEqual(job["attempts"], [1])
        self.assertIn("specific request", job["results"][0]["detail"])
        original, review = self.post("queue")["tasks"]
        self.assertEqual((original["status"], review["name"], review["status"]), ("done", "Peer", "queued"))
        self.assertIn("specific request", review["task"])
        self.assertEqual(self.call("/start", {"ticket": plan["ticket"]})[0], 400)
        self.assertEqual(self.call("/task-preview", body)[0], 400)
        self.assertEqual(self.post("runs")["runs"][0]["id"], key)
        from jobs import load

        self.assertEqual(load(self.root, key), job)

    def test_stale_dispatch_does_not_run(self):
        (item,) = self.post("task", action="send", name="Scout", task="one")["tasks"]
        fields = dict(id=1, version=item["version"])
        plan = self.post("task-preview", **fields, agent=dict(name="Scout", profile="echo"))
        self.post("task", action="claim", name="Scout", **fields)
        self.post("task", action="release", name="Scout", id=1, version=item["version"] + 1)
        with patch("fleet.subprocess.Popen") as proc:
            self.assertEqual(self.call("/start", {"ticket": plan["ticket"]})[0], 400)
            proc.assert_not_called()
        self.assertEqual(self.post("runs")["runs"], [])

    def test_failed_job_requeues_instead_of_completing(self):
        (item,) = self.post("task", action="send", name="Scout", task="one", reviewer="Peer")["tasks"]
        plan = self.post(
            "task-preview", id=1, version=item["version"], agent=dict(name="Scout", profile="fail")
        )
        job = self.wait_for(self.post("start", ticket=plan["ticket"])["id"])
        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["results"][0]["code"], 7)
        (task,) = self.post("queue")["tasks"]
        self.assertEqual(task["status"], "queued")
        self.assertIn("problem", task["error"])
        self.assertIsNone(task["run"])

    def test_unavailable_profile_counted_once_per_launched_plan(self):
        crew = [
            dict(name="A", profile="echo", task="available"),
            dict(name="B", profile="unknown", task="unavailable"),
        ]
        plan = self.post("preview", agents=crew)
        self.assertEqual(self.call("/state")[1]["counts"]["missing"], 0)
        key = self.post("start", ticket=plan["ticket"])["id"]
        job = self.wait_for(key)
        self.assertEqual(job["attempts"], [1, 0])
        self.assertEqual(self.post("job", id=key)["counts"]["missing"], 1)
        self.assertEqual(self.post("job", id=key)["counts"]["missing"], 1)

    def test_cancel_active_and_pending(self):
        plan = self.post(
            "preview", parallel=1, agents=[dict(name=n, profile="wait", task="test") for n in "AB"]
        )
        key = self.post("start", ticket=plan["ticket"])["id"]
        self.addCleanup(lambda: self.call("/halt", dict(id=key, cancel=True)))
        self.wait_for(key, lambda j: "alive" in j["live"].get("A", {}).get("output", ""))
        self.assertEqual(self.call("/preview", DEFAULT)[0], 409)
        self.post("halt", id=key, cancel=True)
        job = self.wait_for(key)
        self.assertEqual([r["status"] for r in job["results"]], ["cancelled", "cancelled"])
        self.assertIn("before launch", job["results"][1]["detail"])

    def test_locked_claim_and_recovery(self):
        (item,) = self.post("task", action="send", name="A", task="important")["tasks"]
        import bus, jobs

        bus.reserve(self.root, item, "lost")
        (claimed,) = self.post("queue")["tasks"]
        body = dict(action="recover", id=1, version=claimed["version"])
        with jobs.acquire(self.root):
            self.assertEqual(self.call("/task", body)[0], 400)
        self.assertEqual(self.post("task", **body)["tasks"][0]["status"], "queued")
        self.assertEqual(self.call("/task", body)[0], 400)

    def test_batch_reservation_is_atomic_and_results_are_independent(self):
        for name in ("A", "B"):
            self.post("task", action="send", name=name, task=name)

        def prepare():
            return self.post(
                "task-preview",
                items=[
                    dict(
                        id=t["id"],
                        version=t["version"],
                        agent=dict(name=t["name"], profile="echo" if t["name"] == "A" else "fail"),
                    )
                    for t in self.post("queue")["tasks"]
                ],
                parallel=2,
            )

        plan = prepare()
        self.post("task", action="claim", name="B", id=2, version=1)
        with patch("fleet.subprocess.Popen") as proc:
            self.assertEqual(self.call("/start", {"ticket": plan["ticket"]})[0], 400)
            proc.assert_not_called()
        self.assertEqual(self.post("queue")["tasks"][0]["status"], "queued")
        self.post("task", action="release", name="B", id=2, version=2)
        key = self.post("start", ticket=prepare()["ticket"])["id"]
        job = self.wait_for(key)
        self.assertEqual(job["task_ids"], [1, 2])
        a, b = self.post("queue")["tasks"]
        self.assertEqual((a["status"], b["status"]), ("done", "queued"))
        self.assertIn("Exit 7", b["error"])
