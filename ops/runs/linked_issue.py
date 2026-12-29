"""Checks that the pull request is linked to an open task or bug, as required."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import requests

GITHUB_API_URL = "https://api.github.com"


def _get_env_vars() -> tuple[str, str, str]:
    """Gets and validates GitHub environment variables."""
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    return event_path, token, repository


def _load_event(event_path: str) -> dict[str, Any]:
    """Loads GitHub event JSON file."""
    if not isinstance(event_path, str) or not event_path:
        return {}
    try:
        with open(event_path, encoding="utf-8") as file:
            data: Any = json.load(file)
            if isinstance(data, dict):
                return data
    except (OSError, ValueError):
        return {}
    return {}


def _is_dependabot(pull_request: dict[str, Any]) -> bool:
    """Checks if the pull request is created by dependabot."""
    user = pull_request.get("user")
    if isinstance(user, dict):
        login = user.get("login")
        if isinstance(login, str) and login == "dependabot[bot]":
            return True
    return False


def _extract_issues(body: str, default_repo: str) -> list[tuple[str, int]]:
    """Extracts (repo, issue_number) tuples linked via close/fix/resolve keywords."""
    issues: list[tuple[str, int]] = []
    for line in body.splitlines():
        if re.search(r"(close|fix|resolve)", line, re.IGNORECASE):
            matches = re.findall(r"(?:([a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+))?#([0-9]+)", line)
            for repo_part, num_str in matches:
                if isinstance(repo_part, str) and isinstance(num_str, str) and num_str.isdigit():
                    repo = repo_part if repo_part else default_repo
                    issues.append((repo, int(num_str)))
    return issues


def _verify_issue(repository: str, issue_num: int, token: str) -> bool:
    """Queries GitHub API to verify if the issue is an open Task or Bug without verify-only label."""
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    session = requests.Session()
    session.headers.update(headers)
    url = f"{GITHUB_API_URL}/repos/{repository}/issues/{issue_num}"
    try:
        response = session.get(url, timeout=30)
    except requests.RequestException:
        return False
    if response.status_code != 200:
        return False
    data: Any = response.json()
    if not isinstance(data, dict) or data.get("state") != "open" or data.get("pull_request") is not None:
        return False
    itype = data.get("type")
    if not isinstance(itype, dict) or itype.get("name") not in ("Task", "Bug"):
        return False
    labels = data.get("labels")
    if isinstance(labels, list):
        for label in labels:
            if isinstance(label, dict) and label.get("name") == "verify-only":
                return False
    return True


def main() -> int:
    """Checks the pull request linked issue and exits with 0 if valid, 1 otherwise."""
    event_path, token, repository = _get_env_vars()
    if not event_path or not token or not repository:
        print("Closes # error: missing environment variables")
        return 1
    event = _load_event(event_path)
    pr = event.get("pull_request")
    if not isinstance(pr, dict):
        print("Closes # error: invalid pull_request event")
        return 1
    if _is_dependabot(pr):
        return 0
    body = pr.get("body")
    if not isinstance(body, str):
        print("Closes # error: missing body")
        return 1
    issues = _extract_issues(body, repository)
    if not issues:
        print("Closes # error: no linked issue found")
        return 1
    for repo, num in issues:
        if _verify_issue(repo, num, token):
            return 0
    print("Closes # error: no valid open task or bug linked")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
