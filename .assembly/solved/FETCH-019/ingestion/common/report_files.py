"""Reads the pages of KNF and GPW with their lists of reports."""

from __future__ import annotations

from datetime import date, timedelta
import html
import json
import re
import time
from typing import Any

import requests

from ingestion.to_landing.patterns import bulk_file

PAUSE_SECONDS = 5  # between any two requests to one host

RETRIES = 3

MAX_PAGES = 60  # pages of one KNF day or of one GPW pass: beyond this is an error or a stop, never an endless loop

FIELDS = {  # the reduced row of each source: every value is text, as listed; never the title (persons)
    "knf_espi": ["report_id", "issuer_name", "received_date", "report_type", "link"],
    "gpw_ebi": ["report_id", "published_text", "category", "report_number", "issuer_name", "isin", "link"],
}


class Refused(RuntimeError):
    """The host answered a request with a 4xx: the day is not read, and nothing else is tried."""


class Layout(ValueError):
    """A page that does not have the layout the parser knows: nothing is guessed from it."""


class Reader:
    """One polite HTTP session: sequential requests, a pause before each one after the first, bounded retries."""

    def __init__(self, pause: float = PAUSE_SECONDS) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": bulk_file.USER_AGENT, "Accept-Language": "pl,en"})
        self.pause, self.requests, self.last = pause, 0, 0.0

    def fetch(self, method: str, url: str, **kwargs: Any) -> str:
        """The response body as text (UTF-8, broken bytes replaced). 4xx except 408/429 raises Refused at once."""
        for attempt in range(RETRIES):
            wait = self.pause - (time.monotonic() - self.last)
            if self.requests and wait > 0:
                time.sleep(wait)
            self.requests += 1
            try:
                response = self.session.request(method, url, timeout=(30, 60), **kwargs)
                self.last = time.monotonic()
                if 400 <= response.status_code < 500 and response.status_code not in bulk_file.RETRY_STATUSES:
                    raise Refused(f"{response.status_code}: {url}")
                if response.status_code != 200:
                    raise RuntimeError(f"HTTP {response.status_code}")
                return response.content.decode("utf-8", "replace")
            except Refused:
                raise
            except (requests.RequestException, RuntimeError) as exc:
                self.last = time.monotonic()
                if attempt == RETRIES - 1:
                    raise RuntimeError(f"{url}: {type(exc).__name__}: {str(exc)[:200]}") from exc
                print(json.dumps({"status": "retry", "url": url, "error": str(exc)[:200]}), flush=True)
                time.sleep(30 * (attempt + 1))
        raise RuntimeError("unreachable")


def text(fragment: str) -> str:
    """The text of an HTML fragment: tags dropped, entities resolved, white space collapsed."""
    return " ".join(html.unescape(re.sub(r"(?s)<[^>]+>", " ", fragment)).split())


# --- KNF OAM list (https://moam.knf.gov.pl/moam.nsf) -------------------------------------------------------------

KNF_BASE = "https://moam.knf.gov.pl/moam.nsf/"

KNF_PAGE = KNF_BASE + "mOAM?readForm&RestrictToCategory={day}&start={start}&count={count}"  # the list's own pager

KNF_PAGE_ROWS = 20

KNF_MESSAGE = re.compile(r"Liczba raport\S+ za dzie\S+ (\d{4}-\d{2}-\d{2}) wynosi (\d+)")

KNF_PAGER = re.compile(r"RestrictToCategory=(\d{4}-\d{2}-\d{2})&(?:amp;)?start=(\d+)&(?:amp;)?count=(\d+)")

# The ESPI form code that starts a listed title ("RB, …", "QSr, …", "RB_FI_E_30.04.18, …", "UNI-EN, …"); a title
# that does not start with one gives "" (Silver: _U). Only the code is kept, never the rest of the title.
KNF_TYPE = re.compile(r"^([A-Z][A-Z0-9]*[a-z]?(?:[_-][A-Za-z0-9.]+)*)\s*,")

KNF_TR = re.compile(r'(?is)<tr class="(?:even|odd)">(.*?)</tr>')

KNF_CELLS = re.compile(
    r"(?is)^\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>\s*(\d{4}-\d{2}-\d{2})\s*</td>\s*<td[^>]*>\s*"
    r'<a href="?0/([0-9A-Fa-f]{32})"?\s*>(.*?)</a>\s*</td>\s*<td[^>]*>.*?</td>\s*$'
)


def report_type(title: str) -> str:
    found = KNF_TYPE.match(title)
    return found.group(1) if found and len(found.group(1)) <= 30 else ""


