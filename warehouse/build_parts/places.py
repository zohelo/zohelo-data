"""Places of the warehouse build where parts can join in (OPER-014)."""

from __future__ import annotations

import importlib
import importlib.util
from pathlib import Path

try:
    import ops.steps as ops_steps
except (ImportError, ModuleNotFoundError):
    _STEPS_PATH = Path(__file__).resolve().parents[2] / "ops" / "steps.py"
    if _STEPS_PATH.exists():
        _spec = importlib.util.spec_from_file_location("ops_steps", _STEPS_PATH)
        if _spec and _spec.loader:
            ops_steps = importlib.util.module_from_spec(_spec)
            _spec.loader.exec_module(ops_steps)
        else:
            ops_steps = None
    else:
        ops_steps = None

PLACES: tuple[str, ...] = ("before_plan", "before_replace", "table_failed", "end")


def functions(place: str, root: Path | None = None) -> dict[str, str]:
    """Name to module:function of everything registered for the place, in the order of the names."""
    if ops_steps is None:
        return {}
    all_steps = ops_steps.steps(root)
    matched: dict[str, str] = {s.name: s.run for s in all_steps.values() if s.at == place}
    return dict(sorted(matched.items()))


def before_plan() -> None:
    """Starts every function of this place without an input."""
    for run in functions("before_plan").values():
        mod_name, _, func_name = run.partition(":")
        mod = importlib.import_module(mod_name)
        getattr(mod, func_name)()


def before_replace(table: str, new: Path, source: list[Path]) -> tuple[bool, str]:
    """Asks every function; each gets the same three things and answers yes, yes: note or no: reason."""
    notes: list[str] = []
    for name, run in functions("before_replace").items():
        try:
            mod_name, _, func_name = run.partition(":")
            mod = importlib.import_module(mod_name)
            func = getattr(mod, func_name)
            ans = func(table, new, source)
        except (AttributeError, ImportError, LookupError, RuntimeError, TypeError, ValueError, OSError) as fault:
            return False, f"{name} failed: {fault}"
        text = str(ans).strip()
        if text.startswith("no"):
            _, _, reason = text.partition(":")
            return False, f"{name}: {reason.strip()}"
        if text.startswith("yes:"):
            _, _, note = text.partition(":")
            note_str = note.strip()
            if note_str:
                notes.append(note_str)
    return True, "; ".join(notes)


def table_failed(table: str, error: str) -> None:
    """Tells every function of this place the name of the table and the text of the error."""
    for name, run in functions("table_failed").items():
        try:
            mod_name, _, func_name = run.partition(":")
            mod = importlib.import_module(mod_name)
            getattr(mod, func_name)(table, error)
        except (AttributeError, ImportError, LookupError, RuntimeError, TypeError, ValueError, OSError) as fault:
            print(f"[warning] table_failed function {name} failed: {fault}")


def end(result: dict[str, str]) -> None:
    """Tells every function of this place how the build ended."""
    for name, run in functions("end").items():
        try:
            mod_name, _, func_name = run.partition(":")
            mod = importlib.import_module(mod_name)
            getattr(mod, func_name)(result)
        except (AttributeError, ImportError, LookupError, RuntimeError, TypeError, ValueError, OSError) as fault:
            print(f"[warning] end function {name} failed: {fault}")
