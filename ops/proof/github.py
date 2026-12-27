"""Stands in for GitHub: every request of the library `requests` in this process is answered here, none leaves.

    from ops.proof.github import GitHub

    with GitHub(runs=[{"id": 81, "conclusion": "success"}]) as github:
        github.answers["GET /repos/zohelo/zohelo-data/rulesets"] = [...]
        ...
        [issue["title"] for issue in github.open_issues()]

It knows the issues (list, read, open, change, comment), the runs of the workflows (list, read, jobs, start) and
whatever `answers` holds: "<METHOD> <path>" to the JSON of the answer, to a number (the status of a refusal) or to a
function that gets the parameters or the sent JSON. Another address is answered with 404. A run needs only the fields
that matter; the others are filled in. `sent` holds every request that changes something.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
import json
import os
import re
from typing import Any
from unittest import mock

import requests

REPOSITORY = "zohelo/zohelo-data"
API = "https://api.github.com"
HOME = f"/repos/{REPOSITORY}"
NOW = "2026-12-27T12:00:00Z"
SETTINGS = {
    "GITHUB_REPOSITORY": REPOSITORY,
    "GITHUB_TOKEN": "made-up-word",
    "GH_TOKEN": "made-up-word",
    "GITHUB_RUN_ID": "77",
    "GITHUB_SERVER_URL": "https://github.com",
    "GITHUB_API_URL": API,
}


class GitHub(AbstractContextManager["GitHub"]):
    """`issues` and `runs` as GitHub shows them, `comments` by the number of the issue."""

    def __init__(self, issues: list[dict[str, Any]] | None = None, runs: list[dict[str, Any]] | None = None) -> None:
        self.issues: list[dict[str, Any]] = []
        self.runs = [_run(run) for run in runs or []]
        self.comments: dict[int, list[str]] = {}
        self.jobs: dict[int, list[dict[str, Any]]] = {}
        self.answers: dict[str, Any] = {}
        self.sent: list[tuple[str, str, Any]] = []
        self.now = NOW
        for issue in issues or []:
            self._open(issue)
        self._patches: list[Any] = [
            mock.patch.object(requests.sessions.Session, "request", self._request()),
            mock.patch.dict(os.environ, SETTINGS),
        ]

    def __enter__(self) -> GitHub:
        for patch in self._patches:
            patch.start()
        return self

    def __exit__(self, *_: object) -> None:
        for patch in reversed(self._patches):
            patch.stop()

    def open_issues(self) -> list[dict[str, Any]]:
        """The issues that are open, the oldest first."""
        return [issue for issue in self.issues if issue["state"] == "open"]

    def text(self, issue: dict[str, Any]) -> str:
        """The issue with all its comments, as a reader sees it (without hidden marks)."""
        parts = [issue["title"], issue["body"] or "", *self.comments.get(issue["number"], [])]
        return re.sub(r"<!--.*?-->", "", "\n".join(parts), flags=re.DOTALL)

    def started(self) -> list[dict[str, Any]]:
        """What was sent to start a workflow, in order: {"workflow": file, "ref": ..., "inputs": {...}}."""
        found = [(re.search(r"/workflows/([^/]+)/dispatches$", path), body) for _, path, body in self.sent]
        return [{"workflow": match[1], **(body or {})} for match, body in found if match]

    def _request(self) -> Callable[..., requests.Response]:
        def request(_: Any, method: str, url: str, **given: Any) -> requests.Response:
            body = given.get("json")
            if body is None and given.get("data"):
                body = json.loads(given["data"])
            query = dict(re.findall(r"([^?&=]+)=([^&]*)", url.partition("?")[2])) | (given.get("params") or {})
            path = url.partition("?")[0].removeprefix(API)
            status, answer = self._answer(method.upper(), path, query, body)
            return _response(url, status, answer)

        return request

    def _answer(self, method: str, path: str, query: dict[str, Any], body: Any) -> tuple[int, Any]:
        if method != "GET":
            self.sent.append((method, path, body))
        known = self.answers.get(f"{method} {path}")
        if known is not None:
            known = known(query if method == "GET" else body) if callable(known) else known
            return (known, {"message": "refused"}) if type(known) is int else (200, known)
        for pattern, answer in (
            (rf"{HOME}/issues", self._issues),
            (rf"{HOME}/issues/(\d+)", self._issue),
            (rf"{HOME}/issues/(\d+)/comments", self._comments),
            (rf"{HOME}/issues/(\d+)/(?:labels|sub_issues|assignees)", lambda *_: (200, [])),
            (rf"{HOME}/actions/(?:workflows/([^/]+)/)?runs", self._runs),
            (rf"{HOME}/actions/runs/(\d+)", self._one_run),
            (rf"{HOME}/actions/runs/(\d+)/jobs", self._jobs),
            (rf"{HOME}/actions/workflows/([^/]+)/dispatches", lambda *_: (204, None)),
        ):
            match = re.fullmatch(pattern, path)
            if match:
                return answer(method, query, body, *match.groups())
        return 404, {"message": f"ops/proof/github.py does not know {method} {path}"}

    def _open(self, given: dict[str, Any]) -> dict[str, Any]:
        number = given.get("number", 100 + len(self.issues))
        labels = [label if isinstance(label, dict) else {"name": label} for label in given.get("labels") or []]
        issue = {
            "id": 9000 + number,
            "number": number,
            "state": "open",
            "body": "",
            "created_at": self.now,
            "closed_at": None,
            "html_url": f"https://github.com/{REPOSITORY}/issues/{number}",
            **given,
            "labels": labels,
        }
        self.issues.append(issue)
        return issue

    def _issues(self, method: str, query: dict[str, Any], body: Any) -> tuple[int, Any]:
        if method == "POST":
            return 201, self._open(body)
        state, wanted = query.get("state", "open"), [x for x in str(query.get("labels", "")).split(",") if x]
        found = [
            issue
            for issue in reversed(self.issues)
            if state in ("all", issue["state"]) and set(wanted) <= {label["name"] for label in issue["labels"]}
        ]
        return 200, _page(found, query)

    def _issue(self, method: str, _: Any, body: Any, number: str) -> tuple[int, Any]:
        found = next((issue for issue in self.issues if issue["number"] == int(number)), None)
        if found is None:
            return 404, {"message": "Not Found"}
        if method == "PATCH":
            found.update({name: value for name, value in body.items() if name != "labels"})
            found["closed_at"] = self.now if found["state"] == "closed" else None
        return 200, found

    def _comments(self, method: str, query: dict[str, Any], body: Any, number: str) -> tuple[int, Any]:
        texts = self.comments.setdefault(int(number), [])
        if method == "POST":
            texts.append(body["body"])
            return 201, {"body": body["body"], "html_url": f"https://github.com/{REPOSITORY}/issues/{number}#c"}
        return 200, _page([{"body": text} for text in texts], query)

    def _runs(self, _: str, query: dict[str, Any], __: Any, workflow: str | None) -> tuple[int, Any]:
        first, _dots, last = str(query.get("created", "")).partition("..")
        since = first.lstrip(">=")
        exact = first == since and not last
        found = [
            run
            for run in self.runs
            if (not workflow or run["path"].endswith(f"/{workflow}"))
            and query.get("event") in (None, run["event"])
            and query.get("status") in (None, run["status"], run["conclusion"])
            and query.get("actor") in (None, run["triggering_actor"]["login"])
            and query.get("branch") in (None, run["head_branch"])
            and (run["created_at"].startswith(since) if exact else since <= run["created_at"][: len(since)])
            and (not last or run["created_at"][: len(last)] <= last)
        ]
        found.sort(key=lambda run: run["created_at"], reverse=True)
        return 200, {"total_count": len(found), "workflow_runs": _page(found[:1000], query)}

    def _one_run(self, _: str, __: Any, ___: Any, number: str) -> tuple[int, Any]:
        found = next((run for run in self.runs if run["id"] == int(number)), None)
        return (200, found) if found else (404, {"message": "Not Found"})

    def _jobs(self, _: str, query: dict[str, Any], __: Any, number: str) -> tuple[int, Any]:
        jobs = self.jobs.get(int(number), [])
        return 200, {"total_count": len(jobs), "jobs": _page(jobs, query)}


def _run(given: dict[str, Any]) -> dict[str, Any]:
    number, created = given["id"], given.get("created_at", NOW)
    return {
        "name": "Pipeline",
        "display_title": "Pipeline",
        "path": ".github/workflows/pipeline.yml",
        "event": "workflow_dispatch",
        "status": "completed",
        "conclusion": "success",
        "head_branch": "main",
        "created_at": created,
        "run_started_at": created,
        "updated_at": created,
        "run_attempt": 1,
        "html_url": f"https://github.com/{REPOSITORY}/actions/runs/{number}",
        "actor": {"login": "github-actions[bot]"},
        "triggering_actor": {"login": "github-actions[bot]"},
        **given,
    }


def _page(items: list[Any], query: dict[str, Any]) -> list[Any]:
    size, page = int(query.get("per_page", 30)), int(query.get("page", 1))
    return items[(page - 1) * size : page * size]


def _response(url: str, status: int, answer: Any) -> requests.Response:
    made = requests.Response()
    made.status_code, made.url, made.reason = status, url, "refused" if status >= 400 else "OK"
    made._content = b"" if answer is None else json.dumps(answer).encode()
    made.headers["Content-Type"] = "application/json"
    return made
