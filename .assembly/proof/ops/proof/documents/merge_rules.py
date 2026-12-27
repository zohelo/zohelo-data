"""Scenario check of DOCS-003: only a green change can be merged, and as one commit.

Written by the architect before the code. Settled here for the coder:

- ops/checks/merge_rules.py has `check() -> int`. It asks GitHub with the library `requests` and GITHUB_TOKEN for
  GET /repos/<GITHUB_REPOSITORY>                      allow_merge_commit, allow_rebase_merge, allow_squash_merge
  GET /repos/<GITHUB_REPOSITORY>/rules/branches/main  every rule in force: the ways to merge ("pull_request":
                                                      parameters.allowed_merge_methods) and the checks that are required
                                                      ("required_status_checks": parameters...[].context)
- A way to merge counts as allowed when the repository allows it and every rule "pull_request" does. Without the rights
  of an administrator GitHub leaves the three fields out; then the rules alone say it.
- One line each, and the answer 1 when there is one:
  "switch off: merge commit, rebase (https://github.com/<repository>/settings)"
  "switch on: squash (https://github.com/<repository>/settings)"
  "make required: check, check-portal (https://github.com/<repository>/settings/rules)"
  With nothing to change it prints "good" and answers 0. When GitHub refuses the question it breaks off.
- ops/checks/steps.yaml is new and holds one step: checks.merge_rules, once a week.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import importlib
import io
from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.github import HOME, REPOSITORY, GitHub

PROVES = ["ops/checks/merge_rules.py", "ops/checks/steps.yaml"]
SETTING = f"https://github.com/{REPOSITORY}/settings"
ALL = ("merge", "rebase", "squash")
BOTH = ("check", "check-portal")


def said(
    ways: tuple[str, ...] = ("squash",),
    required: tuple[str, ...] = BOTH,
    rules: tuple[tuple[str, ...], ...] = (ALL,),
    seen: bool = True,
) -> str:
    """What the step prints about a repository, and its answer."""
    names = {"merge": "allow_merge_commit", "rebase": "allow_rebase_merge", "squash": "allow_squash_merge"}
    github = GitHub()
    github.answers[f"GET {HOME}"] = {"full_name": REPOSITORY} | (
        {field: way in ways for way, field in names.items()} if seen else {}
    )
    in_force: list[dict[str, Any]] = [{"type": "deletion"}]
    in_force += [{"type": "pull_request", "parameters": {"allowed_merge_methods": list(rule)}} for rule in rules]
    if required:
        checks = [{"context": name, "integration_id": 15368} for name in required]
        in_force.append({"type": "required_status_checks", "parameters": {"required_status_checks": checks}})
    github.answers[f"GET {HOME}/rules/branches/main"] = in_force
    printed = io.StringIO()
    with github, redirect_stdout(printed), redirect_stderr(printed):
        code = importlib.import_module("ops.checks.merge_rules").check()
    lines = [line for line in printed.getvalue().splitlines() if line.strip()]
    return " | ".join([*lines, f"ends {code}"])


def refused() -> str:
    """GitHub does not answer the question: this may not look like a good end."""
    github = GitHub()
    github.answers[f"GET {HOME}"] = 403
    module = importlib.import_module("ops.checks.merge_rules")
    try:
        with github, redirect_stdout(io.StringIO()):
            code = module.check()
    except Exception as fault:
        return "breaks off" if "403" in str(fault) else f"breaks off without the status: {fault}"
    return f"ends {code}"


def step() -> str:
    """The step in its file."""
    line = yaml.safe_load(Path("ops/checks/steps.yaml").read_text())["checks.merge_rules"]
    return f"{line['run']}, {line['when']}"


def main() -> int:
    """All scenarios of DOCS-003."""
    cases = Cases()
    first = "S-DOCS-003-1"
    cases.same(
        first,
        "merge, rebase, squash allowed",
        found=lambda: f'"{said(ALL).split(" (")[0]}"',
        expected='"switch off: merge commit, rebase"',
    )
    cases.same(
        first,
        "the same with the address of the setting",
        found=lambda: said(ALL),
        expected=f"switch off: merge commit, rebase ({SETTING}) | ends 1",
    )
    cases.same(
        first, "only rebase too much", found=lambda: said(ALL[1:]), expected=f"switch off: rebase ({SETTING}) | ends 1"
    )
    cases.same(
        first,
        "one of two rules forbids the merge commit",
        found=lambda: said(ALL, rules=(ALL, ("squash", "rebase"))),
        expected=f"switch off: rebase ({SETTING}) | ends 1",
    )
    cases.same(first, "a rule forbids both", found=lambda: said(ALL, rules=(("squash",),)), expected="good | ends 0")
    cases.same(
        first,
        "squash is off",
        found=lambda: said(("merge",)),
        expected=f"switch off: merge commit ({SETTING}) | switch on: squash ({SETTING}) | ends 1",
    )
    cases.same(
        first,
        "the fields are left out",
        found=lambda: said(seen=False),
        expected=f"switch off: merge commit, rebase ({SETTING}) | ends 1",
    )
    cases.same(first, "GitHub refuses the question", found=refused, expected="breaks off")
    cases.same(first, "once a week", found=step, expected="ops.checks.merge_rules:check, weekly")
    second = "S-DOCS-003-2"
    cases.same(second, "both required", found=said, expected="good | ends 0")
    cases.same(
        second,
        "one more is required",
        found=lambda: said(required=(*BOTH, "Cloudflare Pages")),
        expected="good | ends 0",
    )
    cases.same(
        second,
        "only one required",
        found=lambda: said(required=("check",)),
        expected=f"make required: check-portal ({SETTING}/rules) | ends 1",
    )
    cases.same(
        second,
        "none required",
        found=lambda: said(required=()),
        expected=f"make required: check, check-portal ({SETTING}/rules) | ends 1",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
