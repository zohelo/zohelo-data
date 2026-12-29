"""The stage of every register entry, worked out from what exists (#3709).

Only the owner's decisions are typed in ``ingestion/register/<id lower>.yaml``: ``registered``, ``reviewing``,
``approved``, ``parked``. For an approved entry the stage follows from the repository and the scheduled runs:

- ``waiting``    the entry types ``waits_for`` and ``since``: it waits for something other than our work
- ``approved``   no declaration yet
- ``built``      ``ingestion/sources/<source_system>.yaml`` declares Bronze tables
- ``silver``     it declares Silver tables and the newest scheduled full dataflow succeeded
- ``gold``       it also declares Gold tables
- ``published``  it is also licensed for publication (``source.csv`` licence_key is not ``unresolved``)

Runs are read only with ``--runs`` (GITHUB_TOKEN or GH_TOKEN); without it no entry goes past ``built``.
The waiting entries are kept in ``_control/state/waiting.json`` of the lakehouse bucket.

    python -m ops.source_status [--runs] [--days 70]
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path

import requests
import yaml

from ingestion.common import r2, register, share_in_gold
from warehouse import seed_rows

ROOT = Path(__file__).resolve().parents[1]
RUNS = "https://api.github.com/repos/{repo}/actions/workflows/pipeline.yml/runs"
WAITING = "_control/state/waiting.json"


def last_runs(days: int) -> dict[str, dict]:
    """source → the newest finished scheduled full dataflow (the scheduler dispatches with the workflow token, D18)."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ["GH_TOKEN"]
    url = RUNS.format(repo=os.environ.get("GITHUB_REPOSITORY", "zohelo/zohelo-data"))
    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    found: dict[str, dict] = {}
    today = datetime.now(UTC).date()
    for back in range(days):  # a day at a time, newest first: one query returns at most 1,000 runs
        for page in range(1, 11):
            params = {
                "created": str(today - timedelta(days=back)),
                "actor": "github-actions[bot]",
                "per_page": 100,
                "page": page,
            }
            response = session.get(url, params=params, timeout=60)
            response.raise_for_status()
            runs = response.json()["workflow_runs"]
            for run in runs:
                parts = run["display_title"].split(" · ")
                full = len(parts) > 2 and parts[2].startswith("full dataflow")
                if full and run["conclusion"] in ("success", "failure"):
                    found.setdefault(parts[1], run)
            if len(runs) < 100:
                break
    return found


def in_gold_texts() -> dict[str, str]:
    """source → its share text in Gold, from the list of share_in_gold; {} while there is no list."""
    client = r2.s3()
    try:
        body = client.get_object(Bucket=os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"], Key=share_in_gold.FILE)["Body"]
    except client.exceptions.NoSuchKey:
        return {}
    return {row["source"]: row["text"] for row in json.loads(body.read())}


def stage(entry: dict, declaration: dict | None, licence: str, run: dict | None) -> tuple[str, str]:
    """(stage, the evidence for it) of one register entry."""
    decision = str(entry.get("status"))
    if decision != "approved":
        return decision, "typed decision"
    name = entry.get("source_system")
    if not declaration or not declaration.get("bronze"):
        return "approved", "no declaration with Bronze tables"
    built = f"ingestion/sources/{name}.yaml"
    if not declaration.get("silver"):
        return "built", f"{built}, no Silver tables declared"
    if run is None:
        return "built", f"{built}, no scheduled full dataflow seen"
    if run["conclusion"] != "success":
        return "built", f"{built}, newest scheduled run failed: {run['html_url']}"
    proof = run["html_url"]
    if not declaration.get("gold"):
        return "silver", proof
    if licence in ("", "unresolved"):
        return "gold", f"{proof}, licence unresolved"
    return "published", f"{proof}, licence {licence}"


def keep_waiting(waits: list[dict[str, str]]) -> None:
    """Writes the sources that wait for something else to the state file of the lakehouse bucket."""
    body = json.dumps({"sources": waits}, separators=(",", ":"))
    r2.s3().put_object(Bucket=os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"], Key=WAITING, Body=body.encode("utf-8"))


def report(
    runs: dict[str, dict], waits: list[dict[str, str]], texts: dict[str, str]
) -> list[tuple[str, str, str, str, str]]:
    licences = {row["source_key"]: row["licence_key"] for row in seed_rows.rows("source")}
    waiting = {line["source"]: line["reason"] for line in waits}
    out = []
    for entry in register.entries(ROOT):
        name = str(entry.get("source_system") or "")
        if name in waiting:
            out.append((str(entry["id"]), name, "waiting", texts.get(name, ""), waiting[name]))
            continue
        path = ROOT / "ingestion/sources" / f"{name}.yaml"
        declaration = yaml.safe_load(path.read_text(encoding="utf-8")) if name and path.exists() else None
        found, evidence = stage(entry, declaration, licences.get(name, ""), runs.get(name))
        out.append((str(entry["id"]), name, found, texts.get(name, ""), evidence))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", action="store_true", help="read the scheduled runs from GitHub")
    parser.add_argument("--days", type=int, default=70, help="how far back to look (monthly sources need 62)")
    args = parser.parse_args(argv)
    waits = register.states(register.entries(ROOT))
    keep_waiting(waits)
    rows = report(
        last_runs(args.days) if args.runs else {},
        waits,
        in_gold_texts() if args.runs else {},
    )
    counts = Counter(found for _, _, found, _, _ in rows)
    lines = ["| id | source | stage | in Gold | evidence |", "|---|---|---|---|---|"]
    lines += [f"| {' | '.join(row)} |" for row in rows]
    lines.append("")
    lines.append(", ".join(f"{name} {count}" for name, count in sorted(counts.items())))
    print("\n".join(lines))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
