"""What the checks of DOCS-007 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any
from unittest import mock

from ops.proof.github import HOME, GitHub

ROOT = Path(__file__).resolve().parents[3]
FOLDER = ".spec-engine/changes/zohelo-data"
ENTRY = "- LOA-06 The rows of the last good version stay.\n  Status: new\n  Source: R-31, existing BR-09"
SRS = f"""# Requirements

{ENTRY}

- LOA-07 A refused file is set aside.
  Status: new
  Source: R-32

- REG-04 The state of a source is worked out by a script.
  Status: built
  Source: issue #3709, existing SD-REG-07, existing SD-LIN-01
"""
DESIGN = {"modules": [{"name": "Loading", "paths": ["ingestion", "ops/checks", "portal/app/src/a.ts"]}]}
FILES = {
    f"{FOLDER}/01_SRS.md": SRS,
    f"{FOLDER}/design.json": json.dumps(DESIGN),
    f"{FOLDER}/03_BACKLOG.json": json.dumps({"tickets": []}),
    "ingestion/refused.py": "KEEP = True\n",
    "docs/landing.md": "# Landing\n",
}
WORK = {"ingestion/refused.py": "KEEP = False\n"}
ASKED = "LOA-06 unchanged or changed?"


def write(root: Path, files: dict[str, str]) -> None:
    """Writes files into a folder."""
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


def git(root: Path, *command: str) -> None:
    """A command of Git in a folder."""
    name = ["-c", "user.name=proof", "-c", "user.email=proof@example.org"]
    subprocess.run(["git", *name, *command], cwd=root, check=True, capture_output=True)


def started(root: Path, function: str, event: dict[str, Any] | None = None) -> tuple[Any, str]:
    """The answer of a step and the summary it wrote, for this folder."""
    module = importlib.import_module("ops.checks.spec_true")
    (root / "EVENT").write_text(json.dumps(event or {}))
    summary, printed = root / "SUMMARY", io.StringIO()
    names = {"GITHUB_EVENT_PATH": str(root / "EVENT"), "GITHUB_STEP_SUMMARY": str(summary), "BASE_REF": "main"}
    github = GitHub()
    for number, text in {
        12: "The file is set aside.\n\n## Requirements\n- LOA-06\n",
        13: "Uses UTF-8, WCAG-22.",
    }.items():
        github.answers[f"GET {HOME}/issues/{number}"] = {"number": number, "state": "open", "body": text}
    with (
        github,
        mock.patch.object(module, "ROOT", root),
        mock.patch.dict(os.environ, names),
        redirect_stdout(printed),
        redirect_stderr(printed),
    ):
        code = getattr(module, function)()
    text = summary.read_text(encoding="utf-8") if summary.exists() else ""
    if any(line and line not in printed.getvalue() for line in text.splitlines()):
        text += "\nnot printed"
    return code, text.strip()


def pull_request(body: str, change: dict[str, str], branch: str = "fix/12-refused") -> str:
    """The answer to a pull request that makes this change."""
    with tempfile.TemporaryDirectory() as home:
        root = Path(home)
        write(root, FILES)
        git(root, "init", "-q", "-b", "work")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "main")
        git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        write(root, change)
        git(root, "add", "-A")
        git(root, "commit", "-qm", "change")
        event = {"pull_request": {"number": 40, "body": body, "head": {"ref": branch}, "user": {"login": "somebody"}}}
        code, text = started(root, "pull_request", event)
    if not code:
        return "passes" if "refused" not in text else f"passes with {text}"
    return text


def asked(body: str = "Closes #12", change: dict[str, str] | None = None, branch: str = "fix/12-refused") -> str:
    """The same, up to the question mark or the end of the first sentence."""
    text = pull_request(body, WORK if change is None else change, branch)
    return text.partition("?")[0] + "?" if "?" in text else text


def changed(entry: str) -> dict[str, str]:
    """The program and the entry of the requirement change together."""
    return {**WORK, f"{FOLDER}/01_SRS.md": SRS.replace(ENTRY, entry)}


def week(files: dict[str, str]) -> list[str]:
    """The lines of the weekly list, for the small repository with these files too."""
    with tempfile.TemporaryDirectory() as home:
        root = Path(home)
        write(root, {**FILES, **files})
        git(root, "init", "-q")
        git(root, "add", "-A")
        code, text = started(root, "week")
    return [line for line in text.splitlines() if line] + ([f"answers {code}"] if code else [])


def ticket(proof: str) -> str:
    """A backlog with one issue for REG-04 whose proof is this file."""
    one = {
        "ticket_id": "SRC-001",
        "requirements": ["REG-04"],
        "target_files": ["ops/x.py", proof],
        "new_files": [proof],
    }
    return json.dumps({"releases": [{"tickets": [one]}]})
