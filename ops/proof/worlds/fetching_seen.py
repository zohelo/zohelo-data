"""What the checks of FETCH-013 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import io
import re

from ops.proof.files import Files
from ops.proof.publisher import Publisher, answer

PAGE = "https://www.zus.example/list"
CALENDARS = "https://stat.gov.pl/banki-i-bazy-danych/sdds/kalendarz-upowszechniania-danych"
OF_POLAND = "sdds_dane_gospodarcze_i_finansowe_dla_polski_23-12-2026.xlsx"
CALENDAR = "sdds_kalendarz_upowszechniania_danych_w_23-12-2026.xlsx"


def page(names: list[str], folder: str = "/files/") -> str:
    """A page with these files and nothing else."""
    links = "".join(f'<li><a href="{folder}{name}">a file</a></li>' for name in names)
    return f"<html><body><ul>{links}</ul></body></html>"


def printed(run: Callable[[], int], pages: dict[str, str], held: tuple[str, str] | None) -> tuple[bool, str]:
    """Did the run fail, and what it printed. `held`: the source and entity of a file an earlier run stored."""
    out, failed = io.StringIO(), False
    with Files() as files:
        if held:
            files.land(*held, b"the file of an earlier run")
        with Publisher({url: [answer(200, body)] for url, body in pages.items()}), contextlib.redirect_stdout(out):
            try:
                failed = run() != 0
            except Exception:
                failed = True
    return failed, out.getvalue()


def line(failed: bool, text: str) -> str:
    """The one line of the failure."""
    lines = [one for one in text.splitlines() if one.startswith("failed: ")]
    if not failed:
        return "the run did not fail"
    return lines[0] if len(lines) == 1 else f"{len(lines)} lines with failed: {text[-300:]}"


def bulk(names: list[str], first: bool = False, body: str | None = None, **more: bool) -> tuple[bool, str]:
    """A source of the shared way whose page has these files and not the one it looks for."""
    from ingestion.to_landing.patterns import bulk_file

    spec = {"entity": "table", "format": "raw", "url_from": {"page": PAGE, "pattern": r"wanted_\d+\.xlsx$"}, **more}
    held = None if first else ("zus_example", "table")
    return printed(
        lambda: bulk_file.main("zus_example", "load", specs=[spec]), {PAGE: page(names) if body is None else body}, held
    )


def five() -> str:
    """All five names, shortened after the second as in the example."""
    names = [f"name{n}.xlsx" for n in range(1, 6)]
    found = line(*bulk(names))
    return found.replace(", ".join(names), "name1.xlsx, name2.xlsx, ...")


def many() -> str:
    """45 names."""
    found = line(*bulk([f"table%20{n}.xlsx" for n in range(1, 46)]))
    names = re.findall(r"table \d+\.xlsx", found)
    if names != [f"table {n}.xlsx" for n in range(1, len(names) + 1)] or not found.startswith("failed: 45 files"):
        return found
    more = re.search(r" and (\d+ more)$", found)
    return f'{len(names)} names and "{more.group(1) if more else found}"'


def twenty() -> str:
    """Exactly 20 names: nothing is left to count."""
    names = [f"n{n}.csv" for n in range(20)]
    return line(*bulk(names)).replace(", ".join(names), "all")


def only_pages() -> str:
    """Links that lead to pages, not to files."""
    return line(*bulk([], body='<a href="/a.html">a</a> <a href="/b">b</a> <a href="/c.php?x=1">c</a>'))


def sdds(names: list[str], first: bool = False) -> tuple[bool, str]:
    """The calendar of Statistics Poland."""
    from ingestion.to_landing import sdds_calendar

    folder = "/files/gfx/portalinformacyjny/"
    pages = {CALENDARS: page(names, folder), **{f"https://stat.gov.pl{folder}{name}": "a workbook" for name in names}}
    return printed(sdds_calendar.extract, pages, None if first else ("sdds_calendar", "calendar_2025"))


def calendar() -> str:
    """The name with a day: the entity it is stored under."""
    failed, text = sdds([CALENDAR, OF_POLAND])
    found = set(re.findall(r"calendar_20\d\d", text))
    return f"failed: {text[-300:]}" if failed else ", ".join(sorted(found))


def other() -> str:
    """The second workbook of the same page."""
    failed, beside = sdds([CALENDAR, OF_POLAND])
    if failed or OF_POLAND not in beside:
        return f"beside the calendar: {beside[-300:]}"
    alone = line(*sdds([OF_POLAND]))
    named = alone.startswith("failed: ") and OF_POLAND in alone
    return "not a calendar, listed as a name it saw" if named else alone


def zus(names: list[str]) -> str:
    """All pages of zus_psz show these files."""
    from ingestion.to_landing import zus_psz

    pages = {zus_psz.BASE + spec["page"]: page(names) for spec in zus_psz.FAMILIES.values()}
    found = line(*printed(lambda: zus_psz.extract(60), pages, ("zus_psz", "insured_health_2025")))
    if names:
        return found
    missing = [url for url in pages if f"{url} answered 200, 0 links" not in found]
    return "every page named" if found.startswith("failed: ") and not missing else found
