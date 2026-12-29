"""Puts a publisher on hold when none of its sources answered for three weeks (FETCH-006).

The hold is the file _control/state/holds/<publisher>.json, and one alert is open for it. The step of the day reads the
runs of the last three weeks and the register; it sends no request.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import json
import os
import re
from typing import Any

from ingestion.common.r2 import s3
from ingestion.common.register import entries
from ops.alerts.cause import raise_alert
from ops.runs.health import read
from ops.runs.record import records

HOLDS = "_control/state/holds"
WEEKS = 3  # weeks without an answer before a publisher is on hold
SPAN = timedelta(days=7)
NO_ANSWER = (
    re.compile(r"^\S+ answered 5\d\d, \d+ tries$"),
    re.compile(r"^\S+ did not answer, \d+ tries$"),
    re.compile(r"^5\d\d Server Error: .* for url: \S+$"),
    re.compile(r"^HTTPS?ConnectionPool\(.*Max retries exceeded with url: \S+"),
)


def main(now: str = "") -> int:
    """Puts each publisher on hold that got no answer for three weeks; always 0."""
    today = date.fromisoformat(now[:10]) if now else datetime.now(UTC).date()
    recent = records(f"{today - SPAN * WEEKS:%Y-%m-%d}")
    health = read()
    for publisher, group in _publishers().items():
        _hold_if_silent(publisher, group, recent, health, today)
    return 0


def _publishers() -> dict[str, list[dict[str, Any]]]:
    """The approved entries of the register, by their publisher."""
    found: dict[str, list[dict[str, Any]]] = {}
    for entry in entries():
        if entry.get("status") == "approved" and entry.get("provider") and entry.get("source_system"):
            found.setdefault(str(entry["provider"]), []).append(entry)
    return found


def _hold_if_silent(
    publisher: str,
    group: list[dict[str, Any]],
    recent: list[dict[str, Any]],
    health: dict[str, Any],
    today: date,
) -> None:
    """Puts the publisher on hold when each of the three weeks had a failed source and no answer from any source."""
    names = [str(entry["source_system"]) for entry in group]
    rows = [row for row in recent if row["source"] in names and row["step"].startswith("landing.")]
    addresses = [_silent_address(rows, today, back) for back in range(WEEKS)]
    if not all(addresses) or _on_hold(publisher):
        return
    hold = {
        "publisher": publisher,
        "state": "on hold",
        "reason": "publisher on hold",
        "since": today.isoformat(),
        "sources": sorted(names),
        "url": addresses[0],
        "tested": "",
        "late_since": _late_since(group, health),
    }
    _write(publisher, hold)
    raise_alert(
        cause=f"hold:{publisher}",
        what=f"{publisher} does not answer",
        since=today.isoformat(),
        affected=f"{len(names)} sources keep their last data",
        to_do=f"the next try is on {today + SPAN:%Y-%m-%d}",
        who="nobody",
        today=today.isoformat(),
    )


def _silent_address(rows: list[dict[str, Any]], today: date, back: int) -> str:
    """The address that got no answer in the week that ends `back` weeks before today; "" when not silent."""
    top = today - SPAN * back
    week = [row for row in rows if top - SPAN < date.fromisoformat(row["start"][:10]) <= top]
    failed = [row for row in week if _unanswered(row)]
    if not failed or len(failed) < len(week):
        return ""
    return _address(str(failed[-1]["reason"]))


def _unanswered(row: dict[str, Any]) -> bool:
    """Whether the run failed for one of the reasons that mean that its source did not answer."""
    reason = str(row.get("reason", ""))
    return row["result"] == "failed" and any(pattern.search(reason) for pattern in NO_ANSWER)


def _address(reason: str) -> str:
    """The address that did not answer, as the reason of the failed run names it."""
    pool = re.search(r"^HTTP(S?)ConnectionPool\(host='([^']+)'.*with url: (\S+)", reason)
    if pool:
        return f"http{pool[1].lower()}://{pool[2]}{pool[3]}"
    found = re.search(r"https?://\S+", reason)
    return found[0] if found else ""


def _late_since(group: list[dict[str, Any]], health: dict[str, Any]) -> dict[str, str]:
    """For each source the day its data got late: the day of its newest good data plus its longest silence."""
    newest: dict[str, str] = {}
    for item in health.get("sources", []):
        if item.get("last_good"):
            newest[item["source"]] = max(newest.get(item["source"], ""), item["last_good"][:10])
    late: dict[str, str] = {}
    for entry in group:
        name = str(entry["source_system"])
        silence = entry.get("longest_silence_days")
        if name in newest and isinstance(silence, int) and silence >= 1:
            late[name] = f"{date.fromisoformat(newest[name]) + timedelta(days=silence)}"
    return late


def _key(publisher: str) -> str:
    """The file of the hold of the publisher, for example _control/state/holds/example-office.json."""
    slug = re.sub(r"[^a-z0-9]", "-", publisher.lower())
    return f"{HOLDS}/{slug}.json"


def _on_hold(publisher: str) -> bool:
    """Whether the hold file of the publisher is there already."""
    key = _key(publisher)
    listed = s3().list_objects_v2(Bucket=_bucket(), Prefix=key)
    return any(item["Key"] == key for item in listed.get("Contents", []))


def _write(publisher: str, hold: dict[str, Any]) -> None:
    """Keeps the hold of the publisher in the lakehouse bucket."""
    body = json.dumps(hold, separators=(",", ":")).encode("utf-8")
    s3().put_object(Bucket=_bucket(), Key=_key(publisher), Body=body, ContentType="application/json")


def _bucket() -> str:
    """The name of the lakehouse bucket."""
    return os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]
