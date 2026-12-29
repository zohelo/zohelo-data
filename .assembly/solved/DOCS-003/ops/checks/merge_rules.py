"""Checks the merge settings of the repository and its rules against the written ones.

Only squash merges are allowed, and a change may be merged only when the checks "check" and "check-portal" are required.
"""

from __future__ import annotations

import os
from typing import Any

import requests

API = "https://api.github.com"
TIMEOUT = 30
ALLOWED = "squash"
WAYS = {"merge": "allow_merge_commit", "rebase": "allow_rebase_merge", "squash": "allow_squash_merge"}
NAMES = {"merge": "merge commit", "rebase": "rebase", "squash": "squash"}
REQUIRED = ("check", "check-portal")


def check() -> int:
    """Prints what to change in the merge settings and the rules; answers 1 when something must change, else 0."""
    repository = os.environ["GITHUB_REPOSITORY"]
    setting = f"https://github.com/{repository}/settings"
    repo = _get("")
    rules = _get("/rules/branches/main")
    lines = _lines(_allowed_ways(repo, rules), _required(rules), setting)
    if not lines:
        print("good")
        return 0
    for line in lines:
        print(line)
    return 1


def _get(path: str) -> Any:
    """The JSON that GitHub answers for a path under the repository; a refusal breaks off."""
    url = f"{API}/repos/{os.environ['GITHUB_REPOSITORY']}{path}"
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}
    response = requests.get(url, headers=headers, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def _allowed_ways(repo: dict[str, Any], rules: list[dict[str, Any]]) -> set[str]:
    """The ways to merge that the repository allows and that every rule of pull requests allows."""
    ways = {way for way, field in WAYS.items() if repo.get(field, True)}
    for rule in rules:
        if rule["type"] == "pull_request":
            ways &= set(rule["parameters"]["allowed_merge_methods"])
    return ways


def _required(rules: list[dict[str, Any]]) -> set[str]:
    """The names of the checks that the rules require."""
    found: set[str] = set()
    for rule in rules:
        if rule["type"] == "required_status_checks":
            found |= {check["context"] for check in rule["parameters"]["required_status_checks"]}
    return found


def _lines(ways: set[str], required: set[str], setting: str) -> list[str]:
    """One line for each change still to make."""
    lines: list[str] = []
    off = [NAMES[way] for way in WAYS if way in ways and way != ALLOWED]
    if off:
        lines.append(f"switch off: {', '.join(off)} ({setting})")
    if ALLOWED not in ways:
        lines.append(f"switch on: {NAMES[ALLOWED]} ({setting})")
    missing = [name for name in REQUIRED if name not in required]
    if missing:
        lines.append(f"make required: {', '.join(missing)} ({setting}/rules)")
    return lines
