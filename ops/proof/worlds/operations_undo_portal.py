"""What the checks of OPER-048 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
import json
import os
from typing import Any
from unittest import mock

import requests

from ops.proof.conditions import event, holds
from ops.proof.stand_in import stand_in
from ops.proof.workflow import starts, workflow

FILE = "deploy-portal.yml"
PROJECT = "https://api.cloudflare.com/client/v4/accounts/account-1/pages/projects/zohelo-data"
DOOR, HEALTH = "https://data.zohelo.com/", "https://zohelo-data.pages.dev/api/health"
BEHIND = "https://data.zohelo.com/api/programs/search"
SIGN_IN = "https://small.cloudflareaccess.com/cdn-cgi/access/login/data.zohelo.com"
KEYS = {"PORTAL_CHECK_KEY_ID": "check.access", "PORTAL_CHECK_KEY": "made-up-word"}


def deployment(name: str, result: str = "success", stage: str = "deploy") -> dict[str, Any]:
    """One version: C was made after B, B after A."""
    return {
        "id": f"id-{name}",
        "environment": "production",
        "created_on": f"2026-12-2{ord(name) - ord('A') + 1}T10:00:00.000000Z",
        "latest_stage": {"name": stage, "status": result},
        "deployment_trigger": {"metadata": {"branch": "main", "commit_hash": f"commit-of-{name}"}},
    }


class Portal:
    """The portal and Cloudflare. `answers` holds the answers to one address, the last one for ever."""

    def __init__(self, *deployments: dict[str, Any], now: str = "C", keys: bool = True, **answers: list[int]) -> None:
        self.deployments, self.now, self.keys = list(deployments), now, keys
        self.answers = {"door": [302], "health": [302], "behind": [200], **answers}
        self.back: list[str] = []
        self.opened: dict[str, str] = {}
        self.closed: list[str] = []
        self.asked: list[str] = []

    def start(self, way: str) -> Portal:
        """Runs the program once."""

        def raise_alert(cause: str, *words: Any, **more: Any) -> None:
            self.opened[cause] = " | ".join(str(word) for word in [*words, *more.values()])

        settings = {"PLATFORM_DEPLOY_TOKEN": "t", "PLATFORM_ACCOUNT_ID": "account-1", **dict.fromkeys(KEYS, "")}
        printed = io.StringIO()
        with (
            mock.patch.object(
                requests.sessions.Session, "request", lambda _, method, url, **given: self._answer(method, url, given)
            ),
            mock.patch("time.sleep"),
            mock.patch.dict(os.environ, {**settings, **(KEYS if self.keys else {})}),
            stand_in(
                "ops.alerts.cause",
                raise_alert=raise_alert,
                close_alert=lambda cause, *_, **__: self.closed.append(cause),
            ),
            redirect_stdout(printed),
        ):
            self.code = importlib.import_module("ops.runs.undo_portal").main([way])
        self.said = printed.getvalue()
        return self

    def _answer(self, method: str, url: str, given: dict[str, Any]) -> requests.Response:
        answer = requests.Response()
        answer.status_code, answer.url, answer._content = 200, url, b"{}"
        place = url.partition("?")[0]
        if place.startswith(PROJECT):
            answer._content = json.dumps({"success": True, "result": self._cloudflare(method.upper(), place)}).encode()
            return answer
        name = {DOOR: "door", HEALTH: "health", BEHIND: "behind"}.get(place)
        assert name, f"{url} is not an address of this check"
        assert given.get("allow_redirects") is False, "the question follows the redirect to the sign-in"
        if name == "behind":
            sent = dict(given.get("headers") or {})
            assert sent.get("CF-Access-Client-Id") == KEYS["PORTAL_CHECK_KEY_ID"], "the key is not sent"
            assert sent.get("CF-Access-Client-Secret") == KEYS["PORTAL_CHECK_KEY"], "the key is not sent"
        self.asked.append(name)
        left = self.answers[name]
        answer.status_code = left.pop(0) if len(left) > 1 else left[0]
        if self.back:
            answer.status_code = 200 if name == "behind" else 302
        if answer.status_code == 302:
            answer.headers["Location"] = SIGN_IN
        return answer

    def _cloudflare(self, method: str, place: str) -> Any:
        rest = place.removeprefix(PROJECT).strip("/").split("/")
        if method == "POST" and rest[0] == "deployments" and rest[2:] == ["rollback"]:
            self.back.append(rest[1].removeprefix("id-"))
            self.now = self.back[-1]
        by_name = {one["id"]: one for one in self.deployments}
        if rest == ["deployments"]:
            return self.deployments
        return {
            "name": "zohelo-data",
            "canonical_deployment": by_name[f"id-{self.now}"],
            "latest_deployment": self.deployments[0],
        }

    def result(self) -> str:
        """The code, what was put back and the alerts."""
        return f"code {self.code}, back {self.back}, alerts {sorted(self.opened)}"


THREE = (deployment("C"), deployment("B", "failure"), deployment("A"))


def check(**answers: Any) -> str:
    """The check of a new version."""
    return Portal(*THREE, **answers).start("check").result()


def undone() -> str:
    """The portal behind the sign-in answers 503 each time."""
    portal = Portal(*THREE, behind=[503]).start("check")
    named = "commit-of-A" in portal.opened.get("portal:undone", "") and "commit-of-A" in portal.said
    questions = portal.asked[:9].count("behind")
    return f"{portal.result()}, {'its commit is named' if named else portal.opened}, {questions} questions"


def no_key() -> str:
    """The two settings are empty."""
    portal = Portal(*THREE, keys=False).start("check")
    line = "the portal itself was not asked: no key"
    return (
        f"{portal.result()}, {line if line in portal.said else portal.said}, {portal.asked.count('behind')} questions"
    )


def refused(status: int) -> str:
    """The key is refused."""
    portal = Portal(*THREE, behind=[status]).start("check")
    return f"{portal.result()}, {'the owner' if 'the owner' in portal.opened.get('portal:key', '') else 'nobody'}"


def closes() -> str:
    """A good check closes both alerts."""
    return ", ".join(sorted(set(Portal(*THREE).start("check").closed)))


def none_before() -> str:
    """There is only the present version."""
    portal = Portal(deployment("C"), behind=[503]).start("check")
    words = "no good version before"
    return f"{portal.result()}: {words if words in portal.opened.get('portal:undone', '') else portal.opened}"


def by_hand() -> list[str]:
    """What the job deploy starts with undo = yes, on main."""
    values = event(undo="yes")
    steps = [
        step
        for step in workflow(FILE)["jobs"]["deploy"]["steps"]
        if "run" in step and holds(step.get("if", "'yes'"), values)
    ]
    return [command for step in steps for command in starts(step)]


def order() -> str:
    """The step of the check stands between the deploy and the release, and has its settings."""
    given = workflow(FILE)["jobs"]["deploy"]
    named = [step for step in given["steps"] if "run" in step]
    at = {
        words: next(n for n, step in enumerate(named) if words in step["run"])
        for words in ("pages deploy", "undo_portal check", "gh release")
    }
    names = {*KEYS, "GITHUB_TOKEN", "PLATFORM_DEPLOY_TOKEN", "PLATFORM_ACCOUNT_ID"}
    lacks = sorted(names - set(named[at["undo_portal check"]].get("env", {})))
    return f"{sorted(at, key=lambda words: at[words])}, lacks {lacks}, issues {given['permissions'].get('issues')}"
