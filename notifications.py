"""Local alerts. Keep command text, prompts, account data and paths out of notifications."""

from collections import deque
import json
import os
from pathlib import Path
import queue
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
from xml.etree import ElementTree

import quotas
import bus

APP_ID = "AgentBus.Community"
DEFAULTS = dict(enabled=False, errors=True, runs=True, tasks=True, limits=True, threshold=80)
# Keep all changing text in the XML, never in the PowerShell program.
WINRT = r"""
$ErrorActionPreference = 'Stop'
[void][Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom,ContentType=WindowsRuntime]
$doc = New-Object Windows.Data.Xml.Dom.XmlDocument
$doc.LoadXml($env:COMMUNITY_XML)
$sender = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:COMMUNITY_ID)
# The first delivery registers a new application with the Windows notification service.
if (!$sender.Setting -or $sender.Setting.ToString() -eq 'Enabled') {
    $message = New-Object Windows.UI.Notifications.ToastNotification $doc
    $sender.Show($message)
}
if ($null -eq $sender.Setting) { 'Delivery unconfirmed' } else { $sender.Setting.ToString() }
"""


def settings_file():
    home = Path(
        os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    )
    return home / "Agent Bus Community" / "notifications.json"


def toast_xml(title, body, port, page):
    if page not in ("tasks", "runsLog", "limits"):
        raise ValueError("Invalid notification destination.")
    root = ElementTree.Element(
        "toast", activationType="protocol", launch=f"http://127.0.0.1:{int(port)}/#{page}"
    )
    binding = ElementTree.SubElement(
        ElementTree.SubElement(root, "visual"), "binding", template="ToastGeneric"
    )
    for line in (title, body):
        ElementTree.SubElement(binding, "text").text = line
    ElementTree.SubElement(root, "audio", silent="true")
    return ElementTree.tostring(root, encoding="unicode")


