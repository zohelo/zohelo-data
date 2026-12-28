"""Scenario check of STORE-001: the storage refuses to delete young originals.

Written by the architect before the code. ops/cost/lock.py holds the agreed names PREFIX, DAYS, kept, delete, check and
set_lock. The lock stands in the settings of the storage, at the address
https://api.cloudflare.com/client/v4/accounts/<PLATFORM_ACCOUNT_ID>/r2/buckets/<STORAGE_LANDING_BUCKET_NAME>/lock with
"Authorization: Bearer <STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN>". GET gives {"result": {"rules": [...]}}, PUT with
{"rules": [...]} replaces all of them. The rule is

    {"id": "originals-90d", "enabled": true, "prefix": "05_archive/", "condition": {"type": "Age", "maxAgeSeconds":
    7776000}}

check() looks for enabled rules of the kind Age, or Indefinite, whose prefix is the beginning of PREFIX ("" or no
prefix is about every file); the longest counts. When the days are not enough it raises the alert "lock:05_archive/"
for the maintainer with the text "the lock on 05_archive/ is missing" or "the lock on 05_archive/ is 30 days, 90 are
written" and ends with 1; else it closes the alert and ends with 0. An answer that is not 200 ends it with 1, and no
alert is closed. A locked file answers a deletion with the code ObjectLockedByBucketPolicy (Cloudflare, "Bucket locks").

ops/cost/steps.yaml starts check as storage.lock_check with "when: daily".
"""

from __future__ import annotations

import importlib
import json
from typing import Any

import requests

from ops.proof.bucket import bucket
from ops.proof.cases import Cases
from ops.proof.parts import Alerts, alerts, step, web

PROVES = ["ops/cost/lock.py", "ops/cost/steps.yaml", "ops/cost/__init__.py", "ingestion/common/archive.py"]
ADDRESS = "https://api.cloudflare.com/client/v4/accounts/proof/r2/buckets/landing/lock"
DAY = 86400


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.cost.lock")


def lock(days: float | None, prefix: str | None = "05_archive/", enabled: bool = True) -> dict[str, Any]:
    """A rule as the storage gives it; None: for ever."""
    condition = {"type": "Indefinite"} if days is None else {"type": "Age", "maxAgeSeconds": int(days * DAY)}
    return {"id": f"r{days}", "enabled": enabled, "condition": condition, **({"prefix": prefix} if prefix else {})}


def checked(noted: Alerts, *rules: dict[str, Any], status: int = 200) -> str:
    """What the daily check does when the storage has these rules."""
    noted.clear()
    with web(lambda request: (status, {"success": status == 200, "result": {"rules": list(rules)}})) as asked:
        ended = program().check()
    if [request.url for request in asked][:1] != [ADDRESS]:
        return f"asked {[request.url for request in asked]}"
    if asked[0].headers["Authorization"] != "Bearer made-up-word":
        return "asked without the key"
    known = {("lock:05_archive/",): "alert: ", (): ""}.get(tuple(noted.open), "another alert: ")
    closed = "closed" if noted.closed == ["lock:05_archive/"] else "not closed"
    return f"{known}{''.join(noted.open.values()) or closed}, {ended}"


def written(*rules: dict[str, Any]) -> list[Any]:
    """The rules after the lock was written by hand."""
    held = list(rules)

    def answer(request: requests.PreparedRequest) -> tuple[int, Any]:
        if request.method == "PUT" and request.url == ADDRESS:
            held[:] = json.loads(request.body or "{}")["rules"]
        return 200, {"success": True, "result": {"rules": held}}

    with web(answer):
        program().set_lock()
    return sorted(
        f"{rule.get('prefix')} {rule['condition'].get('maxAgeSeconds', 0) // DAY} {rule['enabled']}" for rule in held
    )


def scenarios(cases: Cases, noted: Alerts) -> None:
    """All scenarios of STORE-001."""
    one = "S-STORE-001-1"
    missing = "alert: the lock on 05_archive/ is missing"
    cases.same(one, "90 days written, 0 found", found=lambda: checked(noted), expected=f"{missing}, 1")
    cases.same(one, "it is turned off", found=lambda: checked(noted, lock(90, enabled=False)), expected=f"{missing}, 1")
    other = lock(90, "05_archive/nbp/")
    cases.same(one, "it is on another folder", found=lambda: checked(noted, other), expected=f"{missing}, 1")
    short = "alert: the lock on 05_archive/ is 30 days, 90 are written, 1"
    cases.same(one, "30 days found", found=lambda: checked(noted, lock(30), lock(7, None)), expected=short)
    for words, rules in {
        "90 days found": [lock(30), lock(90)],
        "more than 90 days": [lock(365)],
        "a lock on every file": [lock(90, None)],
        "a lock for ever": [lock(None)],
    }.items():
        cases.same(one, words, found=lambda rules=rules: checked(noted, *rules), expected="closed, 0")
    cases.same(one, "the settings cannot be read", found=lambda: checked(noted, status=403), expected="not closed, 1")
    daily = "ops.cost.lock:check, daily"
    cases.same(one, "the step", found=lambda: step("ops/cost/steps.yaml", "storage.lock_check"), expected=daily)
    by_hand = ["05_archive/ 90 True", "logs/ 7 True"]
    cases.same(one, "written by hand", found=lambda: written(lock(7, "logs/")), expected=by_hand)
    cases.same(one, "written again", found=lambda: written(lock(7, "logs/"), lock(30)), expected=by_hand)


def main() -> int:
    """Runs them; nothing leaves this machine."""
    cases = Cases()
    with alerts() as noted, bucket():
        scenarios(cases, noted)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
