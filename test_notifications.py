from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree

import notifications
import bus
import quotas


def stamp(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


class LimitsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name) / "status.json"
        self.settings = self.source.with_name("settings.json")
        self.sent = []
        self.center = notifications.Center(self.source, self.settings, True, self.fake)
        self.center.port = 4567
        self.addCleanup(self.center.close)

    def fake(self, title, body, port, page):
        self.sent.append((title, body, port, page))
        return "Enabled"

    def snapshot(self, used=52, delay=0, **extra):
        import time

        now = time.time()
        data = {
            "schema": "api-token-limits/1",
            "checked_at": stamp(now - delay),
            "summary": "PRIVATE",
            "providers": [
                {
                    "name": "Orbit",
                    "id": "orbit",
                    "alias": "orb",
                    "status": "ok",
                    "windows": [
                        {"name": "Session", "used_pct": used, "resets_at": stamp(now + 800)},
                        {"name": "Other", "used_pct": 100, "blocking": False, "detail": "PRIVATE"},
                    ],
                    "note": "PRIVATE",
                    "plan": "PRIVATE",
                    "error": "PRIVATE",
                    **extra,
                }
            ],
        }
        self.source.write_text(json.dumps(data), encoding="utf-8-sig")

    def test_select_only_display_fields_and_ignore_extra_windows(self):
        self.snapshot()
        data = self.center.state()
        self.assertNotIn("PRIVATE", json.dumps(data))
        self.assertEqual(data["limits"]["providers"][0]["status"], "ok")
        self.assertEqual(self.sent, [])
        self.snapshot(81)
        data = self.center.state()
        (warning,) = quotas.warnings(
            data["limits"], [{"profile": "orb"}, {"profile": "orb"}, {"profile": "unrelated"}]
        )
        self.assertEqual(warning["status"], "low")
        self.assertEqual(len(data["alerts"]), 1)

    def test_queue_baseline_and_grouped_incoming_events(self):
        project = self.source.parent
        bus.change(project, "send", "Agent", task="old")
        self.center.project = project
        self.center.check_queue()
        self.assertEqual(self.sent, [])
        for task in ("PRIVATE one", "PRIVATE two"):
            bus.change(project, "send", "Agent", task=task, reviewer="Peer")
        self.center.check_queue()
        self.center.check_queue()
        self.center.pending.join()
        self.assertEqual(len(self.sent), 1)
        self.assertNotIn("PRIVATE", str(self.sent))
        bus.change(project, "claim", "Agent", id=2)
        bus.change(project, "done", "Agent", id=2, result="PRIVATE")
        self.center.check_queue()
        self.center.pending.join()
        self.assertEqual([x[0] for x in self.sent], ["New tasks", "Review requested"])
        self.assertNotIn("PRIVATE", str(self.sent))

    def test_transition_deduplication_age_and_threshold(self):
        self.center.configure(dict(threshold=90))
        self.snapshot()
        self.center.refresh()
        for value in (81, 91, 92, 100, 100, 30, 30):
            self.snapshot(value)
            self.center.refresh()
        self.snapshot(100, delay=700)
        for _ in range(3):
            self.assertEqual(self.center.refresh()["providers"][0]["status"], "stale")
        self.center.pending.join()
        self.assertEqual(
            [x[0] for x in self.sent],
            ["Quota running low", "Quota exhausted", "Quota available again", "Quota data out of date"],
        )
        self.assertEqual(notifications.Center(settings=self.settings).config["threshold"], 90)
        self.assertTrue(all(x[2:] == (4567, "limits") for x in self.sent))

    def test_damaged_or_expired_export(self):
        self.assertEqual(quotas.read(None)["status"], "unconfigured")
        for raw in ("{", "null", "[]", '{"schema":"unknown"}'):
            self.source.write_text(raw)
            self.assertEqual(quotas.read(self.source)["status"], "unavailable")
        self.snapshot(windows=[dict(used_pct=100, resets_at=stamp(10), name="Old")])
        p = quotas.read(self.source)["providers"][0]
        self.assertEqual(p["status"], "unknown")
        self.assertIsNone(p["windows"][0]["used_pct"])
        for bad in (None, -1, "10", 120, False, float("nan")):
            self.snapshot(bad)
            self.assertEqual(quotas.read(self.source)["providers"][0]["status"], "unknown")

    def test_critical_reset_requires_all_blocking_windows(self):
        import time

        now = time.time()
        self.snapshot(windows=[dict(used_pct=100, resets_at=stamp(now + s)) for s in [250, 500]])
        result = quotas.read(self.source)["providers"][0]
        self.assertAlmostEqual(result["available_at"], now + 500, places=3)
        self.snapshot(windows=[dict(used_pct=100, resets_at=stamp(now + 500)), dict(used_pct=100)])
        self.assertIsNone(quotas.read(self.source)["providers"][0]["available_at"])

    def test_user_choices_and_local_log(self):
        self.center.configure(dict(runs=False))
        self.center.complete(dict(status="ok", error="", results=[{"status": "ok"}]))
        self.center.complete(
            dict(status="failed", error="", results=[{"status": "timeout", "detail": "PRIVATE"}])
        )
        self.center.pending.join()
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0][0], "Run timed out")
        self.assertNotIn("PRIVATE", str(self.sent))
        self.assertEqual(len(self.center.messages), 2)
        for invalid in [{"threshold": 100}, {"threshold": True}, {"enabled": "yes"}, {"other": True}]:
            with self.assertRaises(ValueError):
                self.center.configure(invalid)
        self.assertFalse(self.center.config["runs"])

    def test_xml_is_data_and_target_is_local(self):
        title = 'Example <& "test"'
        root = ElementTree.fromstring(notifications.toast_xml(title, "Alert", 9876, "limits"))
        self.assertEqual(root.attrib["launch"], "http://127.0.0.1:9876/#limits")
        self.assertEqual(root.find(".//text").text, title)
        self.assertEqual(root.find("audio").attrib["silent"], "true")
        with self.assertRaises(ValueError):
            notifications.toast_xml(title, "Alert", 9876, "elsewhere")

    def test_explicit_measurement_is_local_and_throttled(self):
        import time

        with self.assertRaises(ValueError):
            self.center.request_measurement()
        reader = self.source.with_name("reader with spaces.py")
        reader.write_text(
            "import json,sys,datetime as dt\n"
            "assert sys.argv[1:]==['--json','--write']\n"
            "data=dict(schema='token-limits/1',checked_at=dt.datetime.now(dt.timezone.utc).isoformat(),providers=[])\n"
            "open('status.json','w').write(json.dumps(data))\n",
            encoding="utf-8",
        )
        center = notifications.Center(self.source, reader=reader)
        self.assertFalse(self.source.exists())
        center.request_measurement()
        with self.assertRaises(ValueError):
            center.request_measurement()
        deadline = time.monotonic() + 5
        while center.reader_status == "Updating" and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(center.reader_status, "Source updated")
        self.assertEqual(center.refresh()["status"], "fresh")
