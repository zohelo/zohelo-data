"""Scenario check of FETCH-005: every source that reads pages asks robots.txt first, without a mark by hand.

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
                         run.py no longer needs the mark; its check of the source files no longer asks for it either
    a closed address     raises Disallowed with "<address>: closed by robots.txt: use the owner's own download or
                         park the source"
"""

from __future__ import annotations

from collections.abc import Iterator
import contextlib
from contextlib import contextmanager
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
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


@contextmanager
def sample() -> Iterator[Path]:
    """A small repository: which of its sources read pages."""
    page = "extraction: {bulk_file: {files: [{entity: a, url_from: {page: 'https://x.example', pattern: a}}]}}\n"
    settings = {
        "by_settings": page,
        "by_code": "",
        "by_mark": "reads_pages: true\n",
        "neither": "extraction: {bulk_file: {files: [{entity: a, url: 'https://x.example/a'}]}}\n",
        "says_no": f"reads_pages: false  # the page is a list for people only\n{page}",
        "no_reason": f"reads_pages: false\n{page}",
        "a_no_too": "reads_pages: false   #  no page at all  \n",
    }
    with tempfile.TemporaryDirectory() as folder:
        for name, text in settings.items():
            file = Path(folder) / f"ingestion/sources/{name}.yaml"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(f"source_system: {name}\n{text}", encoding="utf-8")
        code = Path(folder) / "ingestion/to_landing/by_code/parts/read.py"
        code.parent.mkdir(parents=True)
        code.write_text("from html.parser import HTMLParser\n", encoding="utf-8")
        yield Path(folder)


def of_sample() -> str:
    """The two lists of the small repository."""
    from ingestion.to_landing.patterns import pages_used

    with sample() as root:
        names, others = pages_used.lists(root)
    return f"{names} {others}"


def of_all() -> str:
    """The real sources: every one that is asked for robots.txt today is in the first list."""
    from ingestion.common.r2 import sources
    from ingestion.to_landing.patterns import pages_used

    names, others = pages_used.lists(ROOT)
    marked = {name for name, declared in sources().items() if (declared or {}).get("reads_pages")}
    if marked - set(names) or set(names) & set(others) or not set(names) | set(others) <= set(sources()):
        return f"missing {marked - set(names)}, in both {set(names) & set(others)}"
    if len(set(names)) != len(names) or list(names) != sorted(names) or list(others) != sorted(others):
        return "a name twice or in another order"
    if not all(others.values()):
        return "a reason is missing"
    program = ROOT / "ingestion/to_landing/patterns/pages_used.py"
    told = subprocess.run(
        [sys.executable, str(program)],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        check=False,
    )
    wanted = [f"reads pages: {len(names)}", *names, f"says no: {len(others)}"]
    wanted += [f"{name}: {why}" for name, why in others.items()]
    if told.returncode or told.stdout.splitlines() != wanted:
        return f"printed {told.returncode} {told.stdout[-300:]} {told.stderr[-300:]}"
    return "2 lists, every source in at most one"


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


def no_mark() -> list[str]:
    """The check of the source files without any mark."""
    import run

    config = run.load_config()
    for declared in config["sources"].values():
        declared.pop("reads_pages", None)
    return [text for text in run.config_problems(config) if "reads_pages" in text]


def main() -> int:
    """All scenarios of FETCH-005."""
    cases = Cases()
    one = "1 request for robots.txt, then the page"
    cases.same("S-FETCH-005-1", "zus_psz", found=first, expected=one)
    cases.same("S-FETCH-005-1", "a source without pages", found=unchecked, expected="1 request")
    cases.same("S-FETCH-005-1", "no mark is asked for", found=no_mark, expected=[])
    cases.same("S-FETCH-005-2", "all sources", found=of_all, expected="2 lists, every source in at most one")
    names = ["by_code", "by_mark", "by_settings", "no_reason"]
    others = {"a_no_too": "no page at all", "says_no": "the page is a list for people only"}
    cases.same("S-FETCH-005-2", "a small repository", found=of_sample, expected=f"{names} {others}")
    out = '"closed by robots.txt: use the owner\'s own download or park the source", 0 files'
    cases.same("S-FETCH-005-3", "Disallow: /data/", found=words, expected=out)
    cases.same("S-FETCH-005-3", "zus_psz, all pages closed", found=closed, expected=out)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
