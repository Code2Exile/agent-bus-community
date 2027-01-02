"""Server-owned runs. A dashboard reload does not resubmit or interrupt work."""

import copy
import json
import os
import re
import secrets
import threading
import time

import bus
import fleet


def acquire(project):
    """One executing dashboard per project, including across local servers."""
    directory = project / ".agent-bus"
    directory.mkdir(exist_ok=True)
    stream = (directory / "dispatch.lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        stream.close()
        raise ValueError("This project already has an active run.") from exc
    return stream


def load(project, key):
    if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{24}", key):
        raise ValueError("Invalid run ID.")
    return json.loads((project / ".agent-bus" / "runs" / (key + ".json")).read_text("utf-8"))


def recent(project):
    folder = project / ".agent-bus" / "runs"
    if not folder.is_dir():
        return []
    entries = []
    for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)[:30]:
        try:
            item = load(project, path.stem)
            entries.append(
                dict(
                    id=path.stem,
                    started=item["started"],
                    ended=item["ended"],
                    status=item["status"],
                    task_id=item["task_id"],
                    names=[r["name"] for r in item["results"]],
                )
            )
        except (OSError, ValueError, TypeError, KeyError):
            entries.append(dict(id=path.stem, status="unreadable", names=[]))
    return entries


class Job:
    def __init__(self, project, profiles, batch, counts, tasks=None, alerts=None):
        self.project = project
        self.profiles = profiles
        self.counts = counts
        self.batch = batch
        self.tasks = tasks or []
        self.alerts = alerts
        self.key = secrets.token_hex(12)
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.cancel = threading.Event()
        self.done = threading.Event()
        self.data = dict(
            id=self.key,
            task_id=self.tasks[0]["id"] if len(self.tasks) == 1 else None,
            task_ids=[t["id"] for t in self.tasks],
            started=time.time(),
            ended=None,
            status="running",
            error="",
            results=copy.deepcopy(batch.results),
            live={},
            attempts=batch.attempts.copy(),
            remaining=batch.remaining.copy(),
            history=[],
            due=None,
            profiles=[a["profile"] for a in batch.config["agents"]],
        )
        self.thread = threading.Thread(target=self._work, name="run-" + self.key, daemon=False)

    def snapshot(self, summary=False):
        with self.lock:
            if summary:
                return copy.deepcopy({**self.data, "history": []})
            return copy.deepcopy(self.data)

    def _save(self):
        folder = self.project / ".agent-bus" / "runs"
        folder.mkdir(exist_ok=True)
        target = folder / (self.key + ".json")
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.snapshot(), ensure_ascii=True), "utf-8")
        tmp.replace(target)

    def start(self):
        if not any(self.batch.remaining):
            raise ValueError("No ready agent to launch.")
        self.lease = acquire(self.project)
        claimed = False
        try:
            if self.tasks:
                bus.reserve_batch(self.project, self.tasks, self.key)
                claimed = True
            self._save()
            self.thread.start()
        except Exception:
            self.lease.close()
            if claimed:
                for task in self.tasks:
                    bus.finish(self.project, task, self.key, False, "Could not start the run.")
            raise

    def halt(self, cancel=False):
        if cancel:
            self.cancel.set()
        self.stop.set()

    def _observe(self, name, pid, output):
        with self.lock:
            row = self.data["live"].setdefault(name, dict(pid=pid, started=time.time()))
            row["output"] = output

    def _finished(self, result):
        with self.lock:
            self.data["live"].pop(result["name"], None)
            index = next(i for i, r in enumerate(self.data["results"]) if r["name"] == result["name"])
            self.data["results"][index] = result.copy()
            self.data["attempts"][index] += 1
            self.data["history"].append(
                dict(
                    name=result["name"],
                    attempt=self.data["attempts"][index],
                    status=result["status"],
                    seconds=result.get("seconds"),
                    detail=result["detail"],
                    at=time.time(),
                )
            )
            self.counts[result["status"]] += 1

    def _execute(self, config, expected):
        return fleet.run(
            config,
            self.project,
            self.profiles,
            True,
            expected=expected,
            cancel=self.cancel,
            observe=self._observe,
            finished=self._finished,
        )

    def _work(self):
        status, error = "failed", ""
        # Unavailable profiles are skipped by Batch, so no child completion records them.
        self.counts["missing"] += sum(row["status"] == "missing" for row in self.batch.results)
        try:
            while True:
                with self.lock:
                    self.data.update(status="running", due=None)
                self.batch.advance(self._execute)
                wait = self.batch.wait_ms()
                with self.lock:
                    self.data["remaining"] = self.batch.remaining.copy()
                    if wait:
                        self.data.update(status="waiting", due=time.time() + wait / 1000)
                if not wait or self.stop.is_set():
                    break
                self._save()
                if self.stop.wait(wait / 1000):
                    break
            if self.cancel.is_set():
                status = "cancelled"
            elif self.stop.is_set() and any(self.batch.remaining):
                status = "stopped"
            elif all(r["status"] == "ok" for r in self.batch.results):
                status = "ok"
        except Exception as exc:
            error = str(exc)
        finally:
            for task, result in zip(self.tasks, self.batch.results):
                try:
                    detail = (
                        result["detail"] if result["status"] != "ready" else error or "No result recorded."
                    )
                    bus.finish(self.project, task, self.key, result["status"] == "ok", detail)
                except Exception as exc:
                    status, error = "failed", error + f" Inspect claim #{task['id']} before retrying. {exc}"
            with self.lock:
                self.data.update(status=status, error=error, ended=time.time(), due=None, live={})
            try:
                self._save()
            except OSError as exc:
                with self.lock:
                    self.data["error"] += f" Could not save final run history. {exc}"
            finally:
                self.lease.close()
                self.done.set()
            if self.alerts:
                self.alerts.complete(self.snapshot())
                self.alerts.check_queue()
