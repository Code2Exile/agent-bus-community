"""Interrupt disposable servers. Check evidence before manually releasing a claim."""

import json
from pathlib import Path
import sys
import tempfile
import time

from soak import serve


def until(fn):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if fn():
            return
        time.sleep(0.06)
    raise RuntimeError("Timed out waiting for the local worker")


def exercise(project):
    marker = project / "progress.txt"
    script = project / "short_job.py"
    script.write_text(
        "from pathlib import Path\nimport time\n"
        "with Path('progress.txt').open('x') as out:\n"
        "    out.write('started\\n')\n    out.flush()\n    time.sleep(1.5)\n"
        "    out.write('finished\\n')\n",
        encoding="utf-8",
    )
    profiles = project / "profiles.local.json"
    profiles.write_text(json.dumps({"local": [sys.executable, "-I", str(script), "{task}"]}), "utf-8")
    with serve(project, profiles) as app:
        (item,) = app("task", action="send", name="One", task="Run once")["tasks"]
        ticket = app(
            "task-preview", id=item["id"], version=item["version"], agent=dict(name="One", profile="local")
        )
        key = app("start", ticket=ticket["ticket"])["id"]
        until(marker.exists)
        assert app("job", id=key)["active"]
    # The server exited without a receipt. A child can outlive it.
    until(lambda: "finished" in marker.read_text())
    with serve(project, profiles) as app:
        (claim,) = app("queue")["tasks"]
        assert claim["run"] == key and claim["status"] == "claimed"
        receipt = app("job", id=key)
        assert not receipt["active"] and not receipt["job"]["ended"]
        (task,) = app("task", action="recover", id=claim["id"], version=claim["version"])["tasks"]
        assert task["status"] == "queued" and not task["run"]
        assert not app("runs")["active"]
        assert marker.read_text().splitlines() == ["started", "finished"]
        (manual,) = app("task", action="claim", id=1, version=task["version"], name="One")["tasks"]
        (done,) = app(
            "task",
            action="done",
            id=1,
            version=manual["version"],
            name="One",
            result="Verified the output file manually.",
        )["tasks"]
        assert done["status"] == "done"
        ticket = app(
            "preview", agents=[dict(name="Two", profile="local-check", task="*.py", runs=2, interval=30)]
        )
        loop = app("start", ticket=ticket["ticket"])["id"]
        until(lambda: app("job", id=loop)["job"]["status"] == "waiting")
        until(
            lambda: json.loads((project / ".agent-bus" / "runs" / (loop + ".json")).read_text())["status"]
            == "waiting"
        )
    with serve(project, profiles) as app:
        assert not app("runs")["active"]
        receipt = app("job", id=loop)["job"]
        assert receipt["attempts"] == [1] and not receipt["ended"]
        assert len(app("runs")["runs"]) == 2
        assert app("queue")["tasks"][0]["status"] == "done"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp))
    print("PASS: interrupted claim, surviving child, manual recovery and interrupted schedule")
