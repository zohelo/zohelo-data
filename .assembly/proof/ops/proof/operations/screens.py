"""Scenario check of OPER-016: screens are proven in the check.

Written by the architect before the code. How a proof of a screen is found and started is described in
.assembly/agreed/ops/proof_run.md. Settled here for the coder:

- ops/proof/run.py prints "proofs of screens: 1 needed" on a line of its own, also for 0. It names a fault as before,
  for a proof in three engines with the engine: "check red: browsers.mjs (firefox), <case>".
- dev.yml: the step that runs the proofs sets PROOF_PICTURES; a later step with `if: failure()` stores that folder with
  actions/upload-artifact and does not mind an empty one. Node.js is set up before. No step of the job `check` installs
  packages of the portal or a browser on its own: portal/app/proof/browser.mjs does it when a proof asks for one.
- deploy-portal.yml: after the step "Deploy", for the branch main only, a step runs `python -m ops.runs.due "after a
  deploy"` (OPER-015) with the keys of the storage and GITHUB_TOKEN. When it fails, `python -m ops.notify_failure` runs
  with RUN_SOURCE "ops" and RUN_NAME "after a deploy", and `issues: write`. Both may stand in a job of their own that
  needs the job `deploy`.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import re
import tempfile
from typing import Any
from unittest import mock

import yaml

from ops.proof import run
from ops.proof.cases import Cases

PROVES = ["ops/proof/run.py", ".github/workflows/dev.yml", ".github/workflows/deploy-portal.yml"]
FOLDER = Path(".github/workflows")
SCREEN = """// A made-up proof of a screen. {words}
import {{ appendFileSync, writeFileSync }} from "node:fs";
import {{ join }} from "node:path";
const PROVES = ["portal/app/src/pages/{page}.tsx"];
appendFileSync("STARTED", `{name} ${{process.env.PROOF_ENGINE}}\\n`);
const red = {red}.includes(process.env.PROOF_ENGINE);
if (red) writeFileSync(join(process.env.PROOF_PICTURES, "{name}.png"), "a picture");
console.log(red ? "FAILED S-1 the frame" : "ok S-1 the frame");
process.exitCode = red ? 1 : 0;
"""
OTHER = """PROVES = ["docs/*"]
open("STARTED", "a").write("other.py\\n")
"""


def screen(name: str, page: str, *, words: str = "", red: tuple[str, ...] = ()) -> str:
    """The text of a made-up proof."""
    return SCREEN.format(name=name, page=page, words=words, red=list(red))


def check(*changed: str, red: tuple[str, ...] = ()) -> str:
    """What the check starts for a change, how it ends and what it leaves."""
    files = {
        "portal/app/proof/browser.mjs": "export const nothing = 0;\n",
        "portal/app/proof/portal/frame.mjs": screen("frame.mjs", "Health", red=red),
        "portal/app/proof/portal/browsers.mjs": screen("browsers.mjs", "All", words="\n// engines: all", red=red),
        "ops/proof/words/other.py": OTHER,
    }
    printed = io.StringIO()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        pictures = root / "pictures"
        pictures.mkdir()
        with (
            mock.patch.dict(os.environ, {"PROOF_PICTURES": str(pictures)}),
            redirect_stdout(printed),
            redirect_stderr(printed),
        ):
            code = run.main(["--root", folder, "--changed", *changed])
        started = (root / "STARTED").read_text().splitlines() if (root / "STARTED").exists() else []
        stored = sorted(path.stem for path in pictures.iterdir())
    text = printed.getvalue()
    count = re.search(r"^proofs of screens: (\d+) needed$", text, re.MULTILINE)
    faults = re.findall(r"^check red: (.*)$", text, re.MULTILINE)
    parts = [", ".join(started) or "nothing started", f"{count.group(1) if count else '?'} proofs of screens"]
    if faults:
        parts.append(f"red, picture stored: {', '.join(stored)}" if stored else "red, no picture")
        parts += faults
    return "; ".join([*parts, f"ends {code}"])


def three() -> str:
    """The engines in which a proof with "engines: all" runs."""
    said = check("portal/app/src/pages/All.tsx")
    return ", ".join(re.findall(r"browsers\.mjs (\w+)", said.split(";")[0])) + "; " + said.split("; ", 1)[1]


def steps(name: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Every step of a workflow with its job, jobs in the order of the file."""
    jobs = yaml.safe_load((FOLDER / name).read_text())["jobs"]
    return [(job, step) for job in jobs.values() for step in job.get("steps", [])]


