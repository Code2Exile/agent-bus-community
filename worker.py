"""Offline demo. Inspect directory entries only, without opening project files."""

from pathlib import Path
import sys


def main():
    files = folders = tests = docs = 0
    for entry in Path.cwd().iterdir():
        if entry.name.startswith(".") or entry.is_symlink():
            continue
        if entry.is_dir():
            folders += 1
            tests += entry.name.lower() in ("test", "tests")
            docs += entry.name.lower() == "docs"
        elif entry.is_file():
            files += 1
            tests += entry.name.startswith("test_")
            docs += entry.suffix.lower() in (".md", ".rst")
    print("Demo only. No AI or network calls.")
    print(f"Project root: {files} visible files, {folders} folders.")
    print(f"Test entries: {tests}. Documentation entries: {docs}.")
    if len(sys.argv) > 1:
        print(f"Task received ({len(sys.argv[1])} characters).")


if __name__ == "__main__":
    main()
