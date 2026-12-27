"""The state of every source and step in _control/health.json and last runs in _control/runs.json."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
from typing import Any

import botocore.exceptions
import requests

from ingestion.common.r2 import s3

try:
    import ops.runs.record as record
except ModuleNotFoundError:
    record = None  # type: ignore


FILE = "_control/health.json"
STATES = "_control/state/"
RUNS = "_control/runs.json"


def read() -> dict[str, Any]:
    """The kept file; empty when there is none."""
    bucket = os.environ.get("STORAGE_LAKEHOUSE_BUCKET_NAME", "bucket")
    try:
        client = s3()
        res = client.get_object(Bucket=bucket, Key=FILE)
        body = res["Body"].read()
        if isinstance(body, bytes):
            body = body.decode("utf-8")
        if isinstance(body, str):
            data = json.loads(body)
            if isinstance(data, dict):
                return data
    except (botocore.exceptions.ClientError, OSError, ValueError, json.JSONDecodeError):
        pass
    path = Path(FILE)
    try:
        if path.exists():
            content = path.read_text(encoding="utf-8")
            if isinstance(content, str):
                data = json.loads(content)
                if isinstance(data, dict):
                    return data
    except (OSError, ValueError, json.JSONDecodeError, TypeError):
        pass
    return {}


def write_file(path_str: str, data: dict[str, Any]) -> None:
    """Write JSON data to storage and local path."""
    body = json.dumps(data, separators=(",", ":")).encode("utf-8")
    bucket = os.environ.get("STORAGE_LAKEHOUSE_BUCKET_NAME", "bucket")
    try:
        client = s3()
        client.put_object(Bucket=bucket, Key=path_str, Body=body)
    except (botocore.exceptions.ClientError, OSError, ValueError):
        pass
    try:
        Path(path_str).parent.mkdir(parents=True, exist_ok=True)
        Path(path_str).write_bytes(body)
    except (OSError, ValueError):
        pass


def by_person(run: str) -> bool:
    """Did a person stop this run? GitHub is asked for cancellation annotations."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    token = os.environ.get("GITHUB_TOKEN")
    if not repo or not token or not run.isdigit():
        return False
    try:
        res = requests.get(
            f"https://api.github.com/repos/{repo}/actions/runs/{run}/attempts/1/jobs",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            timeout=10,
        )
        if res.status_code == 200:
            for job in res.json().get("jobs", []):
                if _check_job_annotation(repo, token, job):
                    return True
    except (requests.RequestException, ValueError, KeyError):
        pass
    return False


def _check_job_annotation(repo: str, token: str, job: dict[str, Any]) -> bool:
    """Check if a job was cancelled by a person."""
    job_id = job.get("id")
    if not job_id:
        return False
    ann_res = requests.get(
        f"https://api.github.com/repos/{repo}/actions/runs/jobs/{job_id}/annotations",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        timeout=10,
    )
    if ann_res.status_code == 200:
        for ann in ann_res.json():
            if "canceled by @" in str(ann.get("message", "")):
                return True
    return False


