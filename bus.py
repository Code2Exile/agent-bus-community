"""Local task queue for agents sharing a project directory.

    python bus.py send reviewer "Check the setup guide"
    python bus.py claim reviewer
    python bus.py done reviewer 1 "Guide verified in a clean checkout"
    python bus.py list

Use the ID returned by claim. To retry an interrupted task, run
`python bus.py release reviewer 1` before claiming again. A claim takes
the oldest queued task addressed to that exact name and prints null if
there is none. Commands print JSON. Names are cooperative labels, not
credentials. Only share the project with trusted local processes.
Task text and results stay in .agent-bus/tasks.sqlite3 in plain text.
"""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3


def _database(project: Path) -> Path:
    return project / ".agent-bus" / "tasks.sqlite3"


def rows(project: Path) -> list[dict]:
    """Read the project's queue without creating state for an unused project."""
    path = _database(project)
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM tasks ORDER BY id")]


def _change(db, args):
    if args.command == "send":
        task_id = db.execute(
            "INSERT INTO tasks(name, task) VALUES (?, ?)", (args.name, args.task)
        ).lastrowid
    elif args.command == "claim":
        first = db.execute(
            "SELECT id FROM tasks WHERE name=? AND status='queued' ORDER BY id LIMIT 1",
            (args.name,),
        ).fetchone()
        if first is None:
            return None
        task_id = first["id"]
        db.execute("UPDATE tasks SET status='claimed' WHERE id=?", (task_id,))
    else:
        task_id = args.id
        status = "done" if args.command == "done" else "queued"
        changed = db.execute(
            "UPDATE tasks SET status=?, result=? WHERE id=? AND name=? AND status='claimed'",
            (status, getattr(args, "result", ""), task_id, args.name),
        )
        if not changed.rowcount:
            raise ValueError("No matching claimed task for this name and ID")
    return dict(db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone())


def _write(project, args):
    path = _database(project)
    path.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS tasks(
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            task TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','claimed','done')),
            result TEXT NOT NULL DEFAULT ''
        )""")
        # Serialize selection and update, including across worker processes.
        db.execute("BEGIN IMMEDIATE")
        return _change(db, args)


def _text(value):
    if not value.strip():
        raise argparse.ArgumentTypeError("Expected non-empty text")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    for action in ("send", "claim", "done", "release"):
        command = commands.add_parser(action)
        command.add_argument("name", type=_text)
        if action == "send":
            command.add_argument("task", type=_text)
        if action in ("done", "release"):
            command.add_argument("id", type=int)
        if action == "done":
            command.add_argument("result", type=_text)
    args = parser.parse_args()
    project = Path.cwd()
    try:
        result = rows(project) if args.command == "list" else _write(project, args)
    except (OSError, sqlite3.Error, ValueError, OverflowError) as error:
        parser.error(str(error))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
