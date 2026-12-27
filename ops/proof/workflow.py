"""What a step of a workflow really starts: its commands run in a shell, with a stand-in for every program.

    from ops.proof.workflow import job, starts, steps

    [step] = steps("dev.yml", "ops.runs.linked_issue")
    starts(step)                        ["python -m ops.runs.linked_issue"]

The words of the step are run as they stand in the file, in the folder of the repository. So a step that asks for a file
("[ -f ops/runs/due.py ]") answers as it would on GitHub today. python, npx, npm, gh and curl start nothing; what they
were asked for is the answer. The installation of packages is left out. An expression ("${{ ... }}") is not worked out:
give the variables of the step as `variables`.
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
PROGRAMS = ("python", "python3", "npx", "npm", "gh", "curl", "sudo")


def workflow(name: str) -> dict[Any, Any]:
    """A workflow of the repository. Its "on" is read as True by the library."""
    return dict(yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")))


def steps(name: str, words: str) -> list[dict[str, Any]]:
    """Every step of a workflow whose commands hold these words, with its job under the name "job"."""
    return [
        {**step, "job": {"name": called, **job}}
        for called, job in workflow(name)["jobs"].items()
        for step in job.get("steps", [])
        if words in str(step.get("run", ""))
    ]


def run(step: dict[str, Any], **variables: str) -> tuple[int, list[str], dict[str, str]]:
    """The end of the step, the commands it started and its outputs."""
    with tempfile.TemporaryDirectory() as folder:
        started, output = Path(folder) / "started", Path(folder) / "output"
        output.touch()
        for name in PROGRAMS:
            program = Path(folder) / name
            program.write_text(f'#!/bin/bash\necho "{name} $*" >> "{started}"\n')
            program.chmod(0o755)
        surroundings = {
            "PATH": f"{folder}:{os.environ['PATH']}",
            "HOME": folder,
            "RUNNER_TEMP": folder,
            "GITHUB_OUTPUT": str(output),
            "GITHUB_ENV": f"{folder}/env",
            "GITHUB_STEP_SUMMARY": f"{folder}/summary",
        }
        ended = subprocess.run(
            ["bash", "-e", "-c", step["run"]],
            cwd=ROOT,
            env={**surroundings, **variables},
            capture_output=True,
            check=False,
            timeout=60,
        )
        commands = started.read_text().splitlines() if started.exists() else []
        given = dict(line.split("=", 1) for line in output.read_text().splitlines())
    return ended.returncode, [line for line in commands if " -m pip " not in line], given


def starts(step: dict[str, Any], **variables: str) -> list[str]:
    """The commands that the step started."""
    return run(step, **variables)[1]
