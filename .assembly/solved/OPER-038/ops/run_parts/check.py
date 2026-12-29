"""Reports about the end of a step, and which steps a source allows.

Moved here from run.py by OPER-021.
Holds, unchanged: authorized, RECEIPTS_REPORTED, _annotate_throttling, _annotate_crash.
"""

from __future__ import annotations

import sys
import traceback
from typing import Any


def authorized(config: dict, source: str) -> list[str]:
    entry = config["platform"] if source == "platform" else config["sources"][source]
    return list(entry.get("activities") or [])


RECEIPTS_REPORTED = 1000  # receipt reads in one activity at or above which the counts are annotated

SPEED_LIMIT = 100  # requests per second a source may ask for at most


def _annotate_throttling(source: str, activity: str) -> None:
    """Storage requests R2 throttled in this activity (#2985): a notice when every one went through
    after waiting, a warning when one was given up. Nothing when no request was throttled. Then the R2 Data
    Catalog requests the activity sent, pyiceberg and DuckDB by kind, also added to the cycle's budget (#3695), and
    the Landing receipts read from R2 and from memory, for an activity that read many (#3133)."""
    r2 = sys.modules.get("ingestion.common.r2")
    report = r2.THROTTLE.report() if r2 else {}
    if report:
        from ingestion.common.report import annotate

        annotate("warning" if report["gave_up"] else "notice", f"{source} {activity} storage throttling", report)
    if r2:  # R2 Data Catalog requests of this activity, pyiceberg and DuckDB (#3133, #3695), added to the budget
        from ingestion.common import catalog_budget

        catalog_budget.annotate_counts(source, activity)
        catalog_budget.finish(source, activity)
    reads = dict(r2.RECEIPT_READS) if r2 else {}
    if sum(reads.values()) >= RECEIPTS_REPORTED:  # Landing receipts read once per process (#3133)
        from ingestion.common.report import annotate

        annotate("notice", f"{source} {activity} receipt reads", reads)


def _annotate_crash(source: str, activity: str, error: BaseException) -> None:
    """Publish an activity crash as an error annotation (#843): job logs are not readable by AI sessions."""
    from ingestion.common.report import annotate

    frames = traceback.extract_tb(error.__traceback__)
    where = [f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno} {f.name}" for f in frames[-3:]]
    detail = error.code if isinstance(error, SystemExit) else str(error)
    annotate(
        "error", f"{source} {activity} crashed", {"error": type(error).__name__, "message": detail, "where": where}
    )


def own_lines(source: str, settings: dict[str, Any]) -> list[str]:
    """The refusals of the lines requests_per_second, own_fetcher and reads_pages in the settings of a source."""
    refusals = []
    if "requests_per_second" in settings:
        speed = settings["requests_per_second"]
        if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not 0 < speed <= SPEED_LIMIT:
            refusals.append(f"{source}: requests_per_second must be a number above 0 and at most {SPEED_LIMIT}")
    if "own_fetcher" in settings:
        reason = settings["own_fetcher"]
        if not isinstance(reason, str) or not reason.strip():
            refusals.append(f"{source}: own_fetcher must be a text: why the source has its own way")
    if "reads_pages" in settings and not isinstance(settings["reads_pages"], bool):
        refusals.append(f"{source}: reads_pages must be true or false")
    return refusals
