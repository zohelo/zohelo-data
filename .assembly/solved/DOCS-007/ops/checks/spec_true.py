"""Checks that a pull request changing a program says whether the requirements it names stay true.

A requirement named by an issue that the pull request closes must be answered in the pull request, or its entry in
01_SRS.md must change with it. A pull request from a branch that begins with "line/" is not asked.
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
