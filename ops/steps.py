"""Steps of all parts: discovery, validation, and execution."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any, NamedTuple

import yaml

ROOT = Path(__file__).resolve().parents[1]


class Step(NamedTuple):
    """A step with its run target, file, and conditions."""

    name: str
    run: str
    file: str
    after: str = ""
    when: str = ""
    at: str = ""


def steps(root: Path | None = None) -> dict[str, Step]:
    """Every step by name; files in the order of their paths, steps in the order of the file."""
    base = root or ROOT
    result: dict[str, Step] = {}
    for file_path in _step_files(base):
        content = yaml.safe_load(file_path.read_text(encoding="utf-8")) or {}
        rel_path = str(file_path.relative_to(base))
        step_dict = content.get("steps") if isinstance(content, dict) else None
        if not isinstance(step_dict, dict):
            step_dict = content if isinstance(content, dict) else {}
        for name, val in step_dict.items():
            if isinstance(name, str):
                result[name] = _parse_step(name, val, rel_path)
    return result


def _step_files(base: Path) -> list[Path]:
    """Every steps file in the repository."""
    files: list[Path] = []
    wh = base / "warehouse" / "warehouse.yaml"
    if wh.exists():
        files.append(wh)
    for path in sorted(base.rglob("steps.yaml")):
        posix = path.as_posix()
        if "ops/proof" in posix or any(part.startswith(".") for part in path.parts):
            continue
        if path not in files:
            files.append(path)
    return sorted(files)


def _parse_step(name: str, val: Any, file_path: str) -> Step:
    """Parse step definition."""
    if isinstance(val, str):
        return Step(name=name, run=val, file=file_path)
    if isinstance(val, dict):
        run_val = val.get("run")
        run_str = str(run_val) if isinstance(run_val, str) else ""
        after_val = val.get("after")
        after_str = str(after_val) if isinstance(after_val, str) else ""
        when_val = val.get("when")
        when_str = str(when_val) if isinstance(when_val, str) else ""
        at_val = val.get("at")
        at_str = str(at_val) if isinstance(at_val, str) else ""
        return Step(name=name, run=run_str, file=file_path, after=after_str, when=when_str, at=at_str)
    return Step(name=name, run="", file=file_path)


def faults(root: Path | None = None) -> list[str]:
    """What the configuration check refuses."""
    base = root or ROOT
    problems: list[str] = []
    seen: dict[str, str] = {}
    for file_path in _step_files(base):
        content = yaml.safe_load(file_path.read_text(encoding="utf-8")) or {}
        rel_path = str(file_path.relative_to(base))
        step_dict = content.get("steps") if isinstance(content, dict) else None
        if not isinstance(step_dict, dict):
            step_dict = content if isinstance(content, dict) else {}
        problems.extend(_file_faults(step_dict, rel_path, seen))
    return problems


def _file_faults(step_dict: dict[str, Any], rel_path: str, seen: dict[str, str]) -> list[str]:
    """Faults in one step file."""
    problems: list[str] = []
    for name, val in step_dict.items():
        if isinstance(name, str):
            problems.extend(_step_faults(name, val, rel_path, seen))
    return problems


def _step_faults(name: str, val: Any, rel_path: str, seen: dict[str, str]) -> list[str]:
    """Faults for one step."""
    problems: list[str] = []
    if not isinstance(name, str):
        return problems
    if name in seen:
        problems.append(f"{name} twice: {seen[name]} and {rel_path}")
    else:
        seen[name] = rel_path
    run_str = val if isinstance(val, str) else (val.get("run") if isinstance(val, dict) else "")
    if isinstance(run_str, str) and ":" in run_str:
        problems.extend(_import_faults(name, run_str))
    return problems


def _import_faults(name: str, run_str: str) -> list[str]:
    """Faults in importing module or function."""
    if not isinstance(run_str, str) or ":" not in run_str:
        return []
    mod_name, func_name = run_str.split(":", 1)
    try:
        mod = importlib.import_module(mod_name)
    except ModuleNotFoundError as error:
        if error.name == mod_name or mod_name.startswith(error.name):
            return [f"{name}: no module {mod_name}"]
        raise
    else:
        if not hasattr(mod, func_name):
            return [f"{name}: {mod_name} has no function {func_name}"]
    return []


def start(name: str, root: Path | None = None) -> int:
    """Runs the step and, when it ended well, follow."""
    base = root or ROOT
    all_steps = steps(base)
    step = all_steps.get(name)
    if step is not None and isinstance(step.run, str) and step.run:
        code = _run_step(step)
        if code == 0:
            return follow(name, base) or 0
        return code
    return 0


def follow(name: str, root: Path | None = None) -> int:
    """Runs every step with after: name, in their order."""
    base = root or ROOT
    all_steps = steps(base)
    first_non_zero = 0
    for step in all_steps.values():
        if isinstance(step.after, str) and step.after == name:
            code = start(step.name, base)
            if code != 0 and first_non_zero == 0:
                first_non_zero = code
    return first_non_zero


def _run_step(step: Step) -> int:
    """Run a single Step object."""
    if not isinstance(step.run, str) or not step.run or ":" not in step.run:
        return 0
    mod_name, func_name = step.run.split(":", 1)
    try:
        mod = importlib.import_module(mod_name)
        func = getattr(mod, func_name)
        res = func()
        return int(res) if isinstance(res, int) else 0
    except (ModuleNotFoundError, AttributeError, RuntimeError, ValueError, OSError, SystemExit) as fault:
        if isinstance(fault, SystemExit):
            return int(fault.code) if isinstance(fault.code, int) else (1 if fault.code else 0)
        raise
