"""What a failed check says: the words of each check of warehouse/tests (QUAL-004)."""

from __future__ import annotations

import fnmatch
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORDS = Path(__file__).resolve().parent / "sentences.yaml"
MARK = "-- sentence:"


def _words() -> dict[str, Any]:
    """The contents of sentences.yaml: its groups and its sentences."""
    with WORDS.open(encoding="utf-8") as handle:
        data: dict[str, Any] = yaml.safe_load(handle)
    return data


def _own_sentence(check: str, root: Path) -> str:
    """The words of the line "-- sentence: <words>" in warehouse/tests/<check>.sql, or "" when there is none."""
    path = root / "warehouse" / "tests" / f"{check}.sql"
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith(MARK):
            return line.strip()[len(MARK) :].strip()
    return ""


def _group(check: str, groups: dict[str, str]) -> str:
    """The words of the first group whose pattern fits the name of the check, or "" when none fits."""
    for pattern, words in groups.items():
        if fnmatch.fnmatchcase(check, pattern):
            return words
    return ""


def problem(check: str, root: Path = ROOT) -> str:
    """The words for a check, with <table> and <n> still in them; "" when the check has none."""
    data = _words()
    sentences: dict[str, str] = data["sentences"]
    if check in sentences:
        return sentences[check]
    own = _own_sentence(check, root)
    if own:
        return own
    groups: dict[str, str] = data["groups"]
    return _group(check, groups)


def check_pull_request(root: Path) -> list[str]:
    """The names of the checks in warehouse/tests under root that have no words, in the order of the alphabet."""
    tests = root / "warehouse" / "tests"
    return sorted(path.stem for path in tests.glob("*.sql") if not problem(path.stem, root))
