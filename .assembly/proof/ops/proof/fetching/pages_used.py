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
                         run.py calls it since OPER-039, and since OPER-038 no source needs the mark
    a closed address     raises Disallowed with "<address>: closed by robots.txt: use the owner's own download or
                         park the source"
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from ops.proof.cases import Cases

PROVES = [
    "ingestion/to_landing/patterns/pages_used.py",
    "ingestion/common/robots.py",
    "ingestion/to_landing/patterns/http.py",
]
ROOT = Path(__file__).resolve().parents[3]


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


def main() -> int:
    """All scenarios of FETCH-005."""
    cases = Cases()
    cases.same("S-FETCH-005-2", "all sources", found=of_all, expected="2 lists, every source in at most one")
    names = ["by_code", "by_mark", "by_settings", "no_reason"]
    others = {"a_no_too": "no page at all", "says_no": "the page is a list for people only"}
    cases.same("S-FETCH-005-2", "a small repository", found=of_sample, expected=f"{names} {others}")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
