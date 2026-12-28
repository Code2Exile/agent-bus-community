"""A local CLI for the walkthrough. Run only in a disposable, trusted project."""
from pathlib import Path
import sys


def main():
    if len(sys.argv) != 2:
        print("Expected one task.")
        return 2
    source = Path("brief.txt")
    if not source.is_file():
        print("Create brief.txt in the project folder and retry.")
        return 1
    brief = source.read_text(encoding="utf-8-sig").strip()
    if not brief:
        print("Add a project description to brief.txt and retry.")
        return 1
    text = f"Project: {brief}\nTask: {sys.argv[1]}\nWords in brief: {len(brief.split())}\n"
    try:
        with Path("report.txt").open("x", encoding="utf-8") as report:
            report.write(text)
    except FileExistsError:
        print("report.txt already exists. Move it before retrying.")
        return 1
    print("Created report.txt")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
