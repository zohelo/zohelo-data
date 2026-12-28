"""Scenario check of SRC-025: all permissions still to be asked for in one list.

Written by the architect before the code. The names stand in .assembly/agreed/ingestion/common/permissions.py. What it
relies on:

    ingestion/common/permissions.yaml   finished list, waits in .assembly/proof/ until the issue is done; copy it as it
                                        stands. An entry: register (list of ids), use, question, page, asked, answer
    docs/sources/permissions.md         the text waits in .assembly/proof/ too
    a source that waits                 has "waits_for: permission" in its file in ingestion/register/ (SRC-003)
"""

from __future__ import annotations

import ast

from ops.proof.cases import Cases
from ops.proof.store import ROOT

PROVES = [
    "ingestion/common/permissions.py",
    "ingestion/common/permissions.yaml",
    "docs/sources/permissions.md",
    "ingestion/register/*",
]
SENDING = {"smtplib", "email", "mailbox", "requests", "httpx", "urllib", "http", "socket", "subprocess", "webbrowser"}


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


def main() -> int:
    """All scenarios of SRC-025."""
    cases = Cases()
    four = "S-SRC-025-4"
    cases.same(four, "mail, form", found=sending, expected="0")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