def in_dev() -> str:
    """The step of dev.yml that runs the proofs, and what stores the pictures."""
    job = yaml.safe_load((FOLDER / "dev.yml").read_text())["jobs"]["check"]["steps"]
    at = next(i for i, step in enumerate(job) if "ops.proof.run" in step.get("run", ""))
    folder = {**job[at].get("env", {})}.get("PROOF_PICTURES", "none")
    kept = [step for step in job[at + 1 :] if "actions/upload-artifact@" in step.get("uses", "")]
    stored = [step for step in kept if "failure()" in str(step.get("if")) and folder in str(step["with"]["path"])]
    quiet = all(step["with"].get("if-no-files-found") == "ignore" for step in stored)
    node = any("actions/setup-node@" in step.get("uses", "") and "if" not in step for step in job[:at])
    own = [
        step for step in job if "playwright install" in str(step) or ("npm ci" in str(step) and "portal" in str(step))
    ]
    return f"{len(stored)} step stores the folder, {quiet}; Node.js {node}; {len(own)} browsers installed without need"


def after_deploy() -> str:
    """The step after a deploy and what tells its failure."""
    whole = yaml.safe_load((FOLDER / "deploy-portal.yml").read_text())
    every = [(name, step) for name, job in whole["jobs"].items() for step in job.get("steps", [])]
    text = [step.get("run", "") for _, step in every]
    deploy = next(i for i, run_ in enumerate(text) if "wrangler" in run_ and "pages deploy" in run_)
    due = [i for i, run_ in enumerate(text) if re.search(r"python -m ops\.runs\.due [\"']after a deploy[\"']", run_)]
    if len(due) != 1:
        return f"{len(due)} steps"
    name, step = every[due[0]]
    job = whole["jobs"][name]
    after = due[0] > deploy and (name == every[deploy][0] or every[deploy][0] in str(job.get("needs")))
    main_only = "main" in f"{job.get('if', '')} {step.get('if', '')}"
    keys = {**whole.get("env", {}), **job.get("env", {}), **step.get("env", {})}
    needed = {"STORAGE_WRITE_ACCESS_KEY", "STORAGE_WRITE_SECRET_KEY", "STORAGE_ENDPOINT_URL", "GITHUB_TOKEN"}
    lost = sorted(needed - set(keys))
    return (
        f"run once{'' if after else ' before the deploy'}{'' if main_only else ', for every branch'}, lost keys {lost}"
    )


def alert() -> str:
    """What opens the alert when a step after a deploy fails."""
    whole = yaml.safe_load((FOLDER / "deploy-portal.yml").read_text())
    for job, step in steps("deploy-portal.yml"):
        if "ops.notify_failure" not in step.get("run", ""):
            continue
        names = {**whole.get("env", {}), **job.get("env", {}), **step.get("env", {})}
        when = "after a failure" if "failure()" in f"{job.get('if', '')} {step.get('if', '')}" else "always"
        may = job.get("permissions", {}).get("issues")
        return f"{when}, issues {may}, {names.get('RUN_SOURCE')} {names.get('RUN_NAME')}, {'GITHUB_TOKEN' in names}"
    return "no alert"


def main() -> int:
    """All scenarios of OPER-016."""
    cases = Cases()
    health = "portal/app/src/pages/Health.tsx"
    cases.same(
        "S-OPER-016-1",
        "the health page changed",
        found=lambda: check(health),
        expected="frame.mjs chromium; 1 proofs of screens; ends 0",
    )
    cases.same(
        "S-OPER-016-1",
        "frame.mjs fails",
        found=lambda: check(health, red=("chromium",)),
        expected="frame.mjs chromium; 1 proofs of screens; red, picture stored: frame.mjs; "
        "frame.mjs, the frame; ends 1",
    )
    cases.same(
        "S-OPER-016-1",
        "a proof itself changed",
        found=lambda: check("portal/app/proof/portal/frame.mjs"),
        expected="frame.mjs chromium; 1 proofs of screens; ends 0",
    )
    cases.same(
        "S-OPER-016-1",
        "their helper changed",
        found=lambda: check("portal/app/proof/browser.mjs"),
        expected="browsers.mjs chromium, browsers.mjs firefox, browsers.mjs webkit, frame.mjs chromium; "
        "2 proofs of screens; ends 0",
    )
    cases.same(
        "S-OPER-016-1",
        "in dev.yml",
        found=in_dev,
        expected="1 step stores the folder, True; Node.js True; 0 browsers installed without need",
    )
    cases.same(
        "S-OPER-016-2",
        "browsers.mjs",
        found=three,
        expected="chromium, firefox, webkit; 1 proofs of screens; ends 0",
    )
    cases.same(
        "S-OPER-016-2",
        "red in one of them",
        found=lambda: check("portal/app/src/pages/All.tsx", red=("firefox",)),
        expected="browsers.mjs chromium, browsers.mjs firefox, browsers.mjs webkit; 1 proofs of screens; "
        "red, picture stored: browsers.mjs; browsers.mjs (firefox), the frame; ends 1",
    )
    cases.same(
        "S-OPER-016-3",
        "docs only",
        found=lambda: check("docs/model.md"),
        expected="other.py; 0 proofs of screens; ends 0",
    )
    cases.same("S-OPER-016-4", "access.refusals", found=after_deploy, expected="run once, lost keys []")
    cases.same(
        "S-OPER-016-4",
        "a failure",
        found=alert,
        expected="after a failure, issues write, ops after a deploy, True",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
