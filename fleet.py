"""Validate fleet plans and run local command profiles in a bounded thread pool."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time

from loops import schedule
from profiles import TOOLS, builtin

_LABEL = re.compile(r"[A-Za-z0-9_-]{1,48}")
_LIMIT = 4096


def _integer(value, field, maximum):
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(f"{field} must be an integer from 1 to {maximum}")
    return value


def _prepare(agent, profiles, seen):
    if not isinstance(agent, dict):
        raise ValueError("Each agent must be an object")
    schedule(agent)
    name, profile, task = (agent.get(field) for field in ("name", "profile", "task"))
    for field, value in (("name", name), ("profile", profile)):
        if not isinstance(value, str) or not _LABEL.fullmatch(value):
            raise ValueError(f"{field} needs 1–48 letters (A-Z, a-z), digits, underscores or hyphens")
    if name.lower() in seen:
        raise ValueError(f"Duplicate agent name: {name}")
    seen.add(name.lower())
    if not isinstance(task, str) or not task.strip() or len(task) > 8000 or "\0" in task:
        raise ValueError(f"{name} needs a nonblank task of at most 8000 characters without NUL")

    result = dict(name=name, command=profile, status="missing", detail="Profile not configured")
    if profile == "demo":
        worker = Path(__file__).resolve().with_name("worker.py")
        argv = [sys.executable, "-I", str(worker), task]
        display = ["demo", task]
        if not worker.is_file():
            result["detail"] = "Demo worker missing"
            return result, None
    elif profile in TOOLS and profile in profiles:
        raise ValueError(f"{profile} is reserved for a built-in project inspection.")
    elif profile not in profiles and profile not in TOOLS:
        return result, None
    else:
        template = profiles[profile] if profile in profiles else builtin(profile)
        if (
            not isinstance(template, list)
            or not template
            or any(not isinstance(s, str) or "\0" in s for s in template)
            or not template[0].strip()
            or template[0] == "{task}"
            or template.count("{task}") != 1
        ):
            raise ValueError(f"{profile} needs an argv array with one separate {{task}} argument")
        argv = [task if s == "{task}" else s for s in template]
        display = (
            [profile, task]
            if profile in TOOLS and profile not in profiles
            else [Path(argv[0]).name, *argv[1:]]
        )

    result["command"] = subprocess.list2cmdline(display) if os.name == "nt" else shlex.join(display)
    executable = shutil.which(argv[0])
    if not executable:
        result["detail"] = "Executable unavailable"
        return result, None
    argv[0] = os.path.abspath(executable)
    if os.name == "nt" and Path(argv[0]).suffix.lower() not in (".exe", ".com"):
        result["detail"] = "Use a native executable instead of a shell script"
        return result, None
    result.update(status="ready", detail="Executable found")
    return result, argv


def _execute(plan, project, timeout, cancel=None, observe=None):
    result, argv = plan
    if not argv:
        return result
    if cancel is not None and cancel.is_set():
        return dict(result, status="cancelled", detail="Cancelled before launch.")
    started = time.monotonic()
    try:
        process = subprocess.Popen(
            argv,
            cwd=project,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            shell=False,
            start_new_session=os.name != "nt",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, ValueError) as error:
        result.update(status="failed", detail=f"Could not start process ({type(error).__name__})")
        return result

    # Drain continuously so verbose programs cannot fill the pipe or our memory.
    output = bytearray()
    truncated = False

    def drain():
        nonlocal truncated
        with process.stdout as stream:
            while chunk := stream.read1(8192):
                output.extend(chunk)
                if len(output) > _LIMIT:
                    truncated = True
                    del output[:-_LIMIT]

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    deadline = started + timeout
    while True:
        if observe:
            observe(result["name"], process.pid, bytes(output).decode("utf-8", errors="replace"))
        try:
            code = process.wait(timeout=max(0, min(0.25, deadline - time.monotonic())))
            status = "ok" if code == 0 else "failed"
            message = f"Exit {code}"
            break
        except subprocess.TimeoutExpired:
            cancelled = cancel is not None and cancel.is_set()
            if not cancelled and time.monotonic() < deadline:
                continue
        if os.name == "nt":
            process.kill()
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        process.wait()
        status, message = (
            ("cancelled", "Cancelled by operator")
            if cancelled
            else ("timeout", f"Timed out after {timeout}s")
        )
        if os.name == "nt":
            message += ". Check for running child tools before retrying."
        break
    # A descendant may have inherited the pipe. Never wait indefinitely for EOF.
    reader.join(0.25)
    text = output[:_LIMIT].decode("utf-8", errors="replace").strip()
    if truncated or reader.is_alive():
        text = "[truncated] " + text
    result.update(
        status=status,
        detail=f"{message}\n{text}".rstrip(),
        code=process.returncode,
        seconds=round(time.monotonic() - started, 3),
    )
    return result


def run(
    config,
    project,
    profiles,
    execute=False,
    *,
    expected=None,
    capture=None,
    cancel=None,
    observe=None,
    finished=None,
):
    """Check all agents first. Only literal True permits starting local processes.

    Profiles are trusted operator input. Commands inherit the current environment
    and permissions. This launcher is not a sandbox.
    """
    if not isinstance(config, dict) or not isinstance(profiles, dict):
        raise ValueError("Config and profiles must be objects")
    if type(execute) is not bool:
        raise ValueError("execute must be a boolean")
    project = Path(project).resolve()
    if not project.is_dir():
        raise ValueError("Project directory unavailable")
    agents = config.get("agents")
    if not isinstance(agents, list) or not 1 <= len(agents) <= 16:
        raise ValueError("Provide 1–16 agents")
    parallel = _integer(config.get("parallel", 2), "parallel", 8)
    timeout = _integer(config.get("timeout", 60), "timeout", 3600)
    seen = set()
    plans = [_prepare(agent, profiles, seen) for agent in agents]
    commands = [argv for _, argv in plans]
    if capture is not None:
        capture.extend(commands)
    if expected is not None and commands != expected:
        raise ValueError("Executable changed. Preview again.")
    if not execute:
        return [result for result, _ in plans]

    def launch(plan):
        result = _execute(plan, project, timeout, cancel, observe)
        if finished:
            finished(result)
        return result

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        return list(pool.map(launch, plans))
