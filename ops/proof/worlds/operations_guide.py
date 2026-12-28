"""What the checks of OPER-046 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import importlib
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any

import yaml

from ops.proof.github import GitHub
from ops.proof.page import anchor

ROOT = Path(__file__).resolve().parents[3]
START = "https://github.com/zohelo/zohelo-data/blob/main/docs/repair.md"
LIST = "ops/alerts/guide.yaml"
HEADINGS = {
    "publisher": "A publisher does not answer",
    "hold": "A publisher does not answer",
    "source": "A source fails",
    "table": "A table does not build",
    "rule": "A rule about the data fails",
    "file": "Published figures are wrong",
    "access": "An address is open without sign-in",
    "requests": "The limit of requests is reached",
    "runs": "Nothing runs any more",
    "platform": "Nothing runs any more",
    "lock": "The lock on original files is missing",
    "parts": "A part has a known weakness",
    "weakness": "A part has a known weakness",
    "security": "A part has a known weakness",
    "security:reporting": "The private way to report is closed",
    "sign-in:refused": "Many refused sign-ins",
    "sign-in:record": "A key has to be changed",
    "portal": "The portal does not answer",
    "portal:key": "A key has to be changed",
    "all_back": "A table cannot be made again from its files",
    "rebuild": "A table cannot be made again from its files",
    "second-copy": "The second copy stops",
    "second-copy:key": "A key has to be changed",
}


def guide() -> Any:
    """The module of the issue."""
    return importlib.import_module("ops.alerts.guide")


def alerts() -> Any:
    """The module of the alerts."""
    return importlib.import_module("ops.alerts.cause")


def last_line(github: GitHub) -> str:
    """The last line of the only open alert that its reader sees."""
    [issue] = github.open_issues()
    seen = re.sub(r"<!--.*?-->", "", issue["body"], flags=re.DOTALL)
    return [line.strip() for line in seen.splitlines() if line.strip()][-1]


def raised(cause: str) -> str:
    """The last line of an alert with this cause."""
    with GitHub() as github:
        alerts().raise_alert(cause, "It stopped", "2026-12-24", "1 table", "look at it")
        return last_line(github)


def of_states() -> str:
    """The last line of an alert that comes from the states of the sources."""
    failed = {
        "source": "fao",
        "step": "",
        "state": "failed",
        "since": "2026-12-24T12:58Z",
        "last_good": "2026-12-17T12:58Z",
        "last_failed": "2026-12-24T12:58Z",
        "next_run": "2026-12-31T12:40Z",
        "reason": "no rows",
        "run": "500",
    }
    with GitHub() as github:
        importlib.import_module("ops.alerts.states").sync(
            {"made": "2026-12-27T14:47Z", "newest_record": "", "sources": [failed]}
        )
        return last_line(github)


def fields() -> str:
    """What the list of alerts says about what is to be done."""
    with GitHub():
        alerts().raise_alert("table:gold.fact_births", "It stopped", "2026-12-24", "1 table", "look at it")
        return str(alerts().open_alerts()[0]["to_do"])


def every_cause() -> list[str]:
    """The causes that lead to another heading than the issue says."""
    ends = {cause if ":" in cause else f"{cause}:x": heading for cause, heading in HEADINGS.items()}
    return [cause for cause, heading in ends.items() if guide().link(cause) != f"{START}#{anchor(heading)}"]


def list_as_written() -> list[str]:
    """The entries of the file that differ from the issue; more entries may be there."""
    there = yaml.safe_load((ROOT / LIST).read_text(encoding="utf-8"))
    return [cause for cause, heading in HEADINGS.items() if there.get(cause) != heading]


def faults(page: tuple[str, str] = ("", ""), program: str = "", place: str = "ops/x/y.py") -> str:
    """The faults of a small repository, after one change of docs/repair.md or with one more program."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name in ("docs/repair.md", LIST):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, root / name)
        text = (root / "docs/repair.md").read_text(encoding="utf-8")
        assert page[0] in text, page[0]
        (root / "docs/repair.md").write_text(text.replace(*page) if page[0] else text, encoding="utf-8")
        (root / place).parent.mkdir(parents=True, exist_ok=True)
        (root / place).write_text(program, encoding="utf-8")
        return " | ".join(guide().check_pull_request(root)) or "0 faults"
