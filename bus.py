"""Project-local queue for cooperative workers. Commands print JSON.

    python bus.py send reviewer "Check setup" --priority high
    python bus.py claim reviewer
    python bus.py done reviewer 1 "Guide verified"
    python bus.py list --details

Use the ID returned by claim. Release unfinished work before claiming again.
Worker names are case-sensitive labels, not credentials. The queue lives in
.agent-bus/tasks.sqlite3 and is shared with the dashboard.
"""

import argparse
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
import time

PRIORITIES = {"high": 2, "normal": 1, "low": 0}
SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    task TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','claimed','done')),
    result TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS routing(
    id INTEGER PRIMARY KEY, priority INTEGER NOT NULL DEFAULT 1,
    predecessor INTEGER, reviewer TEXT, version INTEGER NOT NULL DEFAULT 0,
    run TEXT, error TEXT NOT NULL DEFAULT '', updated REAL
);
CREATE TABLE IF NOT EXISTS task_events(
    seq INTEGER PRIMARY KEY, task_id INTEGER NOT NULL, stamp REAL NOT NULL,
    action TEXT NOT NULL, agent TEXT NOT NULL, note TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS event_lookup ON task_events(task_id, seq);
CREATE INDEX IF NOT EXISTS inbox ON tasks(name, status);
CREATE TABLE IF NOT EXISTS reviews(
    id INTEGER PRIMARY KEY, original INTEGER NOT NULL,
    verdict TEXT CHECK(verdict IN ('pass','fail')), note TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS pending_review ON reviews(original) WHERE verdict IS NULL;
"""
BOARD = """
SELECT t.*, COALESCE(r.priority,1) AS rank, r.predecessor, r.reviewer,
       COALESCE(r.version,0) AS version, r.run, COALESCE(r.error,'') AS error, r.updated,
       review.original AS review_of, review.verdict, review.note, pending.id AS awaiting,
       (r.predecessor IS NOT NULL AND review.id IS NULL AND
         (COALESCE(p.status,'')!='done' OR gate.id IS NOT NULL)) AS blocked
FROM tasks t LEFT JOIN routing r ON t.id=r.id LEFT JOIN tasks p ON p.id=r.predecessor
LEFT JOIN reviews review ON review.id=t.id
LEFT JOIN reviews pending ON pending.original=t.id AND pending.verdict IS NULL
LEFT JOIN reviews gate ON gate.original=r.predecessor AND gate.verdict IS NULL
"""


def _database(project):
    return project / ".agent-bus" / "tasks.sqlite3"


@contextmanager
def transaction(project):
    path = _database(project)
    path.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        yield db


def _describe(row):
    item = dict(row)
    item["blocked"] = bool(item["blocked"])
    item["priority"] = ("low", "normal", "high")[item.pop("rank")]
    return item


def rows(project, details=False):
    """Leave an unused project untouched, including pre-upgrade databases."""
    path = _database(project)
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='tasks'").fetchone():
            return []
        if details and db.execute("SELECT 1 FROM sqlite_master WHERE name='reviews'").fetchone():
            return [_describe(r) for r in db.execute(BOARD + " ORDER BY rank DESC, t.id")]
        if details and db.execute("SELECT 1 FROM sqlite_master WHERE name='routing'").fetchone():
            return _upgrade_rows(project)
        items = [dict(row) for row in db.execute("SELECT * FROM tasks ORDER BY id")]
        if details:
            for item in items:
                item.update(
                    priority="normal",
                    predecessor=None,
                    reviewer=None,
                    version=0,
                    run=None,
                    error="",
                    updated=None,
                    blocked=False,
                    review_of=None,
                    verdict=None,
                    note=None,
                    awaiting=None,
                )
        return items


def _upgrade_rows(project):
    with transaction(project) as db:
        return [_describe(r) for r in db.execute(BOARD + " ORDER BY rank DESC, t.id")]


def _required(value, label, maximum=8000):
    if not isinstance(value, str) or not value.strip() or "\0" in value or len(value) > maximum:
        raise ValueError(f"{label} needs between 1 and {maximum} characters.")
    return value


def _entry(db, task_id):
    if type(task_id) is not int or not 1 <= task_id < 2**63:
        raise ValueError("Invalid task ID.")
    row = db.execute(BOARD + " WHERE t.id=?", (task_id,)).fetchone()
    if not row:
        raise ValueError("Task not found.")
    return _describe(row)


def _event(db, task_id, action, agent, note=""):
    now = time.time()
    db.execute("INSERT OR IGNORE INTO routing(id) VALUES (?)", (task_id,))
    db.execute("UPDATE routing SET version=version+1, updated=? WHERE id=?", (now, task_id))
    db.execute(
        "INSERT INTO task_events(task_id,stamp,action,agent,note) VALUES(?,?,?,?,?)",
        (task_id, now, action, agent, note[:1000]),
    )


def activity_since(project, cursor):
    """Only read event numbers and kinds. First observation establishes a quiet baseline."""
    path = _database(project)
    if not path.exists():
        return 0, {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='task_events'").fetchone():
            return 0, {}
        last = db.execute("SELECT COALESCE(MAX(seq),0) FROM task_events").fetchone()[0]
        if cursor is None or last <= cursor:
            return last, {}
        counts = db.execute(
            """
            SELECT e.action, COUNT(*) FROM task_events e
            JOIN tasks t ON e.task_id=t.id
            LEFT JOIN reviews r ON e.task_id=r.id
            WHERE e.seq>? AND (
                (e.action='queued' AND t.status='queued' AND r.id IS NULL)
                OR e.action IN ('review requested','approved','returned')
            ) GROUP BY e.action""",
            (cursor,),
        )
        return last, dict(counts)


def events(project, task_id):
    with transaction(project) as db:
        _entry(db, task_id)
        return [
            dict(row)
            for row in db.execute("SELECT * FROM task_events WHERE task_id=? ORDER BY seq", (task_id,))
        ]


def _send(db, name, task, priority="normal", after=None, reviewer=None):
    _required(name, "Recipient", 80)
    _required(task, "Task")
    if priority not in PRIORITIES:
        raise ValueError("Invalid priority.")
    if after is not None:
        _entry(db, after)
    if reviewer is not None:
        _required(reviewer, "Reviewer", 80)
        if reviewer == name:
            raise ValueError("Pick another agent to review this task.")
    task_id = db.execute("INSERT INTO tasks(name,task) VALUES (?,?)", (name, task)).lastrowid
    db.execute(
        "INSERT INTO routing(id,priority,predecessor,reviewer) VALUES (?,?,?,?)",
        (task_id, PRIORITIES[priority], after, reviewer),
    )
    _event(db, task_id, "queued", name, priority)
    return task_id


def _transition(db, command, name, task_id, result="", version=None, run=None, target=None):
    item = _entry(db, task_id)
    if item["name"] != name or (version is not None and version != item["version"]):
        raise ValueError("Task changed. Refresh the queue before acting.")
    if command == "claim":
        if item["status"] != "queued" or item["blocked"]:
            raise ValueError("Task is already taken or waiting for its predecessor.")
        db.execute("UPDATE tasks SET status='claimed' WHERE id=?", (task_id,))
        db.execute("UPDATE routing SET run=?, error='' WHERE id=?", (run, task_id))
    elif command == "reassign":
        _required(target, "New recipient", 80)
        if item["status"] != "queued" or item["reviewer"] == target:
            raise ValueError("Only queued work can move to a non-reviewer.")
        if item["review_of"]:
            raise ValueError("Reviews must stay with their assigned reviewer.")
        db.execute("UPDATE tasks SET name=? WHERE id=?", (target, task_id))
        result = target
    elif command in ("done", "release"):
        if item["status"] != "claimed" or item["run"] != run:
            raise ValueError("No matching claim. A running job owns its claim until it finishes.")
        done = command == "done"
        if done:
            _required(result, "Result", 32768)
        db.execute(
            "UPDATE tasks SET status=?, result=? WHERE id=?",
            ("done" if done else "queued", result if done else "", task_id),
        )
        db.execute(
            "UPDATE routing SET run=NULL, error=? WHERE id=?", ("" if done else result[:1000], task_id)
        )
        if done and item["reviewer"]:
            text = (
                f"Review task #{task_id} from {name}. Verify the result against the request.\n"
                f"Request:\n{item['task'][:3400]}\nResult:\n{result[-4000:]}"
            )
            review = _send(db, item["reviewer"], text, item["priority"], task_id)
            db.execute("INSERT INTO reviews(id,original) VALUES(?,?)", (review, task_id))
            _event(db, task_id, "review requested", name, f"#{review}")
    elif command in ("pass", "fail"):
        if not item["review_of"] or item["verdict"] or item["run"]:
            raise ValueError("Choose an open review without an active run.")
        if command == "fail":
            _required(result, "Reason for returning work", 1000)
        if not isinstance(result, str) or len(result) > 1000:
            raise ValueError("Review notes must fit in 1000 characters.")
        db.execute("UPDATE reviews SET verdict=?, note=? WHERE id=?", (command, result, task_id))
        db.execute(
            "UPDATE tasks SET status='done', result=? WHERE id=?",
            (item["result"] or result or "Approved", task_id),
        )
        parent = item["review_of"]
        if command == "fail":
            db.execute("UPDATE tasks SET status='queued', result='' WHERE id=?", (parent,))
            db.execute("UPDATE routing SET error=? WHERE id=?", (f"Returned by {name}: {result}", parent))
        _event(db, parent, "approved" if command == "pass" else "returned", name, result)
    else:
        raise ValueError("Unknown task action.")
    _event(db, task_id, command, name, result)


def change(
    project,
    command,
    name,
    *,
    task=None,
    id=None,
    result="",
    priority="normal",
    after=None,
    reviewer=None,
    version=None,
    target=None,
):
    with transaction(project) as db:
        if command == "send":
            id = _send(db, name, task, priority, after, reviewer)
        else:
            if command == "claim" and id is None:
                first = db.execute(
                    BOARD
                    + """ WHERE t.name=? AND t.status='queued'
                    AND (r.predecessor IS NULL OR review.id IS NOT NULL OR (p.status='done' AND gate.id IS NULL))
                    ORDER BY rank DESC, t.id LIMIT 1""",
                    (name,),
                ).fetchone()
                if not first:
                    return None
                id = first["id"]
            _transition(db, command, name, id, result, version, target=target)
        return dict(db.execute("SELECT * FROM tasks WHERE id=?", (id,)).fetchone())


def reserve(project, item, run_id):
    reserve_batch(project, [item], run_id)


def reserve_batch(project, items, run_id):
    """Reserve every previewed task together or leave the queue untouched."""
    with transaction(project) as db:
        for item in items:
            fresh = _entry(db, item["id"])
            if fresh["task"] != item["task"] or item["version"] != fresh["version"]:
                raise ValueError("Task changed. Preview again.")
            _event(db, item["id"], "dispatch", item["name"], run_id)
            _transition(db, "claim", item["name"], item["id"], run=run_id)


def finish(project, item, run_id, success, result):
    with transaction(project) as db:
        _transition(db, "done" if success else "release", item["name"], item["id"], result, run=run_id)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--project", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list").add_argument("--details", action="store_true")
    commands.add_parser("events").add_argument("id", type=int)
    for action in ("send", "claim", "done", "release", "reassign", "pass", "fail"):
        command = commands.add_parser(action)
        command.add_argument("name")
        if action == "send":
            command.add_argument("task")
            command.add_argument("--priority", choices=PRIORITIES, default="normal")
            command.add_argument("--after", type=int)
            command.add_argument("--reviewer")
        elif action == "claim":
            command.add_argument("--id", type=int)
        else:
            command.add_argument("id", type=int)
        if action == "done":
            command.add_argument("result")
        if action in ("pass", "fail"):
            command.add_argument("result", nargs="?", default="")
        if action == "reassign":
            command.add_argument("target")
    args = parser.parse_args()
    if not args.project.is_dir():
        parser.error("Choose an existing project.")
    try:
        if args.command == "list":
            result = rows(args.project, args.details)
        elif args.command == "events":
            result = events(args.project, args.id)
        else:
            result = change(**vars(args))
    except (OSError, sqlite3.Error, ValueError, OverflowError) as error:
        parser.error(str(error))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
