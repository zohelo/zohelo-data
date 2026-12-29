"""Checks that every fact has one place: a text of terms is kept in one list, a list made by a script is not
changed, and a paragraph of more than 3 lines is not written in two documents.

A text of terms is a cell of 120 characters or more in warehouse/seed_rows/licence/*.csv. A file of ingestion/register
that holds such a text is refused. A list made by a script is named in ops/checks/made_by_script.yaml; when its check
command does not end with 0, the lines of the list are refused with the command that makes them. A paragraph is a block
of lines between empty lines in a *.md file; the same paragraph of 4 lines or more in two documents is refused.
"""

from __future__ import annotations

import csv
from pathlib import Path
import shlex
import subprocess
import sys

import yaml

LICENCE_DIR = Path("warehouse/seed_rows/licence")
REGISTER_DIR = Path("ingestion/register")
MADE_LIST = Path("ops/checks/made_by_script.yaml")
TERM_LENGTH = 120
CHECK_TIMEOUT = 600  # seconds
PARAGRAPH_LINES = 4  # a paragraph of more than 3 lines is compared


def _words(text: str) -> str:
    """The text with every run of spaces and breaks as one space."""
    return " ".join(text.split())


def _is_term(text: str) -> bool:
    """Whether a cell, as one line, is a text of terms: long enough and not a web address."""
    return len(text) >= TERM_LENGTH and not text.startswith(("http://", "https://"))


def _terms(root: Path) -> list[str]:
    """The cells of the lists of licences that are texts of terms, as one line each."""
    terms: list[str] = []
    for path in sorted((root / LICENCE_DIR).glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as file:
            for row in csv.reader(file):
                for cell in row:
                    text = _words(cell)
                    if _is_term(text):
                        terms.append(text)
    return terms


def _term_faults(root: Path) -> list[str]:
    """One text for each file of the register that holds a text of terms of a list."""
    terms = _terms(root)
    faults: list[str] = []
    for path in sorted((root / REGISTER_DIR).glob("*.yaml")):
        text = _words(path.read_text(encoding="utf-8"))
        if any(term in text for term in terms):
            faults.append(f"{path.relative_to(root).as_posix()}: keep it in the list of terms")
    return faults


def _command(text: str) -> list[str]:
    """The command as arguments; python stands for the Python that runs this check."""
    words = shlex.split(text)
    return [sys.executable, *words[1:]] if words and words[0] == "python" else words


def _differs(root: Path, command: str) -> bool:
    """Whether the check command does not end with 0; it runs in root."""
    try:
        done = subprocess.run(_command(command), cwd=root, capture_output=True, timeout=CHECK_TIMEOUT)
    except subprocess.TimeoutExpired:
        return True
    return done.returncode != 0


def _made_faults(root: Path) -> list[str]:
    """One text for each line of the list whose check fails; each distinct check command runs once."""
    path = root / MADE_LIST
    if not path.exists():
        return []
    lines = yaml.safe_load(path.read_text(encoding="utf-8"))
    results: dict[str, bool] = {}
    faults: list[str] = []
    for line in lines:
        command = line["check"]
        if command not in results:
            results[command] = _differs(root, command)
        if results[command]:
            faults.append(f"{', '.join(line['files'])}: run {line['run']}")
    return faults


def _hidden(rel: Path) -> bool:
    """Folders whose name begins with a dot, and node_modules."""
    return any(part.startswith(".") or part == "node_modules" for part in rel.parts)


def _documents(root: Path) -> list[Path]:
    """The *.md files under root that are not in hidden folders, in their order."""
    return [path for path in sorted(root.rglob("*.md")) if not _hidden(path.relative_to(root))]


def _long_paragraphs(text: str) -> list[str]:
    """The paragraphs of a document of PARAGRAPH_LINES lines or more, each as one line of words."""
    blocks: list[list[str]] = [[]]
    for line in text.splitlines():
        if line.strip():
            blocks[-1].append(line)
        else:
            blocks.append([])
    return [_words(" ".join(block)) for block in blocks if len(block) >= PARAGRAPH_LINES]


def _document_faults(root: Path) -> list[str]:
    """One text for each paragraph that two or more documents hold, with the names of the documents."""
    holders: dict[str, list[str]] = {}
    for path in _documents(root):
        name = path.relative_to(root).as_posix()
        for paragraph in dict.fromkeys(_long_paragraphs(path.read_text(encoding="utf-8"))):
            holders.setdefault(paragraph, []).append(name)
    return [
        f"{' and '.join(sorted(names))}: {len(names)} places hold the same paragraph"
        for names in holders.values()
        if len(names) > 1
    ]


def check_pull_request(root: Path) -> list[str]:
    """Every text that refuses the pull request: repeated terms, a list changed by hand or a repeated paragraph."""
    return [*_term_faults(root), *_made_faults(root), *_document_faults(root)]
