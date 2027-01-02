"""Loopback-only HTTP adapter for one trusted project."""

import argparse
import errno
import json
import os
import secrets
import socket
import sqlite3
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import bus
import fleet
import jobs
import notifications
import quotas
import loops
import profiles as catalog
import teams

ROOT = Path(__file__).resolve().parent
DEFAULT_PORT = 8765
ART = {f"/art/unit-{i}.jpg": "image/jpeg" for i in range(1, 9)}
ART.update(
    {"/art/bus.webp": "image/webp", "/art/shuttle.jpg": "image/jpeg", "/art/display.woff2": "font/woff2"}
)
DEFAULT = {
    "parallel": 2,
    "timeout": 60,
    "agents": [
        {"name": "Scout", "profile": "local-map", "task": "*"},
        {"name": "Builder", "profile": "local-check", "task": "*"},
        {"name": "Reviewer", "profile": "local-find", "task": "TODO"},
    ],
}


def queued_plan(project, body):
    items = body.get("items", [body])
    if not isinstance(items, list) or not 1 <= len(items) <= 16:
        raise ValueError("Select 1–16 queue items.")
    board = {t["id"]: t for t in bus.rows(project, True)}
    tasks, agents = [], []
    for selected in items:
        task = board.get(selected["id"])
        if (
            not task
            or task["status"] != "queued"
            or task["blocked"]
            or task["version"] != selected["version"]
        ):
            raise ValueError("Task changed or unavailable. Refresh the queue.")
        agent = selected["agent"]
        if agent["name"] != task["name"] or agent["profile"] == "demo":
            raise ValueError("Select the assigned agent with a working profile.")
        if task["review_of"] and agent["profile"] in catalog.TOOLS:
            raise ValueError(
                "File inspections cannot review work. Review manually or select an agent profile."
            )
        tasks.append(task)
        agents.append(dict(name=task["name"], profile=agent["profile"], task=task["task"]))
    return tasks, dict(agents=agents, parallel=body.get("parallel", 1), timeout=body.get("timeout", 60))


class DashboardServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR can bind a second dashboard to a live listener.
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")
    allow_reuse_port = False

    def server_close(self):
        super().server_close()
        job = getattr(self.RequestHandlerClass, "active_job", None)
        if job and not job.done.is_set():
            job.halt(cancel=True)
            job.thread.join()
        if hasattr(self, "alerts"):
            self.alerts.close()

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def server(project, profiles, port=None, alerts=None):
    alerts = alerts or notifications.Center()
    secret = secrets.token_urlsafe(32)
    lock = threading.Lock()
    draft = project / ".agent-bus" / "fleet.json"
    tickets = {}
    counts = {"ok": 0, "failed": 0, "timeout": 0, "missing": 0, "cancelled": 0}
    current = None
    closing = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, obj, code=200, mime="application/json"):
            data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
            self.send_response(code)
            self.send_header(
                "Content-Type",
                mime if isinstance(obj, bytes) and not mime.startswith("text/") else mime + "; charset=utf-8",
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            host = f"127.0.0.1:{self.server.server_port}"
            return (
                self.headers.get("Host") == host
                and self.headers.get("Origin", "http://" + host) == "http://" + host
            )

        def do_GET(self):
            if not self.allowed():
                return self.respond({}, 403)
            if self.path in (
                "/profile.js",
                "/loops.js",
                "/deck.css",
                "/crew.js",
                "/crew.css",
                "/operations.js",
                "/operations.css",
                "/limits.js",
                "/limits.css",
            ):
                folder = "docs" if self.path == "/profile.js" else "web"
                mime = "text/css" if self.path.endswith(".css") else "text/javascript"
                return self.respond((ROOT / folder / self.path[1:]).read_bytes(), mime=mime)
            if self.path in ART:
                return self.respond((ROOT / self.path[1:]).read_bytes(), mime=ART[self.path])
            if self.path in ("/", "/app.js", "/style.css"):
                name = "index.html" if self.path == "/" else self.path[1:]
                data = (ROOT / "web" / name).read_bytes()
                if self.path == "/":
                    data = data.replace(b"__TOKEN__", secret.encode())
                return self.respond(
                    data,
                    mime={"/": "text/html", "/app.js": "text/javascript", "/style.css": "text/css"}[
                        self.path
                    ],
                )
            if self.path != "/state" or self.headers.get("X-Bus") != secret:
                return self.respond({}, 404)
            try:
                config = json.loads(draft.read_text("utf-8")) if draft.exists() else DEFAULT
                fleet.run(config, project, profiles)
                warning = ""
            except (OSError, ValueError, TypeError, KeyError):
                config = DEFAULT
                warning = "Draft unavailable. Showing local tools. Saving will replace the old draft."
            try:
                tasks = bus.rows(project, details=True)
            except (OSError, sqlite3.Error):
                tasks = None
            try:
                library = loops.load_library(draft.parent)
            except (ValueError, OSError):
                library = []
                warning += " Library unreadable. Check .agent-bus/library.json."
            info = catalog.descriptions(profiles)
            self.respond(
                dict(
                    library=library,
                    config=config,
                    project=project.name,
                    profiles=list(info),
                    tools=info,
                    local=[p for p in catalog.TOOLS if p not in profiles],
                    active=current.key if current and not current.done.is_set() else None,
                    counts=counts,
                    tasks=tasks,
                    warning=warning,
                )
            )

        def do_POST(self):
            nonlocal current
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 800000:
                    raise ValueError
                self.connection.settimeout(5)
                payload = self.rfile.read(size)
            except (ValueError, OSError):
                return self.respond({"error": "Invalid request size or timeout"}, 400)
            if not self.allowed() or self.headers.get("X-Bus") != secret:
                return self.respond({}, 403)
            if not lock.acquire(timeout=0.5):
                return self.respond({"error": "Fleet busy. Wait for the current run."}, 409)
            try:
                body = json.loads(payload)
                if not isinstance(body, dict):
                    raise ValueError("Expected an object.")
                active = current and not current.done.is_set()
                if closing.is_set():
                    raise ValueError("Server is closing.")
                if self.path == "/shutdown":
                    if active or body.get("confirm") is not True:
                        raise ValueError("Finish or cancel the current run first.")
                    closing.set()
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return self.respond({})
                if self.path == "/queue":
                    return self.respond(dict(tasks=bus.rows(project, details=True)))
                if self.path == "/notifications":
                    return self.respond(alerts.state())
                if self.path == "/measure":
                    alerts.request_measurement()
                    return self.respond(alerts.state())
                if self.path == "/preferences":
                    alerts.configure(body)
                    return self.respond(alerts.state())
                if self.path == "/test-alert":
                    alerts.test()
                    return self.respond(alerts.state())
                if self.path == "/teams":
                    return self.respond(
                        dict(names=teams.names(project), local=DEFAULT, review=teams.review_crew(profiles))
                    )
                if self.path == "/save-team":
                    teams.save(project, body["name"], body["config"], profiles, body.get("replace"))
                    return self.respond(dict(names=teams.names(project)))
                if self.path == "/load-team":
                    return self.respond(dict(config=teams.load(project, body["name"], profiles)))
                if self.path == "/events":
                    return self.respond(dict(events=bus.events(project, body["id"])))
                if self.path == "/task":
                    action = body["action"]
                    if action == "recover":
                        with jobs.acquire(project):
                            item = next((t for t in bus.rows(project, True) if t["id"] == body["id"]), None)
                            if not item or not item["run"] or item["version"] != body["version"]:
                                raise ValueError("Check the current claim.")
                            bus.finish(
                                project, item, item["run"], False, "Recovered manually. Check prior outputs."
                            )
                    elif action == "send":
                        bus.change(
                            project,
                            action,
                            body["name"],
                            task=body["task"],
                            priority=body.get("priority", "normal"),
                            after=body.get("after"),
                            reviewer=body.get("reviewer"),
                        )
                    elif action in ("claim", "release", "done", "reassign", "pass", "fail"):
                        if type(body["id"]) is not int or type(body["version"]) is not int:
                            raise ValueError("Task ID and version required.")
                        bus.change(
                            project,
                            action,
                            body["name"],
                            id=body["id"],
                            version=body["version"],
                            result=body.get("result", "") if action in ("done", "pass", "fail") else "",
                            target=body.get("target"),
                        )
                    else:
                        raise ValueError("Unknown task action.")
                    alerts.check_queue()
                    return self.respond(dict(tasks=bus.rows(project, details=True)))
                if self.path == "/runs":
                    return self.respond(
                        dict(runs=jobs.recent(project), active=current.key if active else None)
                    )
                if self.path == "/job":
                    key = body["id"]
                    if current and current.key == key:
                        snapshot = current.snapshot(summary=active and body.get("summary") is True)
                    else:
                        snapshot = jobs.load(project, key)
                    return self.respond(
                        dict(job=snapshot, counts=counts, active=bool(active and current.key == key))
                    )
                if self.path == "/halt":
                    if not active or current.key != body["id"]:
                        raise ValueError("This run is no longer active.")
                    current.halt(body.get("cancel") is True)
                    return self.respond({})
                if active and self.path in ("/start", "/run", "/preview", "/task-preview"):
                    return self.respond({"error": "A run is active. Open Runs to monitor or stop it."}, 409)
                if self.path == "/library":
                    return self.respond(dict(library=loops.save_entry(draft.parent, body)))
                if self.path in ("/run", "/cancel", "/start"):
                    plan = tickets.pop(body["ticket"], None)
                    if plan is None:
                        raise ValueError("Preview again before running.")
                    batch, tasks = plan
                    if self.path == "/cancel":
                        return self.respond({})
                    if self.path == "/start":
                        job = jobs.Job(project, profiles, batch, counts, tasks, alerts)
                        job.start()
                        current = job
                        Handler.active_job = job
                        return self.respond(dict(id=job.key))
                    if tasks:
                        raise ValueError("Use the monitored runner for queue tasks.")

                    def execute(config, expected):
                        return fleet.run(config, project, profiles, execute=True, expected=expected)

                    with jobs.acquire(project):
                        if not any(batch.attempts):
                            counts["missing"] += sum(r["status"] == "missing" for r in batch.results)
                        for item in batch.advance(execute):
                            counts[item["status"]] += 1
                    wait = batch.wait_ms()
                    key = secrets.token_urlsafe(24) if wait else None
                    if key:
                        tickets[key] = (batch, None)
                    return self.respond(
                        dict(
                            results=batch.results,
                            counts=counts,
                            attempts=batch.attempts,
                            wait=wait,
                            ticket=key,
                            remaining=batch.remaining,
                        )
                    )
                if self.path not in ("/preview", "/save", "/task-preview"):
                    return self.respond({}, 404)
                tasks = None
                if self.path == "/task-preview":
                    tasks, body = queued_plan(project, body)
                expected = []
                results = fleet.run(body, project, profiles, capture=expected)
                if tasks and any(r["status"] != "ready" for r in results):
                    raise ValueError(
                        "Some selected tasks have no available executable. Check their profiles."
                    )
                tickets.clear()
                if self.path == "/save":
                    draft.parent.mkdir(exist_ok=True)
                    tmp = draft.with_name(secrets.token_hex(16) + ".tmp")
                    tmp.write_text(json.dumps(body, indent=2), encoding="utf-8")
                    tmp.replace(draft)
                    return self.respond({})
                key = secrets.token_urlsafe(24)
                tickets[key] = (loops.Batch(body, results, expected), tasks)
                self.respond(
                    dict(
                        results=results,
                        ticket=key,
                        warnings=quotas.warnings(alerts.refresh(), body["agents"]),
                    )
                )
            except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, OverflowError) as exc:
                self.respond({"error": str(exc)}, 400)
            finally:
                lock.release()

    try:
        http = DashboardServer(("127.0.0.1", DEFAULT_PORT if port is None else port), Handler)
    except OSError as exc:
        # Winsock can also report access denied for an exclusive listener.
        conflict = exc.errno == errno.EADDRINUSE or getattr(exc, "winerror", None) in (10048, 10013)
        if port is not None or not conflict:
            raise
        http = DashboardServer(("127.0.0.1", 0), Handler)
    http.alerts = alerts
    alerts.start(http.server_port, project)
    return http


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--profiles", type=Path)
    parser.add_argument(
        "--limits",
        type=Path,
        default=os.environ.get("AGENT_BUS_LIMITS") or None,
        help="Read a local Token Limits status.json (also AGENT_BUS_LIMITS)",
    )
    parser.add_argument(
        "--limits-reader",
        type=Path,
        help="Trusted Python exporter for manual quota updates. Runs with --json --write.",
    )
    parser.add_argument(
        "--notify", action="store_true", help="Enable Windows notifications until preferences are saved"
    )
    parser.add_argument(
        "--discover", action="store_true", help="Offer installed Codex and Claude CLIs on this machine"
    )
    parser.add_argument(
        "--allow-edits",
        action="store_true",
        help="Also offer Codex with workspace-write (requires --discover)",
    )
    parser.add_argument(
        "--choose", action="store_true", help="Choose a trusted project in a desktop folder picker"
    )
    parser.add_argument(
        "--port",
        type=int,
        help=f"Require this port (0 selects a free port). Default: try {DEFAULT_PORT}, then a free port.",
    )
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    if args.limits_reader:
        args.limits_reader = args.limits_reader.resolve()
        if not args.limits or args.limits_reader.suffix.lower() != ".py" or not args.limits_reader.is_file():
            parser.error("--limits-reader needs a trusted .py file and a --limits output path.")
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error("Choose a port from 0 to 65535.")
    if args.choose:
        try:
            import tkinter
            from tkinter import filedialog

            window = tkinter.Tk()
            window.withdraw()
            folder = filedialog.askdirectory(
                parent=window,
                initialdir=args.project,
                mustexist=True,
                title="Agent Bus Community · Choose a trusted project",
            )
            window.destroy()
        except ImportError:
            parser.error("The folder picker needs Tk. Use --project instead.")
        if not folder:
            raise SystemExit(0)
        args.project = Path(folder)
    if not args.project.is_dir():
        parser.error("Choose an existing project directory")
    try:
        profiles = json.loads(args.profiles.read_text("utf-8-sig")) if args.profiles else {}
    except json.JSONDecodeError as exc:
        parser.error(
            f"Invalid profile JSON at line {exc.lineno}, column {exc.colno}. Check the downloaded file."
        )
    except (OSError, UnicodeError):
        parser.error("Cannot read profiles. Check the file path and use UTF-8.")
    if not isinstance(profiles, dict) or any(p.lower() in catalog.RESERVED for p in profiles):
        parser.error(
            "Expected a profile object. Rename any demo, local-map, local-find or local-check entry."
        )
    if args.allow_edits and not args.discover:
        parser.error("--allow-edits requires --discover.")
    if args.discover:
        profiles = {**catalog.discover(args.allow_edits), **profiles}
    try:
        center = notifications.Center(
            args.limits, notifications.settings_file(), args.notify, reader=args.limits_reader
        )
        dashboard = server(args.project.resolve(), profiles, args.port, center)
    except OSError as exc:
        parser.error(f"Cannot open the local dashboard ({exc}). Try --port 0.")
    with dashboard as http:
        url = f"http://127.0.0.1:{http.server_port}"
        print(url, flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
