"""The list of licences that the portal gives out at /licences.txt (ACCESS-014).

ops/access/licences.yaml, written by people:
    allowed: [MIT, ISC, ...]
    not_shipped: ["@tailwindcss/vite", ...]          packages of "dependencies" that only build
    stated: {json-bignum 0.0.3: {licence: MIT, address: "https://..."}}    by "<name> <version>"
    others: [{name: Duck-UI, from: "https://...", terms: MIT}, ...]        parts that are not packages
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
LIST = "portal/app/public/licences.txt"
RULES = "ops/access/licences.yaml"
TOKEN = re.compile(r"\(|\)|[^\s()]+")


def _rules(root: Path) -> dict[str, Any]:
    """The lists that people wrote in ops/access/licences.yaml."""
    with (root / RULES).open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def _json(path: Path) -> dict[str, Any]:
    """The object that a JSON file holds."""
    return json.loads(path.read_text(encoding="utf-8"))


def _name_of(where: str) -> str:
    """The name of the package at the location where, which is the part after the last "node_modules/"."""
    return where.rsplit("node_modules/", 1)[1]


def _find(lock: dict[str, Any], here: str, name: str) -> str | None:
    """The location of name as the package at here sees it, the nearest one first, or None."""
    place = here
    while True:
        found = f"{place}/node_modules/{name}" if place else f"node_modules/{name}"
        if found in lock:
            return found
        if not place:
            return None
        place = place.rsplit("/node_modules/", 1)[0] if "/node_modules/" in place else ""


def _reached(lock: dict[str, Any], names: list[str], skip: set[str]) -> set[str]:
    """The locations of the packages that the field dependencies reach, leaving out those named in skip."""
    seen: set[str] = set()
    todo: list[str | None] = [_find(lock, "", name) for name in names]
    while todo:
        here = todo.pop()
        if here is None or here in seen or _name_of(here) in skip:
            continue
        seen.add(here)
        todo.extend(_find(lock, here, name) for name in lock[here].get("dependencies", {}))
    return seen


def _licence(rules: dict[str, Any], name: str, version: str, entry: dict[str, Any]) -> str:
    """The licence of a package: the one stated in the rules, else the one in the lock, else ""."""
    stated = rules["stated"].get(f"{name} {version}")
    if stated:
        return stated["licence"]
    return entry.get("license", "")


def packages(root: Path) -> list[tuple[str, str, str]]:
    """Name, version and licence of every package that reaches the reader, each pair of name and version once, by name,
    then by version. The licence is the one of ops/access/licences.yaml ("stated") when it stands there, else the field
    "license" of the package in package-lock.json, else "".

    A package is looked for as Node.js does: "node_modules/<name>" inside the package that asks for it, then one folder
    further out, up to the one at the top. One that is in "optionalDependencies" or "peerDependencies" only is not
    followed."""
    rules = _rules(root)
    lock = _json(root / "portal/app/package-lock.json")["packages"]
    names = list(_json(root / "portal/app/package.json")["dependencies"])
    rows: set[tuple[str, str, str]] = set()
    for where in _reached(lock, names, set(rules["not_shipped"])):
        name, entry = _name_of(where), lock[where]
        rows.add((name, entry["version"], _licence(rules, name, entry["version"], entry)))
    return sorted(rows)


def allowed(licence: str, list_: list[str]) -> bool:
    """ "A OR B" when one of them is allowed, "A AND B" when both are; brackets may stand around and inside."""
    value, rest = _or(TOKEN.findall(licence), list_)
    return value and not rest


def _or(tokens: list[str], list_: list[str]) -> tuple[bool, list[str]]:
    """The value of the tokens joined by OR, and the tokens that are left."""
    value, tokens = _and(tokens, list_)
    while tokens[:1] == ["OR"]:
        more, tokens = _and(tokens[1:], list_)
        value = value or more
    return value, tokens


def _and(tokens: list[str], list_: list[str]) -> tuple[bool, list[str]]:
    """The value of the tokens joined by AND, and the tokens that are left."""
    value, tokens = _atom(tokens, list_)
    while tokens[:1] == ["AND"]:
        more, tokens = _atom(tokens[1:], list_)
        value = value and more
    return value, tokens


def _atom(tokens: list[str], list_: list[str]) -> tuple[bool, list[str]]:
    """The value of one licence or of a bracket, and the tokens that are left."""
    if not tokens:
        return False, []
    if tokens[0] != "(":
        return tokens[0] in list_, tokens[1:]
    value, rest = _or(tokens[1:], list_)
    if rest[:1] != [")"]:
        return False, rest
    return value, rest[1:]


def faults(root: Path) -> list[str]:
    """The licences that are missing or not allowed, one text per package, in the order of the list."""
    rules = _rules(root)
    problems: list[str] = []
    for name, version, licence in packages(root):
        if not licence:
            problems.append(f"{name} {version}: no licence is named")
        elif not allowed(licence, rules["allowed"]):
            problems.append(f"{name} {version}: licence {licence} is not allowed")
    return problems


def text(root: Path) -> str:
    """The whole list as licences.txt holds it: one line "<name> <version> <licence>" per package, then the other
    parts."""
    lines = [f"{name} {version} {licence}" for name, version, licence in packages(root)]
    lines.append("")
    lines.append("Other parts:")
    lines.extend(f"{one['name']}, from {one['from']}, terms {one['terms']}" for one in _rules(root)["others"])
    return "\n".join(lines) + "\n"


def main() -> int:
    """`python -m ops.access.licences`: writes the list; 1, and nothing written, when a licence does not pass."""
    parser = argparse.ArgumentParser(description="Writes portal/app/public/licences.txt.")
    parser.parse_args()
    problems = faults(ROOT)
    if problems:
        for problem in problems:
            print(problem)
        return 1
    (ROOT / LIST).write_text(text(ROOT), encoding="utf-8")
    return 0


def check_pull_request(root: Path) -> list[str]:
    """The faults of the licences, and a fault when licences.txt is not what text writes; nothing is written."""
    problems = faults(root)
    path = root / LIST
    if not path.is_file() or path.read_text(encoding="utf-8") != text(root):
        problems.append("licences.txt is not up to date: run python -m ops.access.licences")
    return problems


if __name__ == "__main__":
    raise SystemExit(main())
