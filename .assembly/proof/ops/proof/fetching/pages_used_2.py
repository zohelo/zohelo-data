"""Scenario check of FETCH-038: every source that reads pages asks robots.txt first, without a mark by hand.

Written by the architect before the code. Servers and storage: ops/proof/publisher.py and ops/proof/files.py.
What it relies on, in ingestion/to_landing/patterns/pages_used.py:

    lists(root)          (names, others): the names of the sources that read pages, and by name the reason of those that
                         say "reads_pages: false"; both in the order of the names. root is the folder of the repository
    who reads pages      what reads_pages() of run.py finds today: url_from.page in the settings, or the words of
                         PAGE_READER in ingestion/to_landing/<source>/; also a source that says "reads_pages: true"
    the reason           the comment on the same line, `reads_pages: false  # the page is a list for people only`.
                         Without a reason the line does not count
    the printed list     `python ingestion/to_landing/patterns/pages_used.py` prints "reads pages: <n>", then a line for
                         each name, "says no: <n>", then "<name>: <reason>" per line, and ends with 0
    the run              http.enforce(<source>) asks robots.txt before every request of a source in the first list.
                         run.py calls it since OPER-039, and since OPER-038 no source needs the mark
    a closed address     raises Disallowed with "<address>: closed by robots.txt: use the owner's own download or
                         park the source"
"""

from __future__ import annotations

import contextlib
import io
from pathlib import Path
from unittest import mock

import requests

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.publisher import Publisher, answer, rules_of

PROVES = [
    "ingestion/to_landing/patterns/pages_used.py",
    "ingestion/common/robots.py",
    "ingestion/to_landing/patterns/http.py",
]
ROOT = Path(__file__).resolve().parents[3]
FILE = "/documents/493365/1159389/zdrowotne%202025.xlsx/1"


def zus(robots: str) -> tuple[Publisher, int, str, list[str]]:
    """run.py starts zus_psz, whose settings have no mark here."""
    from ingestion.common import catalog_budget
    from ingestion.common import robots as rules
    from ingestion.to_landing import zus_psz
    import run

    rules.host_rules.cache_clear() if hasattr(rules.host_rules, "cache_clear") else None
    config = run.load_config()
    config["sources"]["zus_psz"].pop("reads_pages", None)
    pages = {zus_psz.BASE + one["page"]: [answer(200, f'<a href="{FILE}">a</a>')] for one in zus_psz.FAMILIES.values()}
    server = "https://psz.zus.pl"
    answers = {**pages, f"{server}/robots.txt": [answer(200, robots)], f"{server}{FILE}": [answer(200, b"a workbook")]}
    printed, code, said = io.StringIO(), -1, ""
    with (
        Files() as files,
        Publisher(answers) as publisher,
        mock.patch.object(requests.Session, "send", requests.Session.send),
        mock.patch.object(catalog_budget, "guard", lambda *_: True),
        mock.patch.object(run, "load_config", lambda: config),
        contextlib.redirect_stdout(printed),
    ):
        try:
            code = run.main(["activity", "--source", "zus_psz", "--activity", "landing.extract"])
        except Exception as fault:
            code, said = 1, str(fault)
        stored = [key for key in files.keys("01_landing/") if key.endswith(".bin")]
    return publisher, code, said, stored


def first() -> str:
    """The order of the requests."""
    publisher, code, said, stored = zus("User-agent: *\nDisallow: /data/\n")
    asked = publisher.urls(robots=True)
    many = sum(url.endswith("/robots.txt") for url in asked)
    if code or not stored or len(asked) < 3 or not asked[0].endswith("/robots.txt"):
        return f"{code} {said} {stored} {asked[:3]}"
    return f"{many} request for robots.txt, then the page"


def closed() -> str:
    """All pages are closed."""
    publisher, code, said, stored = zus("User-agent: *\nDisallow: /kategorie/\n")
    if not code or publisher.urls():
        return f"{code}, asked {publisher.urls()[:2]}"
    return f'"{said.split(": ", 1)[-1]}", {len(stored)} files' if said.startswith("https://psz.zus.pl/") else said


def words() -> str:
    """The text of the failure for the address of the example."""
    from ingestion.common import robots

    text = "User-agent: *\nDisallow: /data/\n"
    page = "https://z.example/data/a"
    answers = {"https://z.example/robots.txt": [answer(200, text)], page: [answer(200)]}
    with Files(), Publisher(answers) as publisher, rules_of("zus_psz"):
        try:
            requests.get(page)
        except robots.Disallowed as fault:
            files = len(publisher.urls())
            return f'"{str(fault).removeprefix(f"{page}: ")}", {files} files'
    return "read"


def unchecked() -> str:
    """A source that reads no pages is not stopped by robots.txt, as today."""
    with Files(), Publisher({"https://w.example/a": [answer(200)]}) as publisher, rules_of("gus_dbw"):
        requests.get("https://w.example/a")
    return f"{len(publisher.asked)} request"


def main() -> int:
    """All scenarios of FETCH-038."""
    cases = Cases()
    one = "1 request for robots.txt, then the page"
    cases.same("S-FETCH-038-1", "zus_psz", found=first, expected=one)
    cases.same("S-FETCH-038-1", "a source without pages", found=unchecked, expected="1 request")
    out = '"closed by robots.txt: use the owner\'s own download or park the source", 0 files'
    cases.same("S-FETCH-038-3", "Disallow: /data/", found=words, expected=out)
    cases.same("S-FETCH-038-3", "zus_psz, all pages closed", found=closed, expected=out)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
