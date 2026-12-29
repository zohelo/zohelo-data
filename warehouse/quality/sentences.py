"""What a failed check says: the words of each check of warehouse/tests (QUAL-004), the sentence of a failure
(QUAL-012), and the lines the build prints about a failed table (QUAL-013)."""

from __future__ import annotations

import csv
from datetime import date
import fnmatch
import json
import os
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError
import yaml

from ingestion.common import r2

ROOT = Path(__file__).resolve().parents[2]
WORDS = Path(__file__).resolve().parent / "sentences.yaml"
SUBJECTS = ROOT / "warehouse" / "seeds" / "subject_area.csv"
MARK = "-- sentence:"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MAINTAINER = "The maintainer has to act."
STATE = "_control/state/build.json"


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


def _short(table: str) -> str:
    """The name of a table without its schema: gold.fact_prices_monthly -> fact_prices_monthly."""
    return table.rsplit(".", 1)[-1]


def _subjects() -> dict[str, str]:
    """The name_en of each subject of warehouse/seeds/subject_area.csv, by its key."""
    with SUBJECTS.open(encoding="utf-8", newline="") as handle:
        return {row["subject_area"]: row["name_en"] for row in csv.DictReader(handle)}


def _subject_stays(table: str) -> str:
    """ "Prices stay" or "Labour market stays" for a table fact_<subject>_<frequency>; "The table stays" otherwise."""
    short = _short(table)
    subject = short[len("fact_") :].rsplit("_", 1)[0] if short.startswith("fact_") else ""
    names = _subjects()
    if subject not in names:
        return "The table stays"
    name = names[subject]
    verb = "stay" if name.endswith("s") else "stays"
    return f"{name} {verb}"


def _keep(table: str, last_good: str) -> str:
    """What stays of the table: "<subject> stays as of 20 Dec.", or "The last content stays." without a day."""
    if not last_good:
        return "The last content stays."
    day = date.fromisoformat(last_good)
    return f"{_subject_stays(table)} as of {day.day} {MONTHS[day.month - 1]}."


def _count_words(words: str, rows: int) -> str:
    """The words with <n> filled in; the word after the number loses its s when there is one row."""
    head, sep, tail = words.partition("<n> ")
    if not sep:
        return words
    word, space, rest = tail.partition(" ")
    if rows == 1 and word.endswith("s") and word != "series":
        word = word[:-1]
    return f"{head}{rows} {word}{space}{rest}"


def sentence(check: str, rows: int, table: str, last_good: str) -> str:
    """The sentence of a failed check: its words filled in, then what stays and who has to act."""
    words = problem(check)
    short = _short(table)
    said = _count_words(words, rows).replace("<table>", short) if words else f"{short} did not pass the check {check}."
    return f"{said} {_keep(table, last_good)} {MAINTAINER}"


def check_pull_request(root: Path) -> list[str]:
    """The names of the checks in warehouse/tests under root that have no words, in the order of the alphabet."""
    tests = root / "warehouse" / "tests"
    return sorted(path.stem for path in tests.glob("*.sql") if not problem(path.stem, root))


def _kept(table: str) -> str:
    """The last_good day of the table in _control/state/build.json; "" when the file or the table is missing."""
    client = r2.storage_client()
    bucket = os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]
    try:
        body = client.get_object(Bucket=bucket, Key=STATE)["Body"].read()
    except ClientError as fault:
        if fault.response["Error"]["Code"] != "NoSuchKey":
            raise
        return ""
    data: list[dict[str, Any]] = json.loads(body)
    for entry in data:
        if entry.get("table") == table and "last_good" in entry:
            return str(entry["last_good"])
    return ""


def _count(line: str) -> int:
    """The number of results of a line "Got 3 results, configured to fail if != 0"."""
    return int(line.split()[1])


def _fails(error: str) -> list[tuple[str, int]]:
    """The name of each failed check in the text of dbt, with its number of results, in the order of the text."""
    found: list[tuple[str, int]] = []
    name = ""
    for line in error.splitlines():
        stripped = line.strip()
        if stripped.startswith("Failure in test "):
            name = stripped[len("Failure in test ") :].split(" (")[0]
        elif stripped.startswith("Got ") and name:
            found.append((name, _count(stripped)))
            name = ""
    return found


def failed(table: str, error: str) -> None:
    """Prints the sentence of every failed check in the text of dbt, or the one line of a table that could not be
    built."""
    last_good = _kept(table)
    found = _fails(error)
    if not found:
        print(f"::error::{_short(table)} could not be built. {_keep(table, last_good)} {MAINTAINER}")
        return
    for check, rows in found:
        print(f"::error::{sentence(check, rows, table, last_good)}")
