"""Two independent dashboard processes compete for the same project queue.

    python checks/soak.py
    python checks/soak.py --rounds 10 --interval 60

Only the standard library and local Python subprocesses are used.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def serve(project, profiles):
    command = [
        sys.executable,
        str(ROOT / "app.py"),
        "--project",
        str(project),
        "--port",
        "0",
        "--profiles",
        str(profiles),
    ]
    with subprocess.Popen(
        command,
        cwd=project,
        stdout=subprocess.PIPE,
        text=True,
        env={
            **os.environ,
            "LOCALAPPDATA": str(project / ".settings"),
            "XDG_CONFIG_HOME": str(project / ".settings"),
            "AGENT_BUS_LIMITS": "",
        },
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as proc:
        try:
            url = proc.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            client = build_opener(ProxyHandler({}))
            with client.open(url, timeout=10) as response:
                key = re.search(r'name="bus" content="([^"]+)"', response.read().decode())[1]

            def call(path, **body):
                req = Request(
                    url + "/" + path,
                    data=json.dumps(body).encode(),
                    headers={"X-Bus": key, "Content-Type": "application/json"},
                )
                try:
                    with client.open(req, timeout=10) as res:
                        return json.load(res)
                except HTTPError as exc:
                    with exc:
                        return {"error": json.load(exc).get("error", "Request failed"), "code": exc.code}

            yield call
        finally:
            proc.terminate()


def wait_for(call, key):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        status = call("job", id=key)
        if not status["active"]:
            assert status["job"]["status"] == "ok", status
            return
        time.sleep(0.08)
    raise RuntimeError("Worker did not finish in time")


def compete(project, profiles, index):
    with serve(project, profiles) as a, serve(project, profiles) as b:
        with ThreadPoolExecutor(max_workers=2) as pool:
            actor = "Writer"
            rows = a("task", action="send", name=actor, task=str(index), reviewer="Peer")["tasks"]
            task = next(item for item in rows if item["name"] == actor and item["status"] == "queued")
            item = dict(id=task["id"], version=task["version"], agent=dict(name=actor, profile="write"))
            plans = list(pool.map(lambda f: f("task-preview", **item), [a, b]))
            assert all("ticket" in p for p in plans), plans
            assert not (project / f"result-{index}.txt").exists()
            replies = list(
                pool.map(lambda pair: pair[0]("start", ticket=pair[1]["ticket"]), zip([a, b], plans))
            )
            assert sum("id" in r for r in replies) == 1, replies
            winner = 0 if "id" in replies[0] else 1
            assert replies[1 - winner]["code"] == 400, replies
            run_id = replies[winner]["id"]
            wait_for((a, b)[winner], run_id)
            assert (project / f"result-{index}.txt").read_text() == "committed once"
            rows = b("queue")["tasks"]
            (review,) = [r for r in rows if r["review_of"] == task["id"]]
            assert review["status"] == "queued"
            dependent = b("task", action="send", name="Next", task="*.py", after=task["id"])["tasks"][-1]
            assert dependent["blocked"]
            verdict = dict(action="pass", id=review["id"], name="Peer", version=review["version"])
            decisions = list(pool.map(lambda f: f("task", **verdict), [a, b]))
            assert sum("tasks" in r for r in decisions) == 1, decisions
            (next_item,) = [r for r in a("queue")["tasks"] if r["id"] == dependent["id"]]
            assert not next_item["blocked"]
            plan = a(
                "task-preview",
                id=next_item["id"],
                version=next_item["version"],
                agent=dict(name="Next", profile="local-check"),
            )
            wait_for(a, a("start", ticket=plan["ticket"])["id"])
            assert all(t["status"] == "done" and not t["awaiting"] for t in b("queue")["tasks"])
            assert b("job", id=run_id)["job"]["status"] == "ok"
            assert len(list((project / ".agent-bus" / "runs").glob("*.json"))) == index * 2
            assert len((project / "invocations.txt").read_text().splitlines()) == index
            return winner


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--interval", type=float, default=0, help="Seconds between starts")
    args = parser.parse_args()
    if args.rounds < 1 or args.interval < 0:
        parser.error("Choose at least one round and a nonnegative interval.")
    with tempfile.TemporaryDirectory(prefix="community-soak-") as tmp:
        project = Path(tmp)
        writer = project / "writer.py"
        writer.write_text(
            "from pathlib import Path\nimport time,sys\n"
            "with Path('invocations.txt').open('a') as f: print(sys.argv[1],file=f)\n"
            "time.sleep(.5)\n"
            "with Path('result-'+sys.argv[1]+'.txt').open('x') as f: f.write('committed once')\n",
            encoding="utf-8",
        )
        profiles = project / "profiles.local.json"
        profiles.write_text(
            json.dumps({"write": [sys.executable, "-I", str(writer), "{task}"]}), encoding="utf-8"
        )
        start = time.monotonic()
        for index in range(1, args.rounds + 1):
            time.sleep(max(0, start + (index - 1) * args.interval - time.monotonic()))
            t = time.monotonic()
            winner = compete(project, profiles, index)
            print(
                json.dumps(
                    dict(
                        round=index,
                        winner=winner,
                        seconds=round(time.monotonic() - t, 3),
                        tasks=index * 3,
                        runs=index * 2,
                        verified=True,
                    )
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
