"""What the checks of ACCESS-014 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
import tempfile
from typing import Any

import yaml

from ops.proof.cases import ROOT

RULES = {
    "allowed": ["MIT", "ISC", "Apache-2.0", "Zlib"],
    "not_shipped": ["builder"],
    "stated": {"old-words 1.0.0": {"licence": "MIT", "address": "https://example.org/old-words"}},
    "others": [{"name": "Duck-UI", "from": "https://example.org/duck", "terms": "MIT"}],
}
SHOWN = {"react": "19.3.1", "builder": "7.0.0"}
LOCK = {
    "react": {"version": "19.3.1", "license": "MIT", "dependencies": {"loop": "^2.0.0", "deep": "^1.0.0"}},
    "loop": {"version": "2.0.0", "license": "ISC"},
    "deep": {"version": "1.0.0", "license": "Apache-2.0", "dependencies": {"loop": "^1.0.0", "react": "*"}},
    "deep/node_modules/loop": {"version": "1.5.0", "license": "ISC"},
    "builder": {"version": "7.0.0", "license": "GPL-3.0-only", "dependencies": {"tool": "1"}},
    "tool": {"version": "1.0.0"},
    "tester": {"version": "3.0.0", "license": "GPL-3.0-only", "dev": True},
}


def module() -> Any:
    """The program."""
    return importlib.import_module("ops.access.licences")


def product(more: dict[str, Any] | None = None, listed: bool = True) -> tuple[Path, tempfile.TemporaryDirectory[str]]:
    """A small product: react, and the packages `more`, which it asks for too."""
    held = tempfile.TemporaryDirectory()
    root = Path(held.name)
    for folder in ("portal/app/public", "ops/access"):
        (root / folder).mkdir(parents=True)
    wanted = {**SHOWN, **{name: "*" for name in more or {}}}
    lock = {
        "": {"dependencies": wanted},
        **{f"node_modules/{name}": one for name, one in {**LOCK, **(more or {})}.items()},
    }
    own = {"dependencies": wanted, "devDependencies": {"tester": "3"}}
    (root / "portal/app/package.json").write_text(json.dumps(own))
    (root / "portal/app/package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": lock}))
    (root / "ops/access/licences.yaml").write_text(yaml.safe_dump(RULES))
    if listed:
        (root / module().LIST).write_text(module().text(root), encoding="utf-8")
    return root, held


def found(**one: Any) -> list[str]:
    """The faults of the check for one more package, of this name and these fields."""
    name = one.pop("name")
    root, held = product({name: one})
    with held:
        return list(module().check_pull_request(root))


def walked() -> list[str]:
    """The packages of the small product."""
    root, held = product(listed=False)
    with held:
        return [" ".join(one) for one in module().packages(root)]


def today(*names: str) -> str:
    """Of these packages, the ones that the list of the repository names with a licence."""
    lines = (ROOT / module().LIST).read_text(encoding="utf-8").splitlines()
    by_name = {line.split(" ")[0]: line for line in lines if len(line.split(" ")) >= 3}
    return ", ".join(
        f"{name} {by_name[name].split(' ', 2)[2]}" if name in by_name else f"{name} not listed" for name in names
    )


def not_new() -> list[str]:
    """react was renewed and the list was not."""
    root, held = product()
    with held:
        lock = root / "portal/app/package-lock.json"
        lock.write_text(lock.read_text().replace("19.3.1", "19.3.2"))
        return list(module().check_pull_request(root))


def others() -> str:
    """The parts that are not packages stand in the list too."""
    root, held = product()
    with held:
        text = (root / module().LIST).read_text(encoding="utf-8")
    return "named" if all(word in text for word in ("Duck-UI", "https://example.org/duck")) else text
