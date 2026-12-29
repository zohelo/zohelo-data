"""Starts the steps with "when: a pull request" of all steps.yaml files (OPER-017)."""

from __future__ import annotations

import importlib
import os
from typing import Any

from ops.steps import steps


def _run_step(step_name: str, step_obj: Any, summaries: list[str]) -> int:
    """Runs a single pull request step and updates summaries and exit code."""
    run_str = getattr(step_obj, "run", "")
    if not isinstance(run_str, str) or ":" not in run_str:
        return 0
    mod_name, func_name = run_str.split(":", 1)
    try:
        module = importlib.import_module(mod_name)
        func = getattr(module, func_name)
        result = func()
    except (OSError, ValueError, TypeError, AttributeError):
        return 1

    if isinstance(result, int):
        if result != 0:
            return 1
    elif isinstance(result, str) and result:
        summaries.append(f"{step_name}: {result}")
    return 0


def main() -> int:
    """Runs every step with when: a pull request."""
    all_steps = steps()
    exit_code = 0
    summaries: list[str] = []

    for step_name, step_obj in all_steps.items():
        if getattr(step_obj, "when", "") == "a pull request":
            code = _run_step(step_name, step_obj, summaries)
            if code != 0:
                exit_code = 1

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if isinstance(summary_path, str) and summary_path and summaries:
        try:
            with open(summary_path, "a", encoding="utf-8") as summary_file:
                summary_file.write("\n".join(summaries) + "\n")
        except OSError:
            pass

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
