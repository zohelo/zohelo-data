"""Scenario check of OPER-032: a new Gold table brings its own settings.

Written by the architect before the code. Where the limit of rows stands is described in
.assembly/agreed/warehouse/declared.py. The check that has to pass is the pair `full_rebuild` and `gold_list` of
ops/checks/gold.py. A name that a settings file still holds counts only when dbt builds the table or another program
writes it (gold.coverage, gold.observations_rejected and the tables per block of a source with a build stage); the same
goes for a limit whose model is gone. Tables that a source or warehouse.yaml lists today stay in the order of today.
A limit that stands both beside the model and in a settings file is refused as declared twice.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import re
import shutil
import tempfile
from unittest import mock

import yaml

from ops.proof.cases import Cases

PROVES = ["warehouse/declared.py", "ops/checks/gold.py"]
ROOT = Path(__file__).resolve().parents[3]
GOLD = "warehouse/models/gold"
VOTES = "warehouse/models/gold/senate_votes.sql"
SENATE = "ingestion/sources/senat.yaml"
SQL = "select 1 as activity_code\n"


@contextmanager
def copy() -> Iterator[Path]:
    """The program files of the warehouse in a folder of their own, read by the programs instead of the repository."""
    from ops.checks import gold
    from warehouse import declared

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for part in ("warehouse/models", "warehouse/seeds", "warehouse/entity", "ingestion/sources"):
            shutil.copytree(ROOT / part, root / part)
        for part in ("warehouse/warehouse.yaml", "warehouse/dbt_project.yml"):
            shutil.copy(ROOT / part, root / part)
        places = {"ROOT": root, "PLATFORM": root / "warehouse/warehouse.yaml", "SOURCES": root / "ingestion/sources"}
        with mock.patch.multiple(declared, **places), mock.patch.object(gold, "ROOT", root):
            yield root


def described(limit: str) -> str:
    """The description file of a new model with this line of settings."""
    return f"models:\n  - name: dim_activity\n    {limit}\n    description: Activities.\n"


def refusals(root: Path) -> list[str]:
    """What the check of the repository says."""
    from ops.checks import gold

    files = [path.relative_to(root) for path in sorted(root.rglob("*")) if path.is_file()]
    return gold.full_rebuild(files) + gold.gold_list(files)


def new(files: dict[str, str], name: str = "gold.dim_activity") -> str:
    """The result for a new model given by its files."""
    from warehouse import declared

    with copy() as root:
        for file, text in files.items():
            (root / file).write_text(text)
        found = refusals(root)
        if found:
            short = {
                "has no row ceiling": "no row ceiling",
                "declared twice": "declared twice",
                "needs exc": "above 1M",
            }
            words = [next((short[key] for key in short if key in line), line) for line in found]
            return "refused: " + "; ".join(words)
        limit = declared.full_rebuild().get(Path(next(iter(files))).stem, {}).get("rows")
        return f"{'listed' if name in declared.gold() else 'not listed'}, limit {limit:,}"


def removed(*, settings: bool) -> str:
    """A model that is gone while the settings name it, or without its lines in the settings too."""
    from ops import retire_tables

    with copy() as root:
        (root / VOTES).unlink()
        if settings:
            path = root / SENATE
            path.write_text(path.read_text().replace("gold.senate_votes, ", ""))
        found = [line for line in refusals(root) if "senate_votes" in line]
        with mock.patch.object(retire_tables, "ROOT", root):
            unused = unused_tables()
        return f"{'refused' if found else 'passes'}, listed as {'unused' if 'gold.senate_votes' in unused else 'used'}"


def unused_tables() -> list[str]:
    """The tables of a catalogue with two tables of the Senate that the weekly step names as unused."""
    from ops import retire_tables
    from ops.tracker import classify
    from warehouse import declared

    tables = ("gold.senate_votes", "gold.senate_sitting_days")
    listed, sources = declared.gold(), declared.sources()
    return [name for name in tables if classify(name, sources, listed)[0] in retire_tables.RETIRED]


def lists() -> tuple[set[str], dict[str, int]]:
    """Today's lists, read from the files without the program under proof."""
    folder = ROOT / "ingestion/sources"
    files = [ROOT / "warehouse/warehouse.yaml", *sorted(folder.glob("*.yaml"))]
    settings = [yaml.safe_load(path.read_text()) or {} for path in files]
    names = {name for one in settings for name in one.get("gold") or []}
    limits = {model: entry["rows"] for one in settings for model, entry in (one.get("full_rebuild") or {}).items()}
    for path in (ROOT / "warehouse/models").rglob("*.yml"):
        for model in (yaml.safe_load(path.read_text()) or {}).get("models") or []:
            meta = (model.get("config") or {}).get("meta") or {}
            if "rows_at_most" in meta:
                limits[model["name"]] = meta["rows_at_most"]
    return names & by_others() | by_dbt(), limits


def by_others() -> set[str]:
    """The tables of Gold that other programs write; a settings file may still hold the old name of another one."""
    parts = ["observations", "series", "measures", "geography", "breakdown", "breakdown_slot", "breakdown_member"]
    stages = [path.stem[5:-6] for path in (ROOT / "warehouse/entity").glob("gold_*_build.sql")]
    return {"gold.coverage", "gold.observations_rejected", *(f"gold.{one}_{part}" for one in stages for part in parts)}


