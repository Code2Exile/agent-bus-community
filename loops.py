"""Project-local prompt shelf and finite per-card schedules."""
import json
from pathlib import Path
import secrets
import time

INTERVALS = (5, 30, 60, 180, 300, 600)


def schedule(agent):
    count = agent.get("runs", 1)
    delay = agent.get("interval", 180)
    if type(count) is not int or not 1 <= count <= 20:
        raise ValueError("Choose 1 to 20 runs per agent.")
    if type(delay) is not int or delay not in INTERVALS:
        raise ValueError("Choose a supported interval.")
    return count, delay


def validate_entry(entry):
    if not isinstance(entry, dict):
        raise ValueError("Invalid library item.")
    name = entry.get("name")
    prompt = entry.get("task")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValueError("Name your loop or skill (1–80 characters).")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 8000 or "\0" in prompt:
        raise ValueError("Use 1–8000 characters of instructions.")
    count, delay = schedule(entry)
    return dict(name=name.strip(), task=prompt, runs=count, interval=delay)


def load_library(folder: Path):
    path = folder / "library.json"
    if not path.exists():
        return []
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError("Invalid library file.")
    return [validate_entry(item) for item in entries]


def save_entry(folder, body):
    entry = validate_entry(body)
    library = load_library(folder)
    match = next((i for i, old in enumerate(library)
                  if old["name"].casefold() == entry["name"].casefold()), None)
    if match is None:
        library.append(entry)
    elif body.get("replace") is True:
        library[match] = entry
    else:
        raise ValueError("This name already exists. Choose another or confirm replacement.")
    folder.mkdir(exist_ok=True)
    tmp = folder / (secrets.token_hex(16) + ".tmp")
    tmp.write_text(json.dumps(library, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(folder / "library.json")
    return library


class Batch:
    """A continuation can start only the next due agents from this preview."""

    def __init__(self, config, preview, expected):
        self.config = config
        self.results = preview.copy()
        self.expected = expected
        self.remaining = [schedule(a)[0] if r["status"] == "ready" else 0
                          for a, r in zip(config["agents"], preview)]
        self.due = [0.0] * len(preview)
        self.attempts = [0] * len(preview)

    def advance(self, execute, now=time.monotonic):
        start = now()
        selected = [i for i, left in enumerate(self.remaining) if left and self.due[i] <= start]
        if selected:
            agents = [self.config["agents"][i] for i in selected]
            response = execute(dict(self.config, agents=agents), [self.expected[i] for i in selected])
            finished = now()
            for i, result in zip(selected, response):
                self.results[i] = result
                self.attempts[i] += 1
                self.remaining[i] = self.remaining[i] - 1 if result["status"] == "ok" else 0
                self.due[i] = finished + schedule(self.config["agents"][i])[1]
        return [self.results[i] for i in selected]

    def wait_ms(self):
        due = [self.due[i] for i, left in enumerate(self.remaining) if left]
        return max(1, int((min(due) - time.monotonic()) * 1000) + 1) if due else 0
