"""Names of the tables of Gold: no table of Gold is called poc_ (FACTS-007).

The table of a model is named, in this order, by `alias` in the config of its .sql or .py file, by `alias` under
`config:` of the model in a .yml file of its folder, or by the name of its file without the ending. Comments set no
name. check_pull_request reads the models of warehouse/models/gold and warehouse/models/gold_stage under a root and
names each model whose table would begin with poc_, so the prefix stays off the tables of Gold.
"""

from __future__ import annotations

from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parents[2]
GROUPS = {"gold": "warehouse/models/gold", "gold_stage": "warehouse/models/gold_stage"}
PREFIX = "poc_"
CONFIG = re.compile(r"\bconfig\s*\(([^)]*)\)")
ALIAS = re.compile(r"""\balias\s*=\s*["']([^"']+)["']""")


def _without_comments(path: Path, text: str) -> str:
    """The text of a model file without its comments."""
    if path.suffix == ".py":
        return re.sub(r"#[^\n]*", "", text)
    return re.sub(r"--[^\n]*", "", re.sub(r"\{#.*?#\}", "", text, flags=re.DOTALL))


def _file_alias(path: Path) -> str | None:
    """The alias in the config call of the model file, or None when it has none."""
    text = _without_comments(path, path.read_text(encoding="utf-8"))
    for call in CONFIG.findall(text):
        found = ALIAS.search(call)
        if found:
            return found.group(1)
    return None


def _description_aliases(root: Path, folder: str) -> dict[str, str]:
    """The alias under config of each model named in a .yml file of the folder, by the name of the model."""
    aliases: dict[str, str] = {}
    for path in sorted((root / folder).rglob("*.yml")):
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        models = document.get("models") if isinstance(document, dict) else None
        for model in models or []:
            config = model.get("config") if isinstance(model, dict) else None
            alias = config.get("alias") if isinstance(config, dict) else None
            name = model.get("name") if isinstance(model, dict) else None
            if isinstance(name, str) and isinstance(alias, str):
                aliases[name] = alias
    return aliases


def _model_files(root: Path) -> list[tuple[str, Path]]:
    """Each model file of the two groups as (group, path from root), in the order of the paths."""
    found = [
        (group, path.relative_to(root))
        for group, folder in GROUPS.items()
        for path in (root / folder).rglob("*")
        if path.suffix in (".sql", ".py") and path.is_file()
    ]
    return sorted(found, key=lambda item: item[1].as_posix())


def _tables(root: Path) -> list[tuple[str, str, str]]:
    """Each model of the two groups as (path from root, group, table name), in the order of the paths."""
    described = {group: _description_aliases(root, folder) for group, folder in GROUPS.items()}
    tables = []
    for group, path in _model_files(root):
        table = _file_alias(root / path) or described[group].get(path.stem) or path.stem
        tables.append((path.as_posix(), group, table))
    return tables


def check_pull_request(root: Path) -> list[str]:
    """One text per model of Gold whose table would begin with poc_, in the order of the paths."""
    return [
        f"{path}: the table would be called {table}"
        for path, _group, table in _tables(root)
        if table.startswith(PREFIX)
    ]


def main() -> int:
    """Prints the table of each model of the repository and how many tables begin with poc_; 1 when there is one."""
    tables = _tables(ROOT)
    for path, group, table in tables:
        print(f"{path}: table {group}.{table}")
    count = sum(1 for _path, _group, table in tables if table.startswith(PREFIX))
    print(f"{count} tables called {PREFIX}")
    return 1 if count else 0


if __name__ == "__main__":
    raise SystemExit(main())
