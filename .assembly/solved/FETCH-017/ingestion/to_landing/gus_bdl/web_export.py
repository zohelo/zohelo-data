"""landing.extract (website channel) for GUS BDL: subgroups missing from Landing.

BDL has no bulk download; the website's subgroup export ("CSV – tablica relacyjna" ZIP)
is the agreed workaround (owner decision 13 Oct 2026). One browser, one route, one
subgroup at a time with a pause, no IP rotation; login with SOURCE_GUS_BDL_WEB_LOGIN /
SOURCE_GUS_BDL_WEB_PASSWORD. Routes per subgroup (export() has the rule): the website's background
package of the whole subgroup above MAX_INFORMATION values; otherwise the result table of
all territories; when the site cannot build it, territory parts per layout (part i of n in
the receipt, landed as they download, so a run resumes). Above MAX_INFORMATION without the
package control the subgroup is reported as too large (a dimension split is not built).

Landing layout and receipt match the existing web exports:
  01_landing/gus_bdl/snapshot/data/<P####>/<version_token>__<ingested>[__part-NNN].zip (+ .receipt.json)
The version token is the subgroup's lastUpdate from the BDL API.
"""

from __future__ import annotations

import contextlib
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from typing import Any

from ingestion.to_landing.gus_bdl.export_plan import TREE_KEY as TREE_KEY
from ingestion.to_landing.gus_bdl.export_plan import (
    WEB,
    land,
    landed_parts,
    missing_subgroups,
    plan_parts,
    set_layout,
    settle,
)
from ingestion.to_landing.gus_bdl.export_plan import entry as entry
from ingestion.to_landing.gus_bdl.export_plan import subject_tree as subject_tree
from ingestion.to_landing.gus_bdl.export_read import (
    back_to_territories,
    download_button,
    enabled_next,
    fingerprint,
    information_count,
    login,
    look,
    note,
    save_download,
    select_all_units,
    select_units,
    to_territories,
)

from ingestion.common.r2 import req, s3
from ingestion.common.report import annotate, step_summary
from ingestion.to_landing.gus_bdl.api import Bdl, token
from ingestion.to_landing.gus_bdl.inspect import landing_versions

MAX_INFORMATION = 3500  # the website refuses larger selections in one export

PAUSE_SECONDS = 20  # between subgroups


PLAYWRIGHT = "playwright==1.56.0"  # installed by this activity only (no other job needs it)


def ensure_browser() -> None:
    """Install Playwright and Chromium on a fresh runner (no-op when present)."""
    try:
        import playwright  # noqa: F401
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", PLAYWRIGHT], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)


class OutOfTime(RuntimeError):
    """The run's hard time limit passed inside a subgroup: stop, the next run resumes."""


HARD_DEADLINE = float("inf")  # monotonic; set by main() a little after the time budget

HARD_MARGIN_SECONDS = (
    12 * 60
)  # the job has 25 min beyond the budget; one stretch without a check (a 10 min download) fits


def check_time() -> None:
    if time.monotonic() > HARD_DEADLINE:
        raise OutOfTime("hard time limit reached inside a subgroup")


def wait_for_result_table(page) -> None:
    """Until the result table shows its Export control (a table URL alone is not ready)."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    for _ in range(180):
        check_time()
        if "/bdl/errors/" in page.url:
            raise RuntimeError(f"BDL error page: {page.url}")
        with contextlib.suppress(PlaywrightTimeout):  # a long table postback; keep waiting
            settle(page)
        if page.get_by_text(re.compile(r"^(Eksport|Export)$", re.IGNORECASE)).first.is_visible():
            return
        page.wait_for_timeout(1000)
    raise RuntimeError(f"result table did not show its Export control; at {page.url}")


EXPORTS_JS = """els => els.map(e => ({
    id: e.id, text: (e.textContent || '').trim().replace(/\\s+/g, ' '),
    ready: !/aspNetDisabled/i.test(typeof e.className === 'string' ? e.className : '') && !e.disabled
           && Boolean(e.getAttribute('href') || e.getAttribute('onclick')),
    row: (e.closest('tr')?.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 500)}))"""


PACKAGE_MINUTES = 30  # a large package can take this long to generate (P2017, 10,416 values, 21 Oct)


def exports(page) -> list[dict[str, Any]]:
    """The account's generated packages listed on the start page, newest first (the site lists 3)."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    for attempt in range(4):  # the start page is slow while the site generates packages
        try:
            page.goto(f"{WEB}/start", wait_until="domcontentloaded", timeout=90_000)
            settle(page)
            return page.locator('[id$="_Export"]').evaluate_all(EXPORTS_JS)
        except PlaywrightTimeout:
            if attempt == 3:
                raise
            check_time()
            page.wait_for_timeout(15_000)
    return []


