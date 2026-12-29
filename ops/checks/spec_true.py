"""Checks that a pull request changing a program says whether the requirements it names stay true.

A requirement named by an issue that the pull request closes must be answered in the pull request, or its entry in
01_SRS.md must change with it. A pull request from a branch that begins with "line/" is not asked.
Each week the program files that no part of the design names and the built requirements without a record are listed.
"""

from __future__ import annotations

import json
import os
import pathlib
from pathlib import Path
import re
import subprocess
from typing import Any

import requests

from ingestion.common.report import step_summary

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ".spec-engine/changes/zohelo-data"
SRS_FILE = f"{FOLDER}/01_SRS.md"
REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "zohelo/zohelo-data")
GITHUB_API_URL = "https://api.github.com"
TIMEOUT = 30
PROGRAM_SUFFIXES = (".py", ".sql", ".ts", ".tsx", ".js", ".mjs")
EXCLUDED_FOLDERS = ("proof", "node_modules", "dist", "target")


def event() -> dict[str, Any]:
    """The pull request of the event file of this run."""
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as handle:
        return json.load(handle)["pull_request"]


def changed_files() -> list[str]:
    """The files that the pull request changes against its base branch."""
    base = os.environ["BASE_REF"]
    done = subprocess.run(
        ["git", "diff", "--name-only", "--no-renames", f"origin/{base}...HEAD"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    return [line for line in done.stdout.splitlines() if line]


def base_srs() -> str:
    """The text of the requirements file in the base branch."""
    base = os.environ["BASE_REF"]
    done = subprocess.run(
        ["git", "show", f"origin/{base}:{SRS_FILE}"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    return done.stdout


def is_program(path: str) -> bool:
    """Whether a changed file is a program that a requirement must name."""
    parts = path.split("/")
    if path.endswith(".md") or parts[0] == "docs" or path.startswith("ops/proof/"):
        return False
    return not any(part.startswith(".") for part in parts[:-1])


def requirement_entries(text: str) -> dict[str, str]:
    """The entries of the requirements, each by its number, as the lines of the entry."""
    entries: dict[str, str] = {}
    number = ""
    for line in text.splitlines():
        if not line:
            number = ""
        elif match := re.match(r"- ([A-Z]+-\d+) ", line):
            number = match.group(1)
            entries[number] = line
        elif number:
            entries[number] += "\n" + line
    return entries


def issue_text(number: str) -> str:
    """The body of an issue of the repository, read from GitHub."""
    token = os.environ.get("GITHUB_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    answer = requests.get(
        f"{GITHUB_API_URL}/repos/{REPOSITORY}/issues/{number}",
        headers=headers,
        timeout=TIMEOUT,
    )
    answer.raise_for_status()
    return answer.json()["body"] or ""


def wanted(body: str) -> list[str]:
    """The requirement numbers named by the issues that the pull request closes, each once."""
    named: list[str] = []
    for number in re.findall(r"(?i)\b(?:closes|fixes|resolves)\s+#(\d+)", body):
        named.extend(re.findall(r"\b[A-Z]+-\d+\b", issue_text(number)))
    return list(dict.fromkeys(named))


def verdict(requirement: str, body: str, moved: bool) -> str:
    """The line that refuses a requirement, or an empty text when it is answered."""
    if moved or f"Requirement: {requirement} unchanged" in body:
        return ""
    if f"Requirement: {requirement} changed" in body:
        return f"refused: {requirement} is not changed in 01_SRS.md"
    return (
        f"refused: {requirement} unchanged or changed? "
        f'Write "Requirement: {requirement} unchanged" or change it in 01_SRS.md'
    )


def refusals(body: str) -> list[str]:
    """The refusals for the requirements that the closed issues name and that have an entry."""
    now = requirement_entries(pathlib.Path(ROOT, SRS_FILE).read_text(encoding="utf-8"))
    before = requirement_entries(base_srs())
    found: list[str] = []
    for requirement in wanted(body):
        if requirement not in now:
            continue
        line = verdict(requirement, body, before.get(requirement) != now[requirement])
        if line:
            found.append(line)
    return found


def pull_request() -> int:
    """Asks for each requirement of the closed issues whether it stays true; 1 when one is refused."""
    pr = event()
    if pr["head"]["ref"].startswith("line/") or not any(is_program(path) for path in changed_files()):
        return 0
    found = refusals(pr["body"] or "")
    if not found:
        return 0
    for line in found:
        print(line)
    step_summary("\n".join(found))
    return 1


def design_paths() -> list[str]:
    """The paths that the parts of the design name, each a file or a folder."""
    design = json.loads(Path(ROOT, FOLDER, "design.json").read_text(encoding="utf-8"))
    return [path for module in design["modules"] for path in module["paths"]]


def in_part(path: str, paths: list[str]) -> bool:
    """Whether a file lies in a part: it is one of the paths or stands in a folder of them."""
    return any(path == name or path.startswith(name.rstrip("/") + "/") for name in paths)


def is_checked(path: str) -> bool:
    """Whether a file is a program that must belong to a part of the design."""
    parts = path.split("/")
    if not path.endswith(PROGRAM_SUFFIXES):
        return False
    return not any(part.startswith(".") or part in EXCLUDED_FOLDERS for part in parts[:-1])


def without_part() -> list[str]:
    """The program files of the repository that no part of the design names, in order."""
    done = subprocess.run(["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, encoding="utf-8")
    paths = design_paths()
    return sorted(path for path in done.stdout.splitlines() if is_checked(path) and not in_part(path, paths))


def in_brownfield(name: str) -> bool:
    """Whether a name stands in a file of the brownfield notes."""
    folder = Path(ROOT, ".spec-engine/brownfield")
    if not folder.is_dir():
        return False
    return any(name in path.read_text(encoding="utf-8") for path in folder.rglob("*") if path.is_file())


def has_record(source: str) -> bool:
    """Whether a Source line names a record: a file of the repository or a number in the brownfield notes."""
    for item in re.findall(r"existing ([^,\n]+)", source):
        name = item.strip()
        if Path(ROOT, name).is_file() or in_brownfield(name):
            return True
    return False


def backlog_tickets() -> list[dict[str, Any]]:
    """The tickets of the backlog file, at the top or in its releases."""
    backlog = json.loads(Path(ROOT, FOLDER, "03_BACKLOG.json").read_text(encoding="utf-8"))
    tickets = list(backlog.get("tickets", []))
    for release in backlog.get("releases", []):
        tickets.extend(release.get("tickets", []))
    return tickets


def has_proof(requirement: str) -> bool:
    """Whether a ticket of the backlog with this requirement has a file of ops/proof that exists."""
    names = [
        name
        for ticket in backlog_tickets()
        if requirement in ticket.get("requirements", [])
        for name in ticket.get("target_files", []) + ticket.get("new_files", [])
    ]
    return any(name.startswith("ops/proof/") and Path(ROOT, name).is_file() for name in names)


def built_without_record() -> list[str]:
    """The requirements marked built that have neither a record nor a proof, in order."""
    entries = requirement_entries(pathlib.Path(ROOT, SRS_FILE).read_text(encoding="utf-8"))
    return [
        number
        for number, entry in entries.items()
        if "Status: built" in entry
        and not has_record("\n".join(re.findall(r"Source:(.*)", entry)))
        and not has_proof(number)
    ]


def listing(label: str, names: list[str]) -> str:
    """One line of the weekly list: the count, the label and the names after a colon."""
    tail = f": {', '.join(names)}" if names else ""
    return f"{len(names)} {label}{tail}"


def week() -> int:
    """Lists in the summary the program files without a part and the built requirements without a record."""
    lines = [listing("without a part", without_part()), listing("built without a record", built_without_record())]
    for line in lines:
        print(line)
    step_summary("\n".join(lines))
    return 0
