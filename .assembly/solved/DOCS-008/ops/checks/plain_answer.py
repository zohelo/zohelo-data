"""Checks an answer to the owner: three parts in plain words, and no technical words.

Run as `python -m ops.checks.plain_answer <file>`: prints "good" and ends with 0, or prints one line for each fault
and ends with 1. The technical words and their plain words are read from docs/answers.md at every run.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
PARTS = ["What was found", "What will happen", "What you have to do"]
HEADING = re.compile(r"^#{1,6} (.+?)\s*$")


def sections_of(text: str) -> list[tuple[str, str]]:
    """The headings of the answer, each with the text under it up to the next heading."""
    sections: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading:
            sections.append((heading.group(1), []))
        elif sections:
            sections[-1][1].append(line)
    return [(name, "\n".join(lines)) for name, lines in sections]


def missing_faults(names: list[str]) -> list[str]:
    """One fault for each part that the answer does not have."""
    return [f'refused: the part "{part}" is missing' for part in PARTS if part not in names]


def empty_faults(sections: list[tuple[str, str]]) -> list[str]:
    """One fault for each part whose text is empty."""
    return [f'refused: the part "{name}" is empty' for name, body in sections if name in PARTS and not body.strip()]


def order_faults(names: list[str]) -> list[str]:
    """The fault when the parts stand in another order than the one of PARTS."""
    found = [name for name in names if name in PARTS]
    if found == [part for part in PARTS if part in found]:
        return []
    return ["refused: the parts are not in their order"]


def part_faults(text: str) -> list[str]:
    """The faults of the three parts: a part missing, empty, or out of its order."""
    sections = sections_of(text)
    names = [name for name, _ in sections]
    return missing_faults(names) + empty_faults(sections) + order_faults(names)


def technical_words(root: Path) -> list[tuple[str, str]]:
    """The technical words with their plain words, from the first table of docs/answers.md."""
    rows: list[tuple[str, str]] = []
    for line in (root / "docs" / "answers.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            if rows:
                break
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells[0] == "Technical word" or set(cells[0]) <= set("-:"):
            continue
        rows.append((cells[0], cells[1]))
    return rows


def word_faults(text: str, root: Path) -> list[str]:
    """One fault for each technical word in the text, named once, in the order of the list."""
    cleaned = re.sub(r"https?://\S+", " ", re.sub(r"`[^`]*`", " ", text))
    faults: list[str] = []
    for word, plain in technical_words(root):
        if re.search(rf"(?<!\w){re.escape(word)}s?(?!\w)", cleaned, re.IGNORECASE):
            faults.append(f'refused: "{word}": say "{plain}"')
    return faults


def main(arguments: list[str] | None = None) -> int:
    """Checks the answer in the file that is named; prints the faults, or "good", and returns 0 or 1."""
    parser = argparse.ArgumentParser(description="Checks an answer to the owner in plain words.")
    parser.add_argument("file", type=Path, help="the answer, in Markdown")
    options = parser.parse_args(arguments)
    text = options.file.read_text(encoding="utf-8")
    faults = part_faults(text) + word_faults(text, ROOT)
    if not faults:
        print("good")
        return 0
    for fault in faults:
        print(fault)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