def parse_knf(page: str) -> tuple[str | None, int | None, list[dict[str, str]]]:
    """(day, number of reports the page states for the day, the page's rows). Each list row has four cells:
    issuer, date received, title linking the report's page (``0/<document id>``), file link (not kept); of the
    title only the form code is kept. The number is the page's "Liczba raportów za dzień … wynosi N" message, else
    the end of the pager's last link (``start + count - 1``); a day of one page states none. A row of another
    shape raises Layout."""
    stated = KNF_MESSAGE.search(page)
    if not stated:
        pages = [(d, int(start) + int(count) - 1) for d, start, count in KNF_PAGER.findall(page)]
        if pages:
            return pages[0][0], max(end for _, end in pages), _knf_rows(page)
    return (stated.group(1), int(stated.group(2)), _knf_rows(page)) if stated else (None, None, _knf_rows(page))


def _knf_rows(page: str) -> list[dict[str, str]]:
    rows = []
    for cells in KNF_TR.findall(page):
        found = KNF_CELLS.match(cells)
        if not found:
            raise Layout(f"KNF list row of unknown shape ({len(cells)} characters)")
        issuer, received, document, title = found.groups()
        rows.append(
            {
                "report_id": document.upper(),
                "issuer_name": text(issuer),
                "received_date": received,
                "report_type": report_type(text(title)),
                "link": f"{KNF_BASE}0/{document.upper()}",
            }
        )
    return rows


def read_knf_day(reader: Reader, day: date) -> tuple[int | None, list[dict[str, str]], str]:
    """Every row the list holds for one day of receipt, page by page (the pager's own ``start`` steps of 20),
    with the number the list states for the day. A day whose rows do not add up to that number is read once more
    (a report arrived between two pages) and then fails."""
    first = KNF_PAGE.format(day=day.isoformat(), start=1, count=KNF_PAGE_ROWS)
    for attempt in (1, 2):
        rows: dict[str, dict[str, str]] = {}
        listed, start = None, 1
        for _ in range(MAX_PAGES):
            url = KNF_PAGE.format(day=day.isoformat(), start=start, count=KNF_PAGE_ROWS)
            stated_day, stated, found = parse_knf(reader.fetch("GET", url))
            if stated_day is not None and stated_day != day.isoformat():
                raise Layout(f"KNF list answered for {stated_day}, asked for {day}")
            if any(row["received_date"] != day.isoformat() for row in found):
                raise Layout(f"KNF list of {day} holds a row of another day")
            if start == 1:  # the first page's statement; a later page's pager lists only the other pages
                listed = stated
            rows.update({row["report_id"]: row for row in found})
            start += KNF_PAGE_ROWS
            if len(found) < KNF_PAGE_ROWS or (listed is not None and start > listed):
                break
        else:
            raise Layout(f"KNF list of {day}: more than {MAX_PAGES} pages")
        if listed is None or len(rows) == listed:
            return listed, list(rows.values()), first
        if attempt == 2:
            raise RuntimeError(f"KNF list of {day}: {len(rows)} rows read, {listed} stated")
    raise RuntimeError("unreachable")


# --- GPW report list (https://www.gpw.pl/espi-ebi-reports) -------------------------------------------------------

GPW_PAGE = "https://www.gpw.pl/espi-ebi-reports"

GPW_REPORT = "https://www.gpw.pl/espi-ebi-report?geru_id={id}"

GPW_ITEM = re.compile(r"(?is)<li\b[^>]*>(.*?)</li>")

GPW_PARTS = re.compile(
    r'(?is)<span class="date">(.*?)</span>\s*<strong class="name">\s*'
    r'<a href="espi-ebi-report\?geru_id=(\d+)[^"]*">(.*?)</a>\s*</strong>.*?<p>(.*?)</p>'
)

GPW_HEAD = re.compile(r"^(\d{2})-(\d{2})-(\d{4}) (\d{2}:\d{2}:\d{2})$")

ISIN = re.compile(r"^(.*\S)\s*\(([A-Z]{2}[A-Z0-9]{9}[0-9])\)$")


