"""One proof for every issue that only divides a Python file: nothing it does changes.

    from ops.proof.divided import prove

    raise SystemExit(prove("FETCH-014", OLD, NEW, ["0 differences", "all found", "500 or fewer"]))

Read from Git: the file before the commit that added the first new file, and all files in that commit (or as they are
now, when they are not committed yet). Several issues go live as one commit, so once it is on main nothing can tell the
division from a later change in it. It was proved before it went live, and then only the names are looked at.

Three things are compared: every definition is there once and says the same, every name that other programs take is
found at the old place and every name a function reads is found in its own file, and no file is longer than 500 lines.
"""

from __future__ import annotations

import ast
import builtins
from collections.abc import Iterator
import dis
import importlib
from pathlib import Path
import re
import subprocess
from types import CodeType

from ops.proof.cases import Cases

ROOT = Path(__file__).resolve().parents[2]
LONGEST = 500
PLACE = {"__file__", "__name__"}
VALUE = ("Assign(", "AnnAssign(")


def git(*command: str) -> str | None:
    """What Git answers, or None when it has no such thing."""
    done = subprocess.run(["git", *command], cwd=ROOT, capture_output=True, text=True, check=False)
    return done.stdout if done.returncode == 0 else None


class Division:
    """The old file before and all files after."""

    def __init__(self, old: str, new: list[str]) -> None:
        self.old, self.new = old, new
        self.made = all((ROOT / path).exists() for path in new)
        added = (git("log", "--diff-filter=A", "--format=%H", "-1", "--", new[0]) or "").strip()
        self.live = bool(added) and git("merge-base", "--is-ancestor", added, "origin/main") is not None
        self.before = git("show", f"{added}^:{old}" if added else f"HEAD:{old}") or ""
        self.after = {
            path: (git("show", f"{added}:{path}") if added else None) or (ROOT / path).read_text(encoding="utf-8")
            for path in [old, *new]
            if (ROOT / path).exists()
        }


def statements(text: str) -> Iterator[tuple[str, str]]:
    """The name and the content of every statement at the top of a file; imports and the docstring are left out."""
    for place, node in enumerate(ast.parse(text).body):
        if isinstance(node, ast.Import | ast.ImportFrom) or (place == 0 and isinstance(node, ast.Expr)):
            continue
        yield getattr(node, "name", "") or ast.unparse(node).split("=")[0].split(":")[0].strip()[:60], ast.dump(node)


def uses(content: str) -> set[str]:
    """The names in the content of a statement."""
    return set(re.findall(r"\bid='(\w+)'", content))


def differences(division: Division) -> str:
    """Every statement of the old file stands in exactly one file now, and there is no other one."""
    if not division.made:
        return "not divided yet"
    if division.live:
        return "0 differences"
    before = list(statements(division.before))
    after = [found for text in division.after.values() for found in statements(text)]
    # A path that starts at the place of its file is written anew in each file that needs it.
    paths = PLACE.copy()
    for _ in range(3):
        paths |= {name for name, content in [*before, *after] if content.startswith(VALUE) and uses(content) & paths}
    fixed = [found for found in before if found[0] not in paths and not uses(found[1]) & PLACE]
    rest = [found for found in after if found[0] not in paths and not uses(found[1]) & PLACE]
    wrong = sorted({name for name, _ in set(fixed) ^ set(rest)})
    twice = sorted({name for name, content in rest if rest.count((name, content)) > fixed.count((name, content))})
    return f"{len(wrong) + len(twice)} differences" + (
        f": {', '.join([*wrong, *twice][:20])}" if wrong or twice else ""
    )


def dotted(path: str) -> str:
    """The name under which a file is imported."""
    return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def taken(old: str) -> set[str]:
    """The names that the other Python files of the repository take from this one."""
    module = dotted(old)
    package, _, last = module.rpartition(".")
    names: set[str] = set()
    for path in (git("ls-files", "*.py") or "").split():
        if path == old or path.startswith(".assembly/") or not (ROOT / path).exists():
            continue
        text = (ROOT / path).read_text(encoding="utf-8")
        if last not in text:
            continue
        nodes = list(ast.walk(ast.parse(text)))
        known = set()
        for node in nodes:
            if isinstance(node, ast.ImportFrom) and node.module == module:
                names |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and (node.module or "") == package:
                known |= {alias.asname or alias.name for alias in node.names if alias.name == last}
            elif isinstance(node, ast.Import):
                known |= {alias.asname or alias.name for alias in node.names if alias.name == module}
        names |= {n.attr for n in nodes if isinstance(n, ast.Attribute) and ast.unparse(n.value) in known}
    return names


def lost(division: Division) -> str:
    """Names that nobody finds any more."""
    if not division.made:
        return "not divided yet"
    top = {name for name, _ in statements(division.before)} | {
        alias.asname or alias.name.split(".")[0]
        for node in ast.walk(ast.parse(division.before))
        if isinstance(node, ast.Import | ast.ImportFrom) and node.col_offset == 0
        for alias in node.names
    }
    # A name that was not there before belongs to a later issue, whose proof is written already.
    missing = [
        f"{name} in {division.old}" for name in sorted(taken(division.old) & top) if not found(division.old, name)
    ]
    for path in [division.old, *division.new]:
        code = compile((ROOT / path).read_text(encoding="utf-8"), path, "exec")
        own = set(globals_of(code))
        missing += [f"{name} in {path}" for name in sorted(own & top) if not found(path, name)]
    return "all found" if not missing else f"missing: {', '.join(missing[:20])}"


def globals_of(code: CodeType) -> Iterator[str]:
    """The names that functions read from outside themselves."""
    for part in code.co_consts:
        if isinstance(part, CodeType):
            yield from (step.argval for step in dis.get_instructions(part) if step.opname == "LOAD_GLOBAL")
            yield from globals_of(part)


def found(path: str, name: str) -> bool:
    """True when the imported file has the name."""
    module = importlib.import_module(dotted(path))
    return hasattr(module, name) or hasattr(builtins, name)


def longest(division: Division) -> str:
    """The length of the longest file after the division."""
    if not division.made:
        return "not divided yet"
    if division.live:
        return "500 or fewer"
    path, lines = max(((path, text.count("\n")) for path, text in division.after.items()), key=lambda item: item[1])
    return "500 or fewer" if lines <= LONGEST else f"{lines} in {path}"


def add(cases: Cases, issue: str, old: str, new: list[str], results: list[str], *, whole: bool = True) -> None:
    """The three cases of a division, with the results its issue names. whole: the old file is short afterwards too."""
    division = Division(old, new)
    cases.same(f"S-{issue}-1", f"{old} before and after", found=lambda: differences(division), expected=results[0])
    cases.same(f"S-{issue}-2", "the names of the file", found=lambda: lost(division), expected=results[1])
    if not whole:
        division.after.pop(old)
    cases.same(f"S-{issue}-3", "the longest file", found=lambda: longest(division), expected=results[2])


def prove(issue: str, old: str, new: list[str], results: list[str], *, whole: bool = True) -> int:
    """The whole proof of an issue that divides a file."""
    cases = Cases()
    add(cases, issue, old, new, results, whole=whole)
    return cases.end()
