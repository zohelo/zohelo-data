"""Single steps on the pages of GUS: sign in, choose, save."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

from ingestion.to_landing.gus_bdl.export_plan import UNITS, WEB, settle

INFO_RE = re.compile(r"Wybrano\s+([0-9\s]+)\s+informacji", re.IGNORECASE)


def information_count(page) -> int | None:
    match = INFO_RE.search(page.locator("body").inner_text())
    return int(match.group(1).replace(" ", "").replace("\xa0", "")) if match else None


def note(page, trace: list, step: str) -> None:
    """Record where the browser is (URL, selection count, start of the visible text)."""
    text = page.locator("body").inner_text()
    trace.append(
        {
            "step": step,
            "url": page.url[-90:],
            "information": information_count(page),
            "text": " ".join(text.split())[:160],
        }
    )


def save_download(download, subgroup: dict[str, Any], workdir: Path, stem: str = "") -> tuple[Path, str]:
    """Save a provider ZIP after checking its name identifies the subgroup and it is a ZIP."""
    name = download.suggested_filename
    number = subgroup["id"][1:]
    if not re.search(rf"(?:^|_){number}(?:_|\.)", name, re.IGNORECASE):
        raise RuntimeError(f"export file name {name!r} does not identify {subgroup['id']}")
    path = workdir / f"{stem or subgroup['id']}.zip"
    download.save_as(path)
    if path.read_bytes()[:2] != b"PK":
        raise RuntimeError(f"export of {subgroup['id']} is not a ZIP archive")
    return path, name


def enabled_next(page):
    """The 'Dalej' button once the page's postback has finished."""
    for _ in range(40):
        for control_id in ("ctl00_ContentPlaceHolder_dalej1", "ctl00_ContentPlaceHolder_dalej2"):
            control = page.locator(f"#{control_id}")
            if control.count() and control.is_visible() and control.is_enabled():
                return control
        page.wait_for_timeout(500)
    raise RuntimeError("no enabled 'Dalej' button after the BDL postback")


def signed_in(page) -> bool:
    try:
        text = page.locator("body").inner_text(timeout=10_000)
    except Exception:  # a page mid-navigation has no body yet
        return False
    return "Użytkownik:" in text and "Gość" not in text


def login(page, email: str, password: str) -> None:
    """Sign in; the site can take many seconds to answer in the evening (22 Oct), so the
    result is awaited, and a failed attempt (no signed-in page, or a browser error) is tried
    again twice. A sign-in that completed late is noticed before the form is filled again."""
    from playwright.sync_api import Error as PlaywrightError

    for attempt in range(3):
        try:
            page.goto(f"{WEB}/logowanie", wait_until="domcontentloaded", timeout=90_000)
            if signed_in(page):
                return
            page.locator("#ctl00_ContentPlaceHolder_Email").fill(email, timeout=60_000)
            page.locator("#ctl00_ContentPlaceHolder_Password").fill(password, timeout=60_000)
            page.locator("#ctl00_ContentPlaceHolder_SignIn").click(timeout=60_000)
            for _ in range(60):  # up to a minute for the signed-in page
                page.wait_for_timeout(1000)
                if signed_in(page):
                    return
        except PlaywrightError:
            if attempt == 2:
                raise
        page.wait_for_timeout(30_000)
    raise RuntimeError("BDL website login failed (3 attempts)")


DOWNLOAD_IDS = ("ctl00_ContentPlaceHolder_download1", "ctl00_ContentPlaceHolder_download2")


def download_button(page):
    for control_id in DOWNLOAD_IDS:
        control = page.locator(f"#{control_id}")
        if control.count() and control.is_visible() and control.is_enabled():
            return control
    return None


def fingerprint(entry: dict[str, Any]) -> str:
    return sha256(json.dumps([entry["text"], entry["row"]]).encode()).hexdigest()


def look(listed: list[dict[str, Any]]) -> list[tuple[str, bool]]:
    return [(fingerprint(e), bool(e["ready"])) for e in listed]


SELECTED = "ctl00_ContentPlaceHolder_terytList_SelectedUnits"


def to_territories(page) -> None:
    enabled_next(page).click()
    page.wait_for_url(re.compile(r"/bdl/dane/podgrup/teryt"), timeout=30_000)
    settle(page)


def select_units(page, values: list[str]) -> None:
    """Move exactly these units to the selection."""
    page.evaluate(
        f"""values => {{ const b = window.$find('{UNITS}'); b.clearSelection();
        for (const v of values) {{ const item = b.findItemByValue(v);
            if (!item) throw new Error('unit ' + v + ' not listed'); item.select(); }} }}""",
        values,
    )
    page.locator("button.rlbTransferFrom:visible").first.click()
    settle(page)
    page.wait_for_function(
        f"n => (window.$find('{SELECTED}')?.get_items?.()?.get_count?.() || 0) === n", arg=len(values), timeout=45_000
    )


def select_all_units(page) -> None:
    page.locator("#ctl00_ContentPlaceHolder_terytList_MenuButton").click()
    page.locator("li.rmItem").filter(has_text="Zaznacz wszystkie").first.locator(".rmLink").click()
    settle(page)
    page.locator("button.rlbTransferAllFrom").first.click()
    settle(page)
    page.wait_for_function(f"() => (window.$find('{SELECTED}')?.get_items?.()?.get_count?.() || 0) > 0", timeout=45_000)


def back_to_territories(page) -> None:
    """The territories page of the current dimension selection, with no units selected
    (re-entry between parts takes seconds; selecting every dimension again took a minute)."""
    page.goto(f"{WEB}/dane/podgrup/teryt", wait_until="domcontentloaded", timeout=90_000)
    settle(page)
    if page.evaluate(f"() => window.$find('{SELECTED}')?.get_items?.()?.get_count?.() || 0"):
        page.locator("button.rlbTransferAllTo").first.click()
        settle(page)