def parse_gpw(page: str) -> list[dict[str, str]]:
    """The report rows of a list page or of a "Show more" fragment, ESPI and EBI alike, with ``system`` to tell
    them apart. Each item is ``<date time> | <category> | <system> | <number>``, the issuer with its ISIN in
    brackets linking the report's page, and the title (never kept: it can name persons). In EBI items the link
    text is the title followed by the issuer (Dev trial 43831909084): the title, as the item's ``<p>`` gives it,
    is cut off the front; a link text that still holds the title raises Layout, so a title never reaches Landing.
    An item that names a report in another shape raises Layout; error messages name the report id, never text.
    The price and change beside the issuer are not read."""
    rows = []
    for item in GPW_ITEM.findall(page):
        if "geru_id=" not in item:
            continue
        found = GPW_PARTS.search(item)
        if not found:
            raise Layout(f"GPW list item of unknown shape ({len(item)} characters)")
        head = [part.strip() for part in text(found.group(1)).split("|")]
        if len(head) != 4 or not GPW_HEAD.match(head[0]) or head[2] not in {"ESPI", "EBI"}:
            raise Layout(f"GPW list item head of unknown shape at report {found.group(2)}")
        issuer, title = text(found.group(3)), text(found.group(4))
        if title and issuer.startswith(title + " "):
            issuer = issuer[len(title) :].strip()
        if title and title in issuer:
            raise Layout(f"GPW list item {found.group(2)}: the issuer link holds the title")
        with_isin = ISIN.match(issuer)
        rows.append(
            {
                "report_id": found.group(2),
                "published_text": head[0],
                "category": head[1],
                "system": head[2],
                "report_number": head[3],
                "issuer_name": with_isin.group(1) if with_isin else issuer,
                "isin": with_isin.group(2) if with_isin else "",
                "link": GPW_REPORT.format(id=found.group(2)),
            }
        )
    return rows


GPW_AJAX = "https://www.gpw.pl/ajaxindex.php"  # where the list page's own form posts ("Show more")

GPW_PAGE_ROWS = 15

GPW_FORM = [  # the fields of the page's form ``espi-union-reports`` as the browser sends them, EBI ticked only
    ("action", "GPWEspiReportUnion"),
    ("start", "ajaxSearch"),
    ("page", "espi-ebi-reports"),
    ("format", "html"),
    ("lang", "EN"),
    ("letter", ""),
    ("categoryRaports[]", "EBI"),
    *[("typeRaports[]", kind) for kind in ("RB", "P", "Q", "O", "R")],
    ("searchText", ""),
    ("date", ""),
]


def gpw_day(row: dict[str, str]) -> date:
    found = GPW_HEAD.match(row["published_text"])
    return date(int(found.group(3)), int(found.group(2)), int(found.group(1)))


def gpw_moment(row: dict[str, str]) -> tuple[date, str]:
    return gpw_day(row), GPW_HEAD.match(row["published_text"]).group(4)


def read_gpw_since(reader: Reader, floor: date) -> tuple[dict[date, list[dict[str, str]]], date, int]:
    """The EBI rows of the list published on ``floor`` or later, by day, read newest first, 15 rows a request,
    until a row older than ``floor``, a short page (the end of the list) or MAX_PAGES. Returns (rows by day, the
    first day read in full, rows of other systems dropped). The list must be in publication order, newest first:
    only then is every day after the oldest row read complete; another order raises Layout."""
    rows: dict[str, dict[str, str]] = {}
    previous, covered, other = None, floor, 0
    for page in range(MAX_PAGES):
        form = [*GPW_FORM, ("offset", str(page * GPW_PAGE_ROWS)), ("limit", str(GPW_PAGE_ROWS))]
        found = parse_gpw(reader.fetch("POST", GPW_AJAX, data=form, headers={"X-Requested-With": "XMLHttpRequest"}))
        if page == 0 and not found:  # the EBI list holds reports back to 2011: an empty top is a changed request
            raise Layout("GPW list answered no report rows on its first page")
        for row in found:
            moment = gpw_moment(row)
            if previous is not None and moment > previous:
                raise Layout(f"GPW list is not newest first at report {row['report_id']} ({row['published_text']})")
            previous = moment
            if row["system"] != "EBI":
                other += 1
            elif moment[0] >= floor:
                rows[row["report_id"]] = row
        if len(found) < GPW_PAGE_ROWS or (previous is not None and previous[0] < floor):
            break
    else:  # the page limit came first: the oldest day read may be cut, so it is left for a later run
        covered = previous[0] + timedelta(days=1)
    by_day: dict[date, list[dict[str, str]]] = {}
    for row in rows.values():
        if gpw_day(row) >= covered:
            by_day.setdefault(gpw_day(row), []).append(row)
    return by_day, covered, other


def document(source: str, day: date, listed: int | None, rows: list[dict[str, str]]) -> bytes:
    """The day's reduced rows as one JSON document with a stable byte form (rows by report id, keys sorted)."""
    fields = FIELDS[source]
    kept = sorted(({f: row[f] for f in fields} for row in rows), key=lambda row: row["report_id"])
    body = {"source": source, "day": day.isoformat(), "listed": listed, "fields": fields, "rows": kept}
    return json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
