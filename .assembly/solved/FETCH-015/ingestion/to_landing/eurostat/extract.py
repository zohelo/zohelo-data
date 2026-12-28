"""Eurostat bulk data distributions into private R2 Landing, exact bytes only.

Pipeline activities eurostat landing.inspect / landing.extract / landing.verify
(see __init__.py). Owner-authorized 11 Oct 2026. It never parses observations and
never touches Bronze. Layout (docs/landing.md):
01_landing/eurostat/snapshot/data/<CODE>/<source_version>__<ingested_at>.tsv.gz + .receipt.json

inspect   Download the official data inventory and classify every non-Comext dataset
          (current / stale / missing against Landing receipts). No downloads.
verify    inspect plus Landing integrity: every receipt has its data object with the
          receipted size; data objects without a receipt are listed. Gaps warn,
          integrity problems fail.
load      Download missing datasets first, then stale ones, and write the receipt
          after the data object. The receipt marks completion; R2 is the only state,
          so a rerun resumes. Nothing is ever overwritten or deleted.

--max-datasets applies per parallel job. Each job takes a fixed slice of datasets
by a hash of the dataset code (--job-index i of --parallel-jobs n).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import sys
import tempfile
import time

from ingestion.common.report import annotate, step_summary
from ingestion.to_landing.eurostat.inventory import (
    EUROSTAT_INVENTORY_URL,
    distributions_from_inventory,
)
from ingestion.to_landing.eurostat.plan import Context, attempt, job_slot, land, plan_items, request_url, version_token
from ingestion.to_landing.eurostat.read import Download, log, utc_now
from ingestion.to_landing.eurostat.store import R2, load_landing_state, verify_landing

MAX_INVENTORY_BYTES = 128 * 1024 * 1024

STATUSES = ("current", "stale", "missing")


def run_workers(ctx: Context, items: list[dict], workers: int) -> None:
    import requests

    work: queue.Queue = queue.Queue()
    for item in items:
        work.put(item)

    def worker() -> None:
        session = requests.Session()
        try:
            while True:
                if time.monotonic() >= ctx.deadline:
                    return
                try:
                    item = work.get_nowait()
                except queue.Empty:
                    return
                result = land(ctx, session, item)
                ctx.record(result)
                if result.get("reason") == "runner_disk_low":
                    return
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker) for _ in range(workers)]
        for future in futures:
            future.result()
    ctx.count("not_started_time_budget", work.qsize())


# --------------------------------------------------------------------------- planning


def fetch_inventory(ctx: Context) -> tuple[bytes, Download]:
    import requests

    url = request_url(EUROSTAT_INVENTORY_URL, {"type": "data", "lang": "en"})
    dest = ctx.workdir / "inventory.download"
    with requests.Session() as session:
        result = attempt(ctx, session, url, dest, max_bytes=MAX_INVENTORY_BYTES, allow_plain=True)
    if result.status != 200:
        raise SystemExit(f"Eurostat inventory returned HTTP {result.status}")
    body = dest.read_bytes()
    dest.unlink(missing_ok=True)
    if body[:2] == b"\x1f\x8b":
        import gzip as _gzip

        body = _gzip.decompress(body)
    return body, result


CATALOGUE_KEY = "_control/eurostat/catalogue.json"  # lakehouse bucket: read by gold.coverage


def write_catalogue(inventory_body: bytes) -> int:
    """Every dataset of the inventory with its version and, when outside the scope, why
    (Comext): the published side of gold.coverage. Best effort: a failure is
    a warning, the extract goes on."""
    from ingestion.common.r2 import req, s3

    catalogue: dict[str, dict[str, str | None]] = {}
    for spec in distributions_from_inventory("data", inventory_body):
        if spec["kind"] != "eurostat_tsv_gzip":
            continue  # a dataset's structure file (CODE::__structure__), not a block of its own
        code = spec["dataset_id"]
        excluded = "Comext (DS-*): outside the scope" if code.upper().startswith("DS-") else None
        catalogue[code] = {
            "title": (spec.get("catalogue_metadata") or {}).get("title") or "",
            "token": version_token(spec.get("version") or ""),
            "excluded": excluded,
        }
    body = json.dumps({"written_at": utc_now(), "datasets": catalogue}, ensure_ascii=False).encode()
    s3().put_object(
        Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Key=CATALOGUE_KEY, Body=body, ContentType="application/json"
    )
    return len(catalogue)


def counts(items: list[dict]) -> dict[str, int]:
    result = {status: 0 for status in STATUSES}
    for row in items:
        result[row["status"]] += 1
    return result


def verify_verdict(summary: dict) -> int:
    """Landing verify: integrity problems fail; provider gaps are reported as warnings.

    Missing or stale datasets after an extract are expected in small numbers
    (provider NOT_AVAILABLE, versions published since the extract), so they warn.
    A receipt whose data object is missing or has another size fails the activity.
    """
    gaps = {s: summary["classification"].get(s, 0) for s in ("missing", "stale")}
    integrity = summary["landing_integrity"]
    broken = {k: v for k, v in integrity["result"].items() if k not in ("ok", "archived")}
    annotate("notice", "eurostat landing verify result", {"gaps": gaps, **integrity})
    if any(gaps.values()):
        annotate("warning", "eurostat landing gaps", gaps)
    if broken:
        annotate("error", "eurostat landing integrity", broken)
        return 1
    return 0


# --------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=("inspect", "verify", "load"), required=True)
    parser.add_argument(
        "--allow-production-write", action="store_true", help="required for load (writes raw bytes to R2 Landing)"
    )
    parser.add_argument(
        "--dataset-filter", default="", help="comma/space separated dataset codes or glob patterns (case-insensitive)"
    )
    parser.add_argument("--max-datasets", type=int, default=0, help="max datasets per parallel job (0 = all)")
    parser.add_argument("--parallel-downloads", type=int, default=4)
    parser.add_argument("--job-index", type=int, default=0)
    parser.add_argument("--parallel-jobs", type=int, default=1)
    parser.add_argument(
        "--budget-minutes", type=float, default=330.0, help="stop starting new downloads after this many minutes"
    )
    parser.add_argument(
        "--grace-minutes", type=float, default=20.0, help="abort in-flight transfers this long after the budget"
    )
    args = parser.parse_args(argv)
    if not 1 <= args.parallel_jobs <= 16 or not 0 <= args.job_index < args.parallel_jobs:
        parser.error("use 1-16 parallel jobs and 0 <= job index < parallel jobs")
    if not 1 <= args.parallel_downloads <= 8:
        parser.error("parallel downloads must be 1-8")
    if args.max_datasets < 0:
        parser.error("max datasets must be >= 0")
    if args.mode == "load" and not args.allow_production_write:
        parser.error("load writes to R2 Landing and requires --allow-production-write")
    patterns = [p.lower() for p in re.split(r"[\s,]+", args.dataset_filter.strip()) if p]

    started = time.monotonic()
    deadline = started + args.budget_minutes * 60
    hard_deadline = deadline + args.grace_minutes * 60
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{stamp}-{os.urandom(3).hex()}"
    if os.environ.get("GITHUB_RUN_ID"):
        run_id += f"-run{os.environ['GITHUB_RUN_ID']}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
    code_sha = os.environ.get("GITHUB_SHA", "unknown")
    r2 = R2()

    with tempfile.TemporaryDirectory(prefix="eurostat-landing-") as tmp:
        ctx = Context(r2, Path(tmp), deadline, hard_deadline, run_id, code_sha, {})
        inventory_body, inventory_dl = fetch_inventory(ctx)
        inventory_sha = hashlib.sha256(inventory_body).hexdigest()
        ctx.inventory_ref = {
            "sha256": inventory_sha,
            "bytes": len(inventory_body),
            "retrieved_at": utc_now(),
            "source_url": inventory_dl.final_url,
        }

        landing = load_landing_state(r2)
        items, stats = plan_items(inventory_body, landing, args.parallel_jobs, patterns)
        # the whole inventory, whatever the filter: the catalogue is never older than what lands
        # (one writer per run: inspect, or job 0 of the extract)
        if args.mode == "inspect" or (args.mode == "load" and args.job_index == 0):
            try:
                stats["catalogue_written"] = write_catalogue(inventory_body)
            except Exception as exc:  # coverage input only: never fails the inspect or the extract
                annotate("warning", "eurostat catalogue not written", {"error": f"{type(exc).__name__}: {exc}"[:300]})
        total = counts(items)
        summary = {
            "mode": args.mode,
            "run_id": run_id,
            "code_sha": code_sha,
            "inventory": ctx.inventory_ref,
            "dataset_filter": patterns,
            "datasets_considered": len(items),
            "classification": total,
            **stats,
            "scope": "eurostat_tsv_gzip data distributions, Comext (DS-*) excluded",
        }

        if args.mode in ("inspect", "verify"):
            if args.mode == "verify":
                summary["landing_integrity"] = verify_landing(r2, patterns)
            summary["per_parallel_job"] = {}
            for jobs in (1, 2, 4, 8):
                summary["per_parallel_job"][str(jobs)] = [
                    counts([i for i in items if job_slot(i["code"], jobs) == j]) for j in range(jobs)
                ]
            summary["elapsed_seconds"] = round(time.monotonic() - started, 1)
            print(json.dumps(summary, indent=2, sort_keys=True), flush=True)
            table = "\n".join(f"| {s} | {total[s]:,} |" for s in STATUSES)
            step_summary(
                f"## eurostat · landing {args.mode}\n\n"
                f"Inventory `{inventory_sha[:12]}` · {len(items):,} datasets "
                f"(Comext excluded: {stats['excluded_comext']:,})\n\n"
                f"| status | datasets |\n|---|---:|\n{table}\n"
            )
            annotate(
                "notice",
                f"eurostat landing {args.mode}",
                {
                    k: summary[k]
                    for k in (
                        "classification",
                        "datasets_considered",
                        "excluded_comext",
                        "excluded_other_kinds",
                        "excluded_by_filter",
                        "inventory_distributions",
                        "elapsed_seconds",
                    )
                    if k in summary
                }
                | {"inventory_sha256": inventory_sha, "parallel_jobs_4": summary["per_parallel_job"]["4"]},
            )
            if args.mode == "inspect":
                return 0
            return verify_verdict(summary)

        selected = [i for i in items if i["job"] == args.job_index]
        queue_items = [i for i in selected if i["status"] == "missing"] + [
            i for i in selected if i["status"] == "stale"
        ]
        if args.max_datasets:
            queue_items = queue_items[: args.max_datasets]
        log(
            {
                "event": "load_start",
                "job_index": args.job_index,
                "parallel_jobs": args.parallel_jobs,
                "queued": len(queue_items),
                "job_classification": counts(selected),
            }
        )
        run_workers(ctx, queue_items, args.parallel_downloads)

        landed = [r for r in ctx.results if r["outcome"] == "landed"]
        failed = [r for r in ctx.results if r["outcome"] == "failed"]
        by_reason: dict[str, int] = defaultdict(int)
        for row in failed:
            by_reason[row["reason"]] += 1
        summary.update(
            {
                "job_index": args.job_index,
                "parallel_jobs": args.parallel_jobs,
                "parallel_downloads": args.parallel_downloads,
                "max_datasets_per_job": args.max_datasets,
                "job_classification_at_start": counts(selected),
                "queued": len(queue_items),
                "landed": len(landed),
                "landed_bytes": sum(r["size_bytes"] for r in landed),
                "already_current": sum(r["outcome"] == "already_current" for r in ctx.results),
                "failed": len(failed),
                "failed_by_reason": dict(by_reason),
                "not_started_time_budget": ctx.counters.get("not_started_time_budget", 0),
                "counters": dict(ctx.counters),
                "provider_pauses": ctx.pacer.events,
                "results": ctx.results,
                "elapsed_seconds": round(time.monotonic() - started, 1),
            }
        )
        brief = {k: v for k, v in summary.items() if k != "results"}
        print(json.dumps(brief, indent=2, sort_keys=True, default=str), flush=True)
        reasons = "\n".join(f"| {k} | {v} |" for k, v in sorted(by_reason.items())) or "| – | 0 |"
        step_summary(
            f"## eurostat · landing extract · job {args.job_index + 1}/{args.parallel_jobs}\n\n"
            f"Queued {len(queue_items):,} · landed **{len(landed):,}** "
            f"({summary['landed_bytes'] / 1e9:.2f} GB) · failed {len(failed):,} · "
            f"not started (time budget) {summary['not_started_time_budget']:,} · "
            f"provider pauses {len(ctx.pacer.events)}\n\n"
            f"| failure reason | datasets |\n|---|---:|\n{reasons}\n"
        )
        annotate(
            "notice",
            f"eurostat landing extract job {args.job_index + 1} of {args.parallel_jobs}",
            {k: v for k, v in brief.items() if k != "provider_pauses"}
            | {"provider_pause_count": len(ctx.pacer.events)},
        )
        if failed:
            annotate(
                "warning",
                "eurostat landing extract failures",
                {
                    "failed": len(failed),
                    "first_failures": [
                        {"dataset": r["dataset_code"], "reason": r["reason"], "detail": r.get("detail", "")[:160]}
                        for r in failed[:25]
                    ],
                },
            )
        hard = [r for r in failed if r["reason"] not in {"needs_partition", "no_results", "not_found", "not_available"}]
        return 1 if hard else 0


if __name__ == "__main__":
    sys.exit(main())