SETTLE_MINUTES = 10  # how long an earlier package may finish before it is treated as stuck

STUCK: list[list] = []  # packages that never finished generating (listed in the run summary)

STUCK_LOOKS: set[str] = set()  # their fingerprints: not waited for again in this run


def settled_exports(page) -> list[tuple[str, bool]]:
    """The account's package list (fingerprint, ready; newest first), after giving packages
    still generating SETTLE_MINUTES to finish. One that never finishes (a failed package, 21 Oct)
    stays in the list as not ready; generated_export tells it apart from ours by counting."""
    deadline = time.monotonic() + SETTLE_MINUTES * 60
    before: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        check_time()
        before = exports(page)
        if all(e["ready"] or fingerprint(e) in STUCK_LOOKS for e in before):
            return look(before)
        page.wait_for_timeout(10_000)
    for e in before:
        if not e["ready"] and fingerprint(e) not in STUCK_LOOKS:
            STUCK_LOOKS.add(fingerprint(e))
            STUCK.append([e["text"][:40], e["row"][-40:]])
    return look(before)


def generated_export(
    page, subgroup: dict[str, Any], workdir: Path, trace: list, seen: list[tuple[str, bool]]
) -> tuple[Path, str]:
    """Request a background package for the current selection and download it when ready.

    The site lists only the newest 3 packages, two packages of one subgroup made on one day
    look the same, and a failed package stays listed as not ready (21 Oct). So only the
    newest entry is followed, and it is ours when, after the request, it is a package seen
    generating that was not generating before (more not-ready entries of its look than
    before), or an additional ready package of its look (finished between two looks). The
    list name and the ZIP name (save_download) must both be this subgroup's."""
    button = download_button(page)
    note(page, trace, f"package requested ({len(seen)} packages listed before)")
    with page.expect_response(lambda r: r.request.method == "POST", timeout=360_000) as response_info:
        button.click(no_wait_after=True)
    if not response_info.value.ok:
        raise RuntimeError(f"BDL package request returned HTTP {response_info.value.status}")
    name = " ".join(subgroup["name"].split())[:40]
    generating_seen = False
    deadline = time.monotonic() + PACKAGE_MINUTES * 60
    listed: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        check_time()
        listed = exports(page)
        if listed:
            now = look(listed)
            top, top_ready = now[0]
            if not top_ready and now.count((top, False)) > seen.count((top, False)):
                generating_seen = True
            elif top_ready and (
                generating_seen
                or (  # an extra ready package, not an earlier slow one that finished meanwhile
                    now.count((top, True)) > seen.count((top, True))
                    and now.count((top, False)) >= seen.count((top, False))
                )
            ):
                entry = listed[0]
                if not (entry["text"].startswith(name) or name in entry["row"]):
                    raise RuntimeError(f"the newest package is not {subgroup['id']}: {entry['text'][:60]}")
                note(page, trace, "package ready")
                with page.expect_download(timeout=240_000) as download_info:
                    page.locator(f"#{entry['id']}").evaluate("e => e.click()")
                return save_download(download_info.value, subgroup, workdir)
        page.wait_for_timeout(10_000 if generating_seen else 2000)
    trace.append(
        {"step": "export list after waiting", "entries": [[e["ready"], e["text"][:40], e["row"][-40:]] for e in listed]}
    )
    raise RuntimeError(f"BDL package was requested but no new package appeared in {PACKAGE_MINUTES} minutes")


def select_dimensions(page, subgroup: dict[str, Any], trace: list) -> int | None:
    """Open the subgroup and select everything in every dimension; returns the information count."""
    page.goto(subgroup["url"], wait_until="domcontentloaded", timeout=60_000)
    settle(page)
    clicked: set[str] = set()
    for _ in range(20):  # every dimension's "select all", one postback at a time
        check_time()
        ids = page.locator('[id$="_SelectAll"]').evaluate_all(
            "els => els.filter(e => (e.offsetWidth || e.offsetHeight) && !e.disabled).map(e => e.id)"
        )
        todo = sorted(i for i in ids if i not in clicked)
        if not todo:
            break
        page.locator(f"#{todo[0]}").click()
        clicked.add(todo[0])
        settle(page)
    note(page, trace, f"selected all in {len(clicked)} dimensions")
    return information_count(page)


