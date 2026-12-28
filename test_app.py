import http.client
import json
from pathlib import Path
import re
import tempfile
import threading
import unittest
from unittest.mock import patch

from app import DEFAULT, server


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.http = server(self.root, {}, 0)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        html = self.call("/")[1]
        self.headers = {"X-Bus": re.search(r'name="bus" content="([^"]+)"', html)[1]}

    def call(self, path, body=None, **extra):
        conn = http.client.HTTPConnection(*self.http.server_address, timeout=5)
        try:
            headers = {**getattr(self, "headers", {}), **extra}
            conn.request("GET" if body is None else "POST", path,
                         None if body is None else json.dumps(body), headers)
            res = conn.getresponse()
            data = res.read().decode()
            return res.status, data if path == "/" else json.loads(data)
        finally:
            conn.close()

    def test_saved_arrangement(self):
        agents = [dict(name=f"Slot{i}", task="Décrire", profile="demo", robot=i % 8 + 1,
                       finish="amber", runs=2, interval=5) for i in reversed(range(16))]
        draft = dict(DEFAULT, agents=agents, compact=True)
        self.assertEqual(self.call("/save", draft)[0], 200)
        self.assertEqual(self.call("/state")[1]["config"], draft)
        self.assertEqual(self.call("/save", dict(draft, agents=agents + [agents[0]]))[0], 400)
        self.assertEqual(self.call("/state")[1]["config"], draft)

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