def _parse_dt(t: str) -> datetime | None:
    """Parse timestamp string to timezone-aware UTC datetime."""
    if not isinstance(t, str) or not t:
        return None
    try:
        dt = datetime.fromisoformat(t.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt
    except (ValueError, TypeError):
        return None


def _format_time(t: str) -> str:
    """Format timestamp to minutes YYYY-MM-DDTHH:MMZ."""
    dt = _parse_dt(t)
    if dt is not None:
        return dt.strftime("%Y-%m-%dT%H:%MZ")
    return t[:16] + "Z" if isinstance(t, str) and len(t) >= 16 else (t or "")


def _collect_kept_runs(
    before: dict[str, Any] | None, cutoff: datetime
) -> tuple[list[dict[str, Any]], set[tuple[str, str]]]:
    """Collect kept runs from before dictionary."""
    out_runs: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    if not isinstance(before, dict):
        return out_runs, seen
    for item in before.get("runs", []):
        if not isinstance(item, dict):
            continue
        dt = _parse_dt(str(item.get("start", "")))
        if dt is not None and dt < cutoff:
            continue
        key = (str(item.get("source", "")), str(item.get("run", "")))
        seen.add(key)
        out_runs.append(item)
    return out_runs, seen


def _collect_missed_runs(
    missed: list[dict[str, str]] | None,
    seen: set[tuple[str, str]],
    out_runs: list[dict[str, Any]],
) -> None:
    """Add missed runs to out_runs if not seen."""
    if not isinstance(missed, list):
        return
    for m in missed:
        if not isinstance(m, dict):
            continue
        src = str(m.get("source", ""))
        at = str(m.get("at", ""))
        key = (src, "")
        if key not in seen:
            seen.add(key)
            formatted_at = _format_time(at)
            out_runs.append(
                {
                    "run": "",
                    "source": src,
                    "start": formatted_at,
                    "end": formatted_at,
                    "result": "not started",
                    "reason": "",
                }
            )


def _group_records_by_source_run(
    records: list[dict[str, Any]], cutoff: datetime
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Group records by (source, run)."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in records:
        if not isinstance(r, dict):
            continue
        dt = _parse_dt(str(r.get("start", "")))
        if dt is not None and dt < cutoff:
            continue
        grouped.setdefault((str(r.get("source", "")), str(r.get("run", ""))), []).append(r)
    return grouped


def _build_run_item(src: str, rn: str, recs: list[dict[str, Any]]) -> dict[str, Any]:
    """Build run summary item."""
    starts = [_format_time(str(r.get("start", ""))) for r in recs if r.get("start")]
    ends = [_format_time(str(r.get("end", ""))) for r in recs if r.get("end")]
    res = "good"
    reason = ""
    for r in recs:
        st = str(r.get("result", "good"))
        if st != "good":
            res = "failed"
            reason = str(r.get("reason", ""))
            break
    return {
        "run": rn,
        "source": src,
        "start": min(starts) if starts else "",
        "end": max(ends) if ends else "",
        "result": res,
        "reason": reason,
    }


def runs(
    records: list[dict[str, Any]],
    now: str,
    before: dict[str, Any] | None = None,
    missed: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """{"made": now, "runs": [...]}, the newest first, one entry per run and source of the last 84 days."""
    now_dt = _parse_dt(now) or datetime.now(UTC)
    cutoff = now_dt - timedelta(days=84)
    out_runs, seen = _collect_kept_runs(before, cutoff)
    _collect_missed_runs(missed, seen, out_runs)
    for (src, rn), recs in _group_records_by_source_run(records, cutoff).items():
        if (src, rn) in seen:
            continue
        out_runs.append(_build_run_item(src, rn, recs))
    out_runs.sort(key=lambda x: str(x.get("start", "")), reverse=True)
    return {"made": now, "runs": out_runs}


def _parse_hold_file(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse a state hold file."""
    states: list[dict[str, Any]] = []
    if not isinstance(data, dict):
        return states
    sources = data.get("sources", [])
    if isinstance(sources, list):
        for s in sources:
            if isinstance(s, str):
                states.append({"source": s, "state": "on hold", "reason": "publisher on hold"})
    return states


def _parse_general_state_dict(data: dict[str, Any], path_name: str) -> list[dict[str, Any]]:
    """Parse a general state dictionary file."""
    states: list[dict[str, Any]] = []
    if not isinstance(data, dict):
        return states
    if "reason" in data:
        states.append(
            {
                "source": str(data.get("source", "platform")),
                "state": str(data.get("state", "late")),
                "reason": str(data.get("reason", "")),
                "table": str(data.get("table", path_name)),
            }
        )
    else:
        for k, v in data.items():
            if isinstance(v, dict) and "reason" in v:
                states.append(
                    {
                        "source": str(v.get("source", "platform")),
                        "state": str(v.get("state", "late")),
                        "reason": str(v.get("reason", "")),
                        "table": str(v.get("table", k)),
                    }
                )
    return states


def _load_state_file(p: Path) -> list[dict[str, Any]]:
    """Load and parse a single state JSON file."""
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        posix = p.as_posix()
        if "/holds/" in posix:
            return _parse_hold_file(data)
        return _parse_general_state_dict(data, p.stem)
    except (OSError, ValueError, json.JSONDecodeError):
        return []


def read_states() -> list[dict[str, Any]]:
    """Read all state files below STATES folder."""
    states: list[dict[str, Any]] = []
    base = Path(STATES)
    try:
        if base.exists():
            for p in base.rglob("*.json"):
                states.extend(_load_state_file(p))
    except (OSError, ValueError):
        pass
    return states


def _group_records_by_source(records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group records by source."""
    by_source: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        if isinstance(r, dict):
            by_source.setdefault(str(r.get("source", "")), []).append(r)
    return by_source


def _collect_all_sources(
    by_source: dict[str, list[dict[str, Any]]],
    before: dict[str, Any] | None,
    states: list[dict[str, Any]],
) -> set[str]:
    """Collect all source names."""
    all_sources = set(by_source.keys())
    if isinstance(before, dict):
        for item in before.get("sources", []):
            if isinstance(item, dict) and (src := str(item.get("source", ""))):
                all_sources.add(src)
    for st in states:
        if isinstance(st, dict) and (src := str(st.get("source", "platform"))):
            all_sources.add(src)
    return all_sources


def _analyze_source_recs(src_recs: list[dict[str, Any]], before_item: dict[str, Any] | None) -> dict[str, Any]:
    """Analyze records for a single source, incorporating before state."""
    sorted_recs = sorted(src_recs, key=lambda x: str(x.get("end", "")), reverse=True)
    good_times: list[str] = []
    last_good = str(before_item.get("last_good", "")) if before_item else ""
    last_failed = str(before_item.get("last_failed", "")) if before_item else ""
    reason = str(before_item.get("reason", "")) if before_item else ""
    run_num = sorted_recs[0].get("run", "") if sorted_recs else (str(before_item.get("run", "")) if before_item else "")
    has_failed = False

    for r in sorted_recs:
        res = str(r.get("result", "good"))
        end_t = _format_time(str(r.get("end", "")))
        rn = str(r.get("run", ""))
        if res == "good":
            good_times.append(end_t)
            last_good = max(last_good, end_t)
        else:
            has_failed = True
            last_failed = max(last_failed, end_t)
            reason = str(r.get("reason", ""))
            if not run_num:
                run_num = rn

    first_good = min(good_times) if good_times else ""
    state = "good"
    since = first_good or last_good

    if src_recs:
        if (has_failed and not last_good) or (has_failed and last_failed >= last_good):
            state = "failed"
            since = last_failed
    elif before_item and before_item.get("state") in ("good", "failed"):
        state = str(before_item.get("state", "good"))
        since = str(before_item.get("since", "")) or since

    return {
        "state": state,
        "since": since,
        "last_good": last_good,
        "last_failed": last_failed,
        "reason": reason,
        "run": run_num,
        "has_failed": has_failed,
    }


def _apply_states_to_info(info: dict[str, Any], src: str, states: list[dict[str, Any]], now: str) -> dict[str, Any]:
    """Apply external states to source info."""
    priority = {"ended": 6, "on hold": 5, "waiting": 4, "failed": 3, "late": 2, "quiet": 1, "good": 0}
    current_prio = priority.get(info["state"], 0)

    for st in states:
        if str(st.get("source", "platform")) == src:
            st_state = str(st.get("state", "late"))
            st_prio = priority.get(st_state, 0)
            if st_prio >= current_prio:
                info["state"] = st_state
                info["reason"] = str(st.get("reason", ""))
                info["since"] = now
                current_prio = st_prio
    return info


def _apply_before_to_info(info: dict[str, Any], before_item: dict[str, Any] | None) -> dict[str, Any]:
    """Apply kept before data to source info."""
    if not before_item:
        return info
    if before_item.get("state") == info["state"]:
        info["since"] = str(before_item.get("since", "")) or info["since"]
    if not info["next_run"]:
        info["next_run"] = str(before_item.get("next_run", ""))
    return info


def _find_before_item(src: str, before: dict[str, Any] | None, step: str = "") -> dict[str, Any] | None:
    """Find source or step item in before dict."""
    if not isinstance(before, dict):
        return None
    for item in before.get("sources", []):
        if isinstance(item, dict) and item.get("source") == src and item.get("step") == step:
            return item
    return None


def _build_step_entries(src: str, src_recs: list[dict[str, Any]], now: str) -> list[dict[str, Any]]:
    """Build step-level entries for a source."""
    step_entries: list[dict[str, Any]] = []
    steps_seen = {str(r.get("step", "")) for r in src_recs if r.get("step")}
    for stp in sorted(steps_seen):
        step_recs = [r for r in src_recs if str(r.get("step", "")) == stp]
        s_good = ""
        s_fail = ""
        s_state = "good"
        s_reason = ""
        s_run = ""
        newest_end = ""
        for r in step_recs:
            res = str(r.get("result", "good"))
            end_t = _format_time(str(r.get("end", "")))
            rn = str(r.get("run", ""))
            if end_t >= newest_end:
                newest_end = end_t
                s_run = rn
            if res == "good":
                s_good = max(s_good, end_t)
            else:
                s_state = "failed"
                s_fail = max(s_fail, end_t)
                s_reason = str(r.get("reason", ""))
        step_entries.append(
            {
                "source": src,
                "step": stp,
                "state": s_state,
                "since": s_fail or s_good or now,
                "last_good": s_good,
                "last_failed": s_fail,
                "next_run": "",
                "reason": s_reason,
                "run": s_run,
            }
        )
    return step_entries


def health(
    records: list[dict[str, Any]],
    states: list[dict[str, Any]],
    now: str,
    before: dict[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """{"made": now, "newest_record": time, "sources": [...]}, state of every source and step."""
    newest_record = max(
        (_format_time(str(r.get("end", ""))) for r in records if isinstance(r, dict) and r.get("end")), default=""
    )
    if not newest_record and isinstance(before, dict):
        newest_record = str(before.get("newest_record", ""))
    by_source = _group_records_by_source(records)
    all_sources = _collect_all_sources(by_source, before, states)
    next_runs = kwargs.get("next_runs") or {}

    sources_out: list[dict[str, Any]] = []
    for src in sorted(all_sources):
        src_recs = by_source.get(src, [])
        b_item = _find_before_item(src, before, "")
        info = _analyze_source_recs(src_recs, b_item)
        info = _apply_states_to_info(info, src, states, now)
        info["next_run"] = next_runs.get(src, "") or (str(b_item.get("next_run", "")) if b_item else "")
        info = _apply_before_to_info(info, b_item)

        if not info["since"]:
            info["since"] = info["last_good"] or now

        sources_out.append(
            {
                "source": src,
                "step": "",
                "state": info["state"],
                "since": info["since"],
                "last_good": info["last_good"],
                "last_failed": info["last_failed"],
                "next_run": info["next_run"],
                "reason": info["reason"],
                "run": info["run"],
            }
        )
        sources_out.extend(_build_step_entries(src, src_recs, now))

    return {"made": now, "newest_record": newest_record, "sources": sources_out}


def main(now: str = "") -> int:
    """Makes and keeps the health.json and runs.json files."""
    now = now or datetime.now(UTC).isoformat(timespec="minutes") + "Z"
    kept = read()
    newest = str(kept.get("newest_record", ""))
    since_date = "2000-01-01"
    if newest:
        dt = _parse_dt(newest)
        if dt is not None:
            since_date = (dt.date() - timedelta(days=1)).isoformat()
    try:
        recs = record.records(since_date) if record is not None else []
        st = read_states()
        h_data = health(recs, st, now, before=kept)
        r_data = runs(recs, now, before=kept)
        write_file(FILE, h_data)
        write_file(RUNS, r_data)
    except (OSError, ValueError, TypeError) as fault:
        print(f"[warning] records unreadable: {type(fault).__name__}: {fault}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