def table_export(page, subgroup: dict[str, Any], workdir: Path, trace: list, stem: str) -> tuple[Path, str]:
    """From the territories page: build the result table and download its relational CSV ZIP."""
    enabled_next(page).click()
    wait_for_result_table(page)
    note(page, trace, "result table")
    option = page.get_by_text(re.compile(r"CSV\s*[–-]\s*(tablica\s+)?relacyj", re.IGNORECASE)).first
    if not option.is_visible():
        page.get_by_text(re.compile(r"^(Eksport|Export)$", re.IGNORECASE)).first.click()
        option.wait_for(state="visible", timeout=15_000)
    with page.expect_download(timeout=600_000) as download_info:  # a 250-unit part takes ~4 min (23 Oct)
        option.click(no_wait_after=True)
    return save_download(download_info.value, subgroup, workdir, stem)


def export(
    page,
    subgroup: dict[str, Any],
    workdir: Path,
    trace: list,
    landed: dict[int, set[int]],
    land_part,
    deadline: float,
    split_allowed: bool = True,
    small_only: bool = False,
) -> dict[str, Any]:
    """Export one subgroup, landing each file as it is downloaded (land_part(result, index, total, selection)).

    Routes, as the September campaign: above MAX_INFORMATION values the website's background
    package ("Pobierz") of the whole subgroup; otherwise the result table of all territories;
    when the site cannot build that table (HTTP 500), territory parts per layout. `landed` maps
    a part total to the part indexes already in Landing for this version, so a run resumes.
    Without split_allowed a refused whole table is reported (needs_split) instead of split.
    Returns {"status": "downloaded" | "too_large" | "no_data" | "unfinished" | "needs_split",
    "information", "parts"}."""
    seen = [] if small_only else settled_exports(page)
    information = select_dimensions(page, subgroup, trace)
    if not information:
        return {"status": "no_data", "information": information}
    whole = {"kind": "download", "layout": None, "territories": ["all"], "dimensions": {}}
    if small_only and download_button(page) is not None:
        return {"status": "package", "information": information}
    if download_button(page) is not None:
        path, name = generated_export(page, subgroup, workdir, trace, seen)
        land_part({"path": path, "export_file_name": name, "information": information}, 1, 1, whole)
        return {"status": "downloaded", "information": information, "parts": 1}
    if information > MAX_INFORMATION:
        return {"status": "too_large", "information": information}
    split = any(total > 1 for total in landed)
    if split and not split_allowed:
        return {"status": "needs_split", "information": information}
    if not split:
        to_territories(page)
        select_all_units(page)
        note(page, trace, "all territories selected")
        try:
            path, name = table_export(page, subgroup, workdir, trace, subgroup["id"])
        except RuntimeError as exc:
            if "BDL error page" not in str(exc):
                raise
            note(page, trace, "whole table refused")
            if not split_allowed:
                return {"status": "needs_split", "information": information}
        else:
            land_part({"path": path, "export_file_name": name, "information": information}, 1, 1, whole)
            return {"status": "downloaded", "information": information, "parts": 1}
        select_dimensions(page, subgroup, trace)
    to_territories(page)
    parts = plan_parts(page, information)
    total = len(parts)
    done = landed.get(total, set())
    note(page, trace, f"{total} territory parts, {len(done)} already landed")
    fresh = True  # the territories page of the current dimension selection, nothing selected yet
    for index, part in enumerate(parts, start=1):
        if index in done:
            continue
        if time.monotonic() > deadline:
            return {"status": "unfinished", "information": information, "parts": total}
        check_time()
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        for attempt in (1, 2):  # a server error or a slow table: one retry after a pause
            if not fresh:
                if attempt == 2:  # after an error page the selection may be gone: select again
                    select_dimensions(page, subgroup, trace)
                    to_territories(page)
                else:
                    back_to_territories(page)
            set_layout(page, part["layout"])
            select_units(page, part["territories"])
            fresh = False
            try:
                path, name = table_export(page, subgroup, workdir, trace, f"{subgroup['id']}-{index:03d}")
                break
            except (RuntimeError, PlaywrightTimeout) as exc:
                retryable = isinstance(exc, PlaywrightTimeout) or "BDL error page" in str(exc)
                if attempt == 2 or not retryable:
                    raise RuntimeError(f"part {index} of {total} ({part['layout']}): {exc}") from exc
                note(page, trace, f"part {index}: {type(exc).__name__}, retrying after a pause")
                page.wait_for_timeout(60_000)
        land_part(
            {"path": path, "export_file_name": name, "information": information},
            index,
            total,
            {"kind": "download", "layout": part["layout"], "territories": part["territories"], "dimensions": {}},
        )
        done.add(index)
    return {"status": "downloaded", "information": information, "parts": total}


