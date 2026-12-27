"""Scenario check of DOCS-004: the generated backlog and the program that made it are gone, and nothing needs them.

Written by the architect before the code. Settled here for the coder:

- .github/backlog and ops/backlog_sync.py are removed. In ops/repo_check.py the function `backlog` and its line in
  `main` go, because this rule started the removed program; every other rule stays as it is.
- The texts of AGENTS.md, ops/README.md and docs/backlog.md are prepared and are not written here.
- Lines in .github/workflows that name the old program start nothing any more (OPER-017). They are taken out by the
  architect, not here.
- ops/runs/linked_issue.py and ops/alerts/cause.py work without the removed files and are not changed.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import importlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.github import HOME, GitHub

PROVES = ["ops/repo_check.py", "ops/README.md", "AGENTS.md", "docs/backlog.md"]
ROOT = Path(__file__).resolve().parents[3]
PLACES = ("run.py", "ops", "ingestion", "warehouse", "portal")
GONE = (".github/backlog", "ops/backlog_sync.py")
OLD = re.compile(r"backlog_sync|\.github/backlog")
LEFT_OUT = {"node_modules", "__pycache__", "target", "dbt_packages", "dist", ".wrangler"}
TASK = {"number": 12, "state": "open", "type": {"name": "Task"}, "labels": []}
DOWN = {
    "source": "eurostat",
    "step": "",
    "state": "failed",
    "since": "2026-12-24T12:58Z",
    "last_good": "2026-12-17T12:58Z",
    "last_failed": "2026-12-24T12:58Z",
    "next_run": "2026-12-31T12:40Z",
    "reason": "page 503 at stat.example",
    "run": "500",
}


def search(*places: str) -> str:
    """How often the old names stand in these files and folders, and where."""
    found = []
    for place in places:
        top = ROOT / place
        for path in [top] if top.is_file() else sorted(top.rglob("*")):
            name = path.relative_to(ROOT)
            if not path.is_file() or LEFT_OUT & set(name.parts) or name.parts[:2] == ("ops", "proof"):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            found += [f"{name}: {match.group(0)}" for match in OLD.finditer(text)]
    return f"{len(found)} matches" + "".join(f", {text}" for text in sorted(set(found)))


def removed() -> list[str]:
    """What should be gone and is still there."""
    return [name for name in GONE if (ROOT / name).exists()]


def pull_request(body: str) -> str:
    """The answer to a pull request with this text, in a repository without the old files; issue 12 is an open Task."""
    github = GitHub()
    github.answers[f"GET {HOME}/issues/12"] = TASK
    with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
        json.dump({"pull_request": {"body": body, "user": {"login": "somebody"}}}, file)
        file.flush()
        printed = io.StringIO()
        with (
            github,
            mock.patch.dict(os.environ, {"GITHUB_EVENT_PATH": file.name}),
            redirect_stdout(printed),
            redirect_stderr(printed),
        ):
            code = importlib.import_module("ops.runs.linked_issue").main()
    answer = "refused" if code else "passes"
    return f"{answer}, but {', '.join(removed())} still there" if removed() else answer


def alert() -> str:
    """The alerts after one source failed, in a repository without the old files."""
    epic = {"number": 5, "title": "Eurostat", "type": {"name": "Epic"}, "body": "<!-- zohelo:key=data/src-esta -->"}
    with GitHub(issues=[epic]) as github, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        importlib.import_module("ops.alerts.cause").sync({"made": "2026-12-27T14:47Z", "sources": [DOWN]})
        alerts = [issue for issue in github.open_issues() if {"name": "alert"} in issue["labels"]]
        parents = [path for _, path, _ in github.sent if path.endswith("/sub_issues")]
    answer = f"{len(alerts)} issue {'with' if parents else 'without'} a parent"
    return f"{answer}, but {', '.join(removed())} still there" if removed() else answer


def rules() -> str:
    """The rules that the check of the repository starts, read from its text."""
    text = (ROOT / "ops/repo_check.py").read_text(encoding="utf-8")
    names = re.findall(
        r'^        "([a-z0-9 ]+)": ', text.partition("checks = {")[2].partition("\n    }")[0], re.MULTILINE
    )
    kept = {
        "repository",
        "workflows",
        "compile",
        "ruff check",
        "dbt compile",
        "configuration",
        "seed files",
        "gold shape",
    }
    return f"backlog {'started' if 'backlog' in names else 'not started'}, {len(kept - set(names))} others lost"


def main() -> int:
    """All scenarios of DOCS-004."""
    cases = Cases()
    first, second, third = "S-DOCS-004-1", "S-DOCS-004-2", "S-DOCS-004-3"
    cases.same(first, 'no "Closes #N"', found=lambda: pull_request("Better words."), expected="refused")
    cases.same(first, "an open issue", found=lambda: pull_request("Closes #12"), expected="passes")
    cases.same(second, "search", found=lambda: search(*PLACES), expected="0 matches")
    cases.same(second, "the documents", found=lambda: search("AGENTS.md", "docs/backlog.md"), expected="0 matches")
    cases.same(second, "both are removed", found=removed, expected=[])
    cases.same(second, "the check of the repository", found=rules, expected="backlog not started, 0 others lost")
    cases.same(third, "alert for eurostat", found=alert, expected="1 issue without a parent")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
