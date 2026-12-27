"""Scenario check of SRC-007: all permissions still to be asked for in one list.

Written by the architect before the code. The names stand in .assembly/agreed/ingestion/common/permissions.py. What it
relies on:

    ingestion/common/permissions.yaml   finished list, waits in .assembly/proof/ until the issue is done; copy it as it
                                        stands. An entry: register (list of ids), use, question, page, asked, answer
    docs/sources/permissions.md         the text waits in .assembly/proof/ too
    a source that waits                 has "waits_for: permission" in its file in ingestion/register/ (SRC-003)
"""

from __future__ import annotations

import ast
import contextlib
from datetime import date
import importlib
import io
from pathlib import Path
import tempfile
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.store import ROOT

PROVES = [
    "ingestion/common/permissions.py",
    "ingestion/common/permissions.yaml",
    "docs/sources/permissions.md",
    "ingestion/register/*",
]
ASK = {
    "register": ["GL-035"],
    "use": "Show the figures.",
    "question": "May we show the figures?",
    "page": "https://www.irena.org/terms-and-conditions",
    "asked": None,
    "answer": None,
}
YES = {"asked": date(2027, 1, 5), "answer": "yes, with credit"}
REMINDER = "write the answer into the list of terms"
SENDING = {"smtplib", "email", "mailbox", "requests", "httpx", "urllib", "http", "socket", "subprocess", "webbrowser"}


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ingestion.common.permissions")


def ask(name: str, *entries: dict[str, Any], waits: bool = True, terms: str | None = "unresolved") -> list[Any]:
    """The answer of a function for a small repository: irena_stat, a parked source without a name, and this list."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for part in ("ingestion/register", "ingestion/common", "warehouse/seed_rows/source"):
            (root / part).mkdir(parents=True)
        irena = {"id": "GL-035", "source_system": "irena_stat", "provider": "IRENA", "status": "approved"}
        if waits:
            irena |= {"waits_for": "permission", "since": date(2026, 12, 22)}
        other = {"id": "GL-012", "provider": "IMF", "status": "parked", "waits_for": "file", "since": date(2026, 12, 1)}
        for item in (irena, other):
            path = root / "ingestion/register" / f"{str(item['id']).lower()}.yaml"
            path.write_text(yaml.safe_dump(item), encoding="utf-8")
        (root / "ingestion/common/permissions.yaml").write_text(yaml.safe_dump(list(entries)), encoding="utf-8")
        if terms is not None:
            text = f"source_key,register_id,licence_key\nirena_stat,GL-035,{terms}\n"
            (root / "warehouse/seed_rows/source/irena_stat.csv").write_text(text, encoding="utf-8")
        return list(getattr(program(), name)(root))


def faults(**changes: Any) -> list[str]:
    """What the check says about the one entry with these changes."""
    return ask("check_pull_request", {**ASK, **changes})


def real() -> str:
    """The entry of irena_stat on the real list."""
    (line,) = [line for line in program().lines(ROOT) if line["sources"] == ["irena_stat"]]
    question = "question" if line["question"].endswith("?") else line["question"]
    page = "page" if line["page"].startswith("https://") else line["page"]
    return f'{question}, {page}, "{line["asked"]}"'


def refused() -> str:
    """A source that waits and is not on the list."""
    found = ask("check_pull_request")
    return "refused" if found == ["irena_stat waits for a permission and is not on the list"] else str(found)


def sending() -> str:
    """How many ways to send something the program has."""
    text = (ROOT / "ingestion/common/permissions.py").read_text(encoding="utf-8")
    names: list[str] = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names.append(node.module or "")
    return str(len([name for name in names if name.split(".")[0] in SENDING]) + text.count("mailto:"))


def printed() -> tuple[int, bool]:
    """Whether the program prints every question of the real list."""
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        code = program().main()
    return code, all(line["question"] in text.getvalue() for line in program().lines(ROOT))


def main() -> int:
    """All scenarios of SRC-007."""
    cases = Cases()
    one, two, three, four = (f"S-SRC-007-{number}" for number in range(1, 5))
    cases.same(one, "irena_stat", found=real, expected='question, page, "not asked yet"')
    both = {**ASK, "register": ["GL-035", "GL-012"], **YES}
    common = {name: ASK[name] for name in ("use", "question", "page")}
    cases.same(
        one,
        "one question for two sources",
        found=lambda: ask("lines", both),
        expected=[
            {
                "sources": ["irena_stat", "GL-012"],
                "publisher": "IRENA, IMF",
                **common,
                "asked": "2027-01-05",
                "answer": "yes, with credit",
            }
        ],
    )
    cases.same(
        one,
        "not asked yet",
        found=lambda: ask("lines", ASK),
        expected=[{"sources": ["irena_stat"], "publisher": "IRENA", **common, "asked": "not asked yet", "answer": ""}],
    )
    cases.same(one, "printed", found=printed, expected=(0, True))
    cases.same(two, "no entry", found=refused, expected="refused")
    cases.same(two, "on the list", found=faults, expected=[])
    cases.same(two, "no source waits", found=lambda: ask("check_pull_request", waits=False), expected=[])
    for words, changes, expected in (
        ("no question", {"question": ""}, "irena_stat: no question"),
        ("no use", {"use": None}, "irena_stat: no use"),
        ("a page that is none", {"page": "info"}, "irena_stat: no page"),
        ("an unknown id", {"register": ["GL-035", "GL-999"]}, "GL-999: not in the register"),
        ("no day", {"answer": "no"}, "irena_stat: an answer without the day it was asked"),
    ):
        cases.same(two, words, found=lambda c=changes: faults(**c), expected=[expected])
    cases.same(two, "the real list", found=lambda: program().check_pull_request(ROOT), expected=[])
    cases.same(three, "answer yes", found=lambda: faults(**YES)[0].removeprefix("irena_stat: "), expected=REMINDER)
    cases.same(
        three,
        "a source without a row on the list of sources",
        found=lambda: ask("check_pull_request", {**ASK, **YES}, terms=None),
        expected=[f"irena_stat: {REMINDER}"],
    )
    cases.same(
        three,
        "the terms are written",
        found=lambda: ask("check_pull_request", {**ASK, **YES}, terms="irena_permission"),
        expected=[],
    )
    cases.same(three, "answer no", found=lambda: faults(**{**YES, "answer": "No, sorry"}), expected=[])
    cases.same(four, "mail, form", found=sending, expected="0")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