def main(
    limit: int = 20,
    budget_minutes: float = 50,
    only: list[str] | None = None,
    split: bool = False,
    small_only: bool = False,
    exclude: set[str] | None = None,
    shard: tuple[int, int] | None = None,
) -> int:
    """Export up to `limit` missing subgroups within the time budget.

    Exit 0: every selected subgroup has an outcome (landed, or reported: no data, too large,
    needs territory parts, failed this time; failures are retried by the next run and listed
    as an error annotation, while the landed ones go on to Bronze). Exit 2: the time budget
    ended the run with subgroups not yet visited (the next run resumes).

    small_only: subgroups that offer the background package are left to web_packages.py
    (reported as "package", not waited for); exclude: subgroups another route loads (the API
    list of #889); shard (index, count): only the subgroups whose stable hash falls in this
    job's share, so parallel jobs never work on the same subgroup."""
    global HARD_DEADLINE
    started = time.monotonic()
    deadline = started + budget_minutes * 60
    HARD_DEADLINE = deadline + HARD_MARGIN_SECONDS
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    api = Bdl.shared()
    api.deadline = HARD_DEADLINE
    held = landing_versions(client, bucket)
    walk = shard is None or shard[0] == 0  # one walker per run: job 0 (#3557)
    todo = [s for s in missing_subgroups(api, held, only, walk) if s["id"] not in (exclude or set())]
    if shard:
        todo = [s for s in todo if int(sha256(s["id"].encode()).hexdigest(), 16) % shard[1] == shard[0]]
    todo = todo[:limit]
    summary: dict[str, Any] = {
        "missing": len(todo),
        "landed": [],
        "too_large": [],
        "no_data": [],
        "needs_split": [],
        "package": [],
        "unfinished": [],
        "failed": [],
    }
    visited = 0
    ensure_browser()
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(accept_downloads=True, locale="pl-PL").new_page()
        page.set_default_timeout(120_000)
        login(page, req("SOURCE_GUS_BDL_WEB_LOGIN"), req("SOURCE_GUS_BDL_WEB_PASSWORD"))
        for subgroup in todo:
            if time.monotonic() > deadline:
                break
            trace: list = []
            began = time.monotonic()
            try:
                version = api.last_update(subgroup["id"], subgroup["subject"])
                landed = landed_parts(client, bucket, subgroup["id"], token(version))

                def land_part(result, index, total, selection, subgroup=subgroup, version=version):
                    land(client, bucket, subgroup, version, result, index, total, selection)

                result = export(page, subgroup, Path(tmp), trace, landed, land_part, deadline, split, small_only)
                if result["status"] == "downloaded":
                    seconds = round(time.monotonic() - began)
                    summary["landed"].append([subgroup["id"], result["information"], result["parts"], seconds])
                else:
                    summary[result["status"]].append([subgroup["id"], result["information"]])
                visited += result["status"] != "unfinished"
            except OutOfTime:
                summary["unfinished"].append([subgroup["id"], None])
                break
            except Exception as exc:  # one subgroup's failure is recorded; the run goes on
                summary["failed"].append([subgroup["id"], f"{type(exc).__name__}: {str(exc)[:200]}", trace[-2:]])
                visited += 1
            time.sleep(PAUSE_SECONDS)
        browser.close()
    summary["not_visited"] = len(todo) - visited
    summary["stuck_packages"] = STUCK
    summary["minutes"] = round((time.monotonic() - started) / 60)
    annotate("error" if summary["failed"] else "notice", "gus_bdl web export", summary)
    step_summary(
        "## gus_bdl · web export\n\n"
        + "\n".join(f"- {k}: {len(v) if isinstance(v, list) else v}" for k, v in summary.items())
        + "\n"
    )
    return 2 if summary["not_visited"] else 0