def windows(title, body, port, page):
    if sys.platform != "win32":
        return "unsupported"
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\Classes\\AppUserModelId\\" + APP_ID) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "Agent Bus Community")
    system = Path(os.environ["SystemRoot"])
    exe = system / "System32/WindowsPowerShell/v1.0/powershell.exe"
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PATH")
    }
    env.update(COMMUNITY_XML=toast_xml(title, body, port, page), COMMUNITY_ID=APP_ID)
    proc = subprocess.run(
        [str(exe), "-NoProfile", "-NonInteractive", "-Command", WINRT],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=12,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return proc.stdout.decode(errors="replace").strip() if proc.returncode == 0 else "Delivery failed"


def validate(values):
    if not isinstance(values, dict) or set(values) - DEFAULTS.keys():
        raise ValueError("Invalid alert settings.")
    for key, value in values.items():
        if key == "threshold":
            if type(value) is not int or not 1 <= value <= 99:
                raise ValueError("Choose a warning threshold between 1 and 99 percent used.")
        elif type(value) is not bool:
            raise ValueError("Use on or off for alert settings.")
    return values


class Center:
    def __init__(self, source=None, settings=None, enabled=False, sender=windows, reader=None):
        self.source = source
        self.reader = reader
        self.reader_status = ""
        self.last_request = None
        self.settings = settings
        self.sender = sender
        self.config = dict(DEFAULTS, enabled=enabled)
        self.lock = threading.RLock()
        self.stopping = threading.Event()
        self.messages = deque(maxlen=50)
        self.pending = queue.Queue(maxsize=12)
        self.delivery = "No requests yet"
        self.last = {}
        self.source_state = None
        self.port = None
        self.worker = None
        self.watcher = None
        self.project = None
        self.cursor = None
        if settings and settings.exists():
            try:
                self.config.update(validate(json.loads(settings.read_text("utf-8-sig"))))
            except (OSError, ValueError):
                self.config["enabled"] = False
                self.delivery = "Check your notification settings file."

    def start(self, port, project=None):
        self.port = port
        self.project = project
        self.check_queue()
        self.refresh()
        if self.source or self.project:
            self.watcher = threading.Thread(target=self._watch, daemon=True)
            self.watcher.start()

    def close(self):
        self.stopping.set()
        if self.watcher:
            self.watcher.join(timeout=0.5)

    def _watch(self):
        tick = 0
        while not self.stopping.wait(5):
            self.check_queue()
            tick += 1
            if tick % 6 == 0:
                self.refresh()

    def check_queue(self):
        if self.project is None:
            return
        with self.lock:
            try:
                self.cursor, counts = bus.activity_since(self.project, self.cursor)
            except (OSError, sqlite3.Error):
                return
            labels = {
                "queued": "New tasks",
                "review requested": "Review requested",
                "approved": "Review approved",
                "returned": "Changes requested",
            }
            if counts:
                title = labels[next(iter(counts))] if len(counts) == 1 else "Task queue updated"
                body = " · ".join(f"{labels[name]} {value}" for name, value in counts.items())
                self.emit("tasks", title, body + ". Open Tasks for details.", "tasks")

    def _send(self):
        while not self.stopping.is_set():
            try:
                category, title, body, page = self.pending.get(timeout=1)
            except queue.Empty:
                continue
            try:
                if category == "test" or (self.config["enabled"] and self.config[category]):
                    self.delivery = self.sender(title, body, self.port, page)
            except (OSError, subprocess.SubprocessError, ValueError):
                self.delivery = "Windows notification failed"
            finally:
                self.pending.task_done()

    def emit(self, category, title, body, page):
        with self.lock:
            self.messages.appendleft(
                dict(at=time.time(), category=category, title=title, body=body, page=page)
            )
            if category != "test" and not (self.config["enabled"] and self.config[category]):
                return
            if sys.platform != "win32" and self.sender is windows:
                self.delivery = "Windows only"
                return
            if not self.worker:
                self.worker = threading.Thread(target=self._send, daemon=True)
                self.worker.start()
            try:
                self.delivery = "Sending…"
                self.pending.put_nowait((category, title, body, page))
            except queue.Full:
                self.delivery = "Alerts grouped in the dashboard"

    def test(self):
        self.emit("test", "Agent Bus Community", "Test alert. Your notification channel is ready.", "limits")

    def request_measurement(self):
        """Only the operator can choose a reader path, at server startup."""
        with self.lock:
            if not self.reader:
                raise ValueError("No Token Limits reader configured.")
            if self.last_request is not None and time.monotonic() - self.last_request < 60:
                raise ValueError("Wait one minute between source updates.")
            self.last_request = time.monotonic()
            self.reader_status = "Updating"
            threading.Thread(target=self._measure, daemon=True).start()

    def _measure(self):
        start = time.time()
        try:
            result = subprocess.run(
                [sys.executable, "-X", "utf8", str(self.reader), "--json", "--write"],
                cwd=self.reader.parent,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=40,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            fresh = self.refresh()
            if result.returncode or fresh["status"] != "fresh" or fresh["checked_at"] < start - 2:
                self.reader_status = "No new measurement. Check the Token Limits reader."
            else:
                self.reader_status = "Source updated"
        except (OSError, subprocess.SubprocessError):
            self.reader_status = "Source update failed. Check the reader and connection."

    def complete(self, job):
        ok = sum(r["status"] == "ok" for r in job["results"])
        total = len(job["results"])
        status = job["status"]
        if job["error"] or status == "failed":
            timed = any(r["status"] == "timeout" for r in job["results"])
            title = "Run timed out" if timed else "Run needs attention"
            category = "errors"
        else:
            title = {"ok": "Run complete", "cancelled": "Run cancelled", "stopped": "Repeats stopped"}[status]
            category = "runs"
        self.emit(category, title, f"{ok} of {total} successful. Open Runs for details.", "runsLog")

    def configure(self, changes):
        with self.lock:
            updated = {**self.config, **validate(changes)}
            if self.settings:
                self.settings.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.settings.with_suffix("." + secrets.token_hex(8) + ".tmp")
                tmp.write_text(json.dumps(updated, indent=2), "utf-8")
                tmp.replace(self.settings)
            self.config = updated

    def refresh(self):
        with self.lock:
            data = quotas.read(self.source, self.config["threshold"])
            if data["status"] in ("stale", "unavailable") and self.source_state == "fresh":
                self.emit(
                    "limits", "Quota data out of date", "Refresh the local Token Limits source.", "limits"
                )
            self.source_state = data["status"]
            for p in data["providers"]:
                prior = self.last.get(p["id"])
                status = p["status"]
                if status not in ("ok", "low", "exhausted"):
                    continue
                self.last[p["id"]] = status
                if prior is None or prior == status:
                    continue
                if status == "exhausted":
                    title = "Quota exhausted"
                elif prior == "exhausted":
                    title = "Quota available again"
                elif status == "low":
                    title = "Quota running low"
                else:
                    continue
                self.emit("limits", title, f"{p['name']} · {p['peak']:g}% used", "limits")
            return data

    def state(self):
        with self.lock:
            self.check_queue()
            return dict(
                limits=self.refresh(),
                queue_version=self.cursor,
                settings=dict(self.config),
                windows=sys.platform == "win32",
                can_measure=bool(self.reader),
                reader_status=self.reader_status,
                delivery=self.delivery,
                alerts=list(self.messages),
            )
