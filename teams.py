"""Named, project-scoped crews. Each name has a single atomic draft file."""

import json
from pathlib import Path
import re
import secrets

import fleet

_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,47}")


def _path(project, name):
    if not isinstance(name, str) or not _LABEL.fullmatch(name) or name.endswith(" "):
        raise ValueError(
            "Use 1–48 letters, digits, spaces, underscores or hyphens. Start with a letter or digit."
        )
    return project / ".agent-bus" / "teams" / ("crew-" + name.lower() + ".json")


def names(project):
    folder = project / ".agent-bus" / "teams"
    if not folder.exists():
        return []
    return sorted(p.stem[5:] for p in folder.glob("crew-*.json") if _LABEL.fullmatch(p.stem[5:]))


def save(project, name, config, profiles, replace=False):
    path = _path(project, name)
    fleet.run(config, project, profiles)
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists() and replace is not True:
        raise ValueError("This crew already exists. Confirm replacement or choose another name.")
    tmp = path.with_suffix("." + secrets.token_hex(8) + ".tmp")
    tmp.write_text(json.dumps(config, indent=2), encoding="utf-8")
    tmp.replace(path)


def load(project, name, profiles):
    path = _path(project, name)
    config = json.loads(path.read_text(encoding="utf-8"))
    fleet.run(config, project, profiles)
    return config


def review_crew(profiles):
    """Offer the installed CLIs explicitly, never substitute demos."""
    from profiles import PROVIDERS

    available = [
        p for p, flags in PROVIDERS.items() if isinstance(profiles.get(p), list) and profiles[p][1:] == flags
    ]
    if not available:
        return None
    roles = [
        ("Architect", "Map the project's entry points and dependencies. Cite the files you read.", 4),
        (
            "Reviewer",
            "Review the most important source files for correctness and maintenance risks. Cite file locations.",
            7,
        ),
        ("Tester", "Inspect test coverage and propose the smallest high-value missing regression test.", 5),
    ]
    agents = [
        dict(
            name=name,
            profile=available[i % len(available)],
            robot=robot,
            task="Read only. Do not edit files or contact external services. " + task,
        )
        for i, (name, task, robot) in enumerate(roles)
    ]
    return dict(parallel=1, timeout=600, agents=agents)
