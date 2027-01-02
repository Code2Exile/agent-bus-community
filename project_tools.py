"""Read-only project inspections. No imports from or execution of the target."""

from collections import Counter
import fnmatch
import json
from pathlib import Path
import stat
import sys

SKIP = {"node_modules", "vendor", "__pycache__", "dist", "build", "target", "venv", "coverage"}
TEXT = set(
    ".py .pyi .js .jsx .ts .tsx .md .txt .json .html .css .rs .go .java .sql .cs .cpp .c .h .toml .yml .yaml".split()
)
MAX_FILES = 10000
MAX_FILE = 1_000_000
MAX_BYTES = 64_000_000


def entries(root, stats):
    stack = [root]
    while stack:
        folder = stack.pop()
        try:
            children = sorted(folder.iterdir(), key=lambda p: p.name)
        except OSError:
            stats["unreadable"] += 1
            continue
        for path in children:
            if path.name.startswith(".") or path.name in SKIP or path.name.endswith(".local.json"):
                continue
            try:
                meta = path.lstat()
            except OSError:
                stats["unreadable"] += 1
                continue
            if (
                stat.S_ISLNK(meta.st_mode)
                or getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                continue
            if stat.S_ISDIR(meta.st_mode):
                stack.append(path)
            elif stat.S_ISREG(meta.st_mode):
                if stats["files"] == MAX_FILES:
                    stats["file limit reached"] += 1
                    return
                stats["files"] += 1
                yield path, path.relative_to(root).as_posix(), meta.st_size


def inspect(root, mode, task):
    stats = Counter()
    types = Counter()
    details = []
    for path, name, size in entries(root, stats):
        ext = path.suffix.lower()
        if mode != "find" and not fnmatch.fnmatchcase(name, task):
            continue
        if mode == "map":
            types[ext or "(no extension)"] += 1
            stats["bytes"] += size
            stats["matched"] += 1
            if len(details) < 40:
                details.append(name)
            continue
        if ext not in ({".py", ".pyi", ".json"} if mode == "check" else TEXT):
            continue
        if size > MAX_FILE or stats["bytes"] + size > MAX_BYTES:
            stats["size skipped"] += 1
            continue
        try:
            with path.open("rb") as stream:
                raw = stream.read(MAX_FILE + 1)
            stats["bytes"] += len(raw)
            stats["read"] += 1
            if mode == "check":
                if ext == ".json":
                    json.loads(raw)
                else:
                    # Compile without importing, executing or writing a bytecode file.
                    compile(raw, name, "exec", dont_inherit=True)
            else:
                for number, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
                    if task.casefold() in line.casefold():
                        stats["hits"] += 1
                        if len(details) < 40:
                            details.append(f"{name}:{number}")
        except (ValueError, SyntaxError, RecursionError, OverflowError, OSError) as exc:
            stats["errors"] += 1
            if len(details) < 40:
                details.append(
                    f"{name}:{getattr(exc, 'lineno', '?')} {getattr(exc, 'msg', type(exc).__name__)}"
                )
    if mode == "map":
        print(f"Inventory · {stats['matched']} matching file{'s' if stats['matched'] != 1 else ''}")
        print("  ".join(f"{ext} {count}" for ext, count in types.most_common(15)))
    elif mode == "check":
        print(
            f"Python / JSON · {stats['read']} checked · {stats['errors']} error{'s' if stats['errors'] != 1 else ''}"
        )
    else:
        matches = f"{stats['hits']} matching line{'s' if stats['hits'] != 1 else ''}"
        print(
            f"Literal search · {matches} in {stats['read']} file{'s' if stats['read'] != 1 else ''} searched"
        )
    print(" · ".join(f"{key} {n}" for key, n in stats.items()) or "No visible files")
    print("\n".join(details))
    if len(details) == 40:
        print("Showing the first 40 entries.")
    return int(
        bool(stats["errors"] or stats["unreadable"] or stats["file limit reached"] or stats["size skipped"])
    )


if __name__ == "__main__":
    sys.exit(inspect(Path.cwd(), sys.argv[1], sys.argv[2]))
