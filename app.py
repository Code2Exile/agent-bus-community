"""Loopback-only HTTP adapter for one trusted project."""
import argparse
import json
import secrets
import sqlite3
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import bus
import fleet
import loops

ROOT = Path(__file__).resolve().parent
ART = {f"/art/unit-{i}.jpg": "image/jpeg" for i in range(1, 9)}
ART.update({"/art/bus.webp": "image/webp", "/art/shuttle.jpg": "image/jpeg",
            "/art/display.woff2": "font/woff2"})
DEFAULT = {
    "parallel": 2, "timeout": 60,
    "agents": [
        {"name": "Scout", "profile": "demo", "task": "Map the project structure"},
        {"name": "Builder", "profile": "demo", "task": "Identify the main source files"},
        {"name": "Reviewer", "profile": "demo", "task": "Check the test layout"},
    ],
}


def server(project, profiles, port=8765):
    secret = secrets.token_urlsafe(32)
    lock = threading.Lock()
    draft = project / ".agent-bus" / "fleet.json"
    tickets = {}
    counts = {"ok": 0, "failed": 0, "timeout": 0, "missing": 0}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, obj, code=200, mime="application/json"):
            data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", mime if isinstance(obj, bytes) and not mime.startswith("text/") else mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            host = f"127.0.0.1:{self.server.server_port}"
            return (self.headers.get("Host") == host and
                    self.headers.get("Origin", "http://" + host) == "http://" + host)

        def do_GET(self):
            if not self.allowed():
                return self.respond({}, 403)
            if self.path in ("/profile.js", "/loops.js", "/deck.css", "/crew.js", "/crew.css"):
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
                return self.respond(data, mime={"/": "text/html", "/app.js": "text/javascript",
                                                "/style.css": "text/css"}[self.path])
            if self.path != "/state" or self.headers.get("X-Bus") != secret:
                return self.respond({}, 404)
            try:
                config = json.loads(draft.read_text("utf-8")) if draft.exists() else DEFAULT
                fleet.run(config, project, profiles)
                warning = ""
            except (OSError, ValueError, TypeError, KeyError):
                config = DEFAULT
                warning = "Draft unavailable. Showing demo. Saving will replace the old draft."
            try:
                tasks = bus.rows(project)
            except (OSError, sqlite3.Error):
                tasks = None
            try:
                library = loops.load_library(draft.parent)
            except (ValueError, OSError):
                library = []
                warning += " Library unreadable. Check .agent-bus/library.json."
            self.respond(dict(library=library, config=config, project=project.name, profiles=["demo", *profiles],
                              counts=counts, tasks=tasks, warning=warning))

        def do_POST(self):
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
            if not lock.acquire(False):
                return self.respond({"error": "Fleet busy. Wait for the current run."}, 409)
            try:
                body = json.loads(payload)
                if self.path == "/library":
                    return self.respond(dict(library=loops.save_entry(draft.parent, body)))
                if self.path in ("/run", "/cancel"):
                    batch = tickets.pop(body["ticket"], None)
                    if batch is None:
                        raise ValueError("Preview again before running.")
                    if self.path == "/cancel":
                        return self.respond({})

                    def execute(config, expected):
                        return fleet.run(config, project, profiles, execute=True, expected=expected)

                    for item in batch.advance(execute):
                        counts[item["status"]] += 1
                    wait = batch.wait_ms()
                    key = secrets.token_urlsafe(24) if wait else None
                    if key:
                        tickets[key] = batch
                    return self.respond(dict(results=batch.results, counts=counts, attempts=batch.attempts,
                                             wait=wait, ticket=key, remaining=batch.remaining))
                if self.path not in ("/preview", "/save"):
                    return self.respond({}, 404)
                expected = []
                results = fleet.run(body, project, profiles, capture=expected)
                tickets.clear()
                if self.path == "/save":
                    draft.parent.mkdir(exist_ok=True)
                    tmp = draft.with_name(secrets.token_hex(16) + ".tmp")
                    tmp.write_text(json.dumps(body, indent=2), encoding="utf-8")
                    tmp.replace(draft)
                    return self.respond({})
                key = secrets.token_urlsafe(24)
                tickets[key] = loops.Batch(body, results, expected)
                self.respond(dict(results=results, ticket=key))
            except (ValueError, KeyError, TypeError, OSError) as exc:
                self.respond({"error": str(exc)}, 400)
            finally:
                lock.release()

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--profiles", type=Path)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    if not args.project.is_dir():
        parser.error("Choose an existing project directory")
    try:
        profiles = json.loads(args.profiles.read_text("utf-8-sig")) if args.profiles else {}
    except json.JSONDecodeError as exc:
        parser.error(f"Invalid profile JSON at line {exc.lineno}, column {exc.colno}. Check the downloaded file.")
    except (OSError, UnicodeError):
        parser.error("Cannot read profiles. Check the file path and use UTF-8.")
    if not isinstance(profiles, dict) or any(p.lower() == "demo" for p in profiles):
        parser.error("Expected a profile object. The demo profile is reserved.")
    with server(args.project.resolve(), profiles, args.port) as http:
        url = f"http://127.0.0.1:{http.server_port}"
        print(url, flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
