"""Built-in inspections and optional native CLI discovery. Never invoke a shell."""

import os
from pathlib import Path
import shutil
import sys

TOOLS = {
    "local-map": "Inventory files matching a glob relative to the project, e.g. * or web/*.",
    "local-check": "Check Python and JSON syntax without executing code. Enter a glob, e.g. * or *.py.",
    "local-find": "Search text files for a literal phrase, ignoring case. Returns paths and line numbers.",
}
DEMO = "Legacy counter. Counts top-level files only."
RESERVED = {"demo", *TOOLS}
PROVIDERS = {
    "codex": ["exec", "--ephemeral", "--sandbox", "read-only", "--color", "never", "--", "{task}"],
    "claude": [
        "--print",
        "--no-session-persistence",
        "--permission-mode",
        "dontAsk",
        "--tools",
        "Read,Grep,Glob",
        "--",
        "{task}",
    ],
}
PROVIDER_HELP = {
    "codex": "Codex CLI · read-only sandbox. Use a trusted Git project. May send data and incur charges.",
    "claude": "Claude Code · Read, Grep and Glob requested. May send data and incur charges.",
}


def builtin(name):
    if name not in TOOLS:
        return None
    script = Path(__file__).resolve().with_name("project_tools.py")
    return [sys.executable, "-I", "-X", "utf8", str(script), name[6:], "{task}"]


def native(name):
    # npm's Windows shims are .cmd or .ps1. Prefer the actual vendor binary.
    if sys.platform != "win32":
        return shutil.which(name)
    found = shutil.which(name + ".exe")
    if found:
        return found
    if not os.environ.get("APPDATA"):
        return None
    packages = Path(os.environ["APPDATA"]) / "npm/node_modules"
    if name == "claude":
        candidate = packages / "@anthropic-ai/claude-code/bin/claude.exe"
        return str(candidate) if candidate.is_file() else None
    if name == "codex":
        pattern = "@openai/codex/node_modules/@openai/codex-win32-*/vendor/*/bin/codex.exe"
        matches = list(packages.glob(pattern))
        if len(matches) == 1:
            return str(matches[0])
    return None


def discover(allow_edits=False):
    found = {name: [exe, *args] for name, args in PROVIDERS.items() if (exe := native(name))}
    if allow_edits and "codex" in found:
        edit = found["codex"].copy()
        edit[edit.index("read-only")] = "workspace-write"
        found["codex-edit"] = edit
    return found


def descriptions(profiles):
    info = dict(TOOLS)
    for name, template in profiles.items():
        if name == "codex-edit" and isinstance(template, list) and "workspace-write" in template:
            info[name] = (
                "Codex CLI · may modify the workspace, send project data and use credits. Review the diff."
            )
        elif name in PROVIDERS and isinstance(template, list) and template[1:] == PROVIDERS[name]:
            info[name] = PROVIDER_HELP[name]
        else:
            info[name] = "Custom executable. Review its arguments and permissions before launch."
    info["demo"] = DEMO
    return info