def by_dbt() -> set[str]:
    """The tables that dbt builds: file name or alias in the two folders of Gold, and the plain lists."""
    names = {f"gold.{path.stem}" for path in (ROOT / "warehouse/seeds").glob("*.csv")}
    for group in ("gold", "gold_stage"):
        for path in (ROOT / "warehouse/models" / group).rglob("*"):
            if path.suffix not in (".sql", ".py") or "gold_external" in path.read_text():
                continue
            alias = re.search(r"alias\s*=\s*['\"](\w+)", path.read_text())
            names.add(f"{group}.{alias.group(1) if alias else path.stem}")
    return names


def today(*, without: bool) -> str:
    """The lists of the program against today's; `without`: the settings files no longer name what dbt builds."""
    from warehouse import declared

    names, limits = lists()
    with copy() as root:
        if without:
            for path in [root / "warehouse/warehouse.yaml", *(root / "ingestion/sources").glob("*.yaml")]:
                settings = yaml.safe_load(path.read_text()) or {}
                if "gold" in settings:
                    settings["gold"] = [name for name in settings["gold"] or [] if name not in by_dbt()]
                    path.write_text(yaml.safe_dump(settings, sort_keys=False))
        found = declared.gold()
        rows = {model: entry["rows"] for model, entry in declared.full_rebuild().items()}
    twice = len(found) - len(set(found))
    limited = [model for model in {*limits, *rows} if limits.get(model) != rows.get(model)]
    return f"{len(names ^ set(found)) + twice + len(limited)} differences"


def quick(text: str | bytes) -> object:
    """Reads a settings file like yaml.safe_load, ten times as fast: the check reads all of them again and again."""
    return yaml.load(text, Loader=yaml.CSafeLoader)


@mock.patch.object(yaml, "safe_load", quick)
def main() -> int:
    """All scenarios of OPER-032."""
    cases = Cases()
    model, words = f"{GOLD}/dim_activity.sql", f"{GOLD}/_activity.yml"
    limit = described("config: {meta: {rows_at_most: 5000}}")
    cases.same(
        "S-OPER-032-1",
        "dim_activity.sql",
        found=lambda: new({model: SQL, words: limit}),
        expected="listed, limit 5,000",
    )
    cases.same(
        "S-OPER-032-1",
        "a table with another name than its file",
        found=lambda: new({model: "{{ config(alias='dim_work') }}\n" + SQL, words: limit}, "gold.dim_work"),
        expected="listed, limit 5,000",
    )
    cases.same(
        "S-OPER-032-1",
        "a build stage in Python",
        found=lambda: new(
            {
                "warehouse/models/gold_stage/dim_activity.py": "def model(dbt, session):\n    return None\n",
                "warehouse/models/gold_stage/_activity.yml": limit,
            },
            "gold_stage.dim_activity",
        ),
        expected="listed, limit 5,000",
    )
    cases.same(
        "S-OPER-032-1",
        "a clean table",
        found=lambda: new(
            {
                "warehouse/models/silver/dim_activity.sql": SQL,
                "warehouse/models/silver/_activity.yml": limit,
            }
        ),
        expected="not listed, limit 5,000",
    )
    cases.same(
        "S-OPER-032-1",
        "above 1M rows with its issue",
        found=lambda: new(
            {model: SQL, words: described('config: {meta: {rows_at_most: 2000000, rows_exception: "#3595"}}')}
        ),
        expected="listed, limit 2,000,000",
    )
    cases.same(
        "S-OPER-032-2",
        "no limit",
        found=lambda: new({model: SQL, words: described("config: {}")}),
        expected="refused: no row ceiling",
    )
    cases.same(
        "S-OPER-032-2",
        "no description file",
        found=lambda: new({model: SQL}),
        expected="refused: no row ceiling",
    )
    cases.same(
        "S-OPER-032-2",
        "above 1M rows without an issue",
        found=lambda: new({model: SQL, words: described("config: {meta: {rows_at_most: 2000000}}")}),
        expected="refused: above 1M",
    )
    both = re.sub(r"(?m)^(full_rebuild:.*)$", r"\1\n  dim_activity: {rows: 5000}", (ROOT / SENATE).read_text())
    cases.same(
        "S-OPER-032-2",
        "a limit in two places",
        found=lambda: new({model: SQL, words: limit, SENATE: both}),
        expected="refused: declared twice",
    )
    cases.same(
        "S-OPER-032-3",
        "gold.senate_votes",
        found=lambda: removed(settings=False),
        expected="passes, listed as unused",
    )
    cases.same(
        "S-OPER-032-3",
        "its limit is still named",
        found=lambda: removed(settings=True),
        expected="passes, listed as unused",
    )
    cases.same("S-OPER-032-4", "all tables", found=lambda: today(without=False), expected="0 differences")
    cases.same(
        "S-OPER-032-4",
        "all tables, no longer named in the settings",
        found=lambda: today(without=True),
        expected="0 differences",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
