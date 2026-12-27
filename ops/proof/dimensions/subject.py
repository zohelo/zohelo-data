"""Scenario check of DIM-006: every indicator has one place in the tree of subjects, by the theme of its publisher.

Written by the architect before the code. The list warehouse/dimension_lists/theme_map.csv is finished and comes with
this check: one row per theme of a publisher (GUS BDL, GUS DBW, Eurostat), as the publisher writes it, with the columns

    source_system, theme, domain_key, block_ids     (the blocks of the theme, separated by spaces)

gold.dim_indicator (warehouse/models/gold/poc_dim_indicator.sql) keeps its rows and columns. An indicator that no row of
indicator_subject matches takes the domain_key of the theme that has its source_system and its block_id among the
block_ids; its subject_area follows from the list `domain` as today. A row of indicator_subject always goes first. An
indicator without either stays '_U' in both columns. The model reads the file as the lists of rows per source do, with
read_csv under invocation_args_dict["project_dir"], here /dimension_lists/theme_map.csv.

warehouse/dimension_rules/subject.py has two functions.

check_pull_request(root), root being the folder of the product, reads theme_map.csv and warehouse/seeds/domain.csv and
returns, each kind in this order and inside a kind by source and name:

    refused: 2 places for the theme X of gus_dbw: health.status, labour.employment
    refused: 2 themes for the block B1 of gus_dbw: X, Y
    refused: no place nowhere.at_all in the tree, for the theme X of gus_dbw       (domain_key is not in the tree, or
                                                                                   stands on its first level)
    refused: the tree has 11 domains, not 12                                       (rows with the level "domain")

after_build(db) reads gold.dim_indicator and returns one text per source with indicators in '_U', without the special
members, in the order of the sources:

    without a place: 2 indicators of eurostat      (or: 1 indicator)

warehouse/seeds/_seeds.yml gets a description for release_calendar and for dimension_alias, the two lists without one.
"""

from __future__ import annotations

from collections.abc import Callable
import csv
import importlib.util
import io
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.measures import put_lists
from ops.proof.observations import observation, put_observations
from ops.proof.product import Product, report, tables
from ops.proof.store import ProofError, Store

RULE = "warehouse/dimension_rules/subject.py"
THEMES = "warehouse/dimension_lists/theme_map.csv"
SEEDS = "warehouse/seeds/_seeds.yml"
TREE = "warehouse/seeds/domain.csv"
PROVES = ["warehouse/models/gold/poc_dim_indicator.sql", SEEDS, RULE, THEMES]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
HEAD = "source_system,theme,domain_key,block_ids\n"
MAP = [
    "gus_dbw,Społeczeństwo > Rynek pracy,labour.employment,B1 B2",
    "gus_dbw,Zdrowie,health.status,B3",
    "gus_bdl,Zdrowie,health.status,B1",
]
# indicators: source, block, and what the list of today says about it
SEEN = [
    ("gus_dbw", "B2", None),
    ("gus_dbw", "B3", "labour.wages"),
    ("gus_bdl", "B1", None),
    ("gus_bdl", "B2", None),
    ("eurostat", "B1", None),
    ("eurostat", "B", None),
]


def checked(product: Product) -> Callable[[Any], list[str]]:
    if not (product.root / RULE).exists():
        raise ProofError(f"no file {RULE}")
    spec = importlib.util.spec_from_file_location("subject_under_proof", product.root / RULE)
    if spec is None or spec.loader is None:
        raise ProofError(f"{RULE} cannot be read")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.check_pull_request  # type: ignore[no-any-return]


def said(product: Product, *lines: str, tree: str | None = None) -> list[str]:
    """What the check says about a list with these themes, and about another tree when one is given."""
    kept = {path: product.read(path) for path in (THEMES, TREE)}
    product.write(THEMES, HEAD + "".join(f"{line}\n" for line in lines))
    if tree is not None:
        product.write(TREE, tree)
    try:
        return checked(product)(product.root)
    finally:
        for path, text in kept.items():
            product.write(path, text)


def without(product: Product, domain: str) -> str:
    """The tree without one of its domains."""
    lines = product.read(TREE).splitlines()
    return "\n".join(line for line in lines if not line.startswith((f"{domain},", f"{domain}."))) + "\n"


def descriptions(product: Product) -> dict[str, bool]:
    seeds = yaml.safe_load(product.read(SEEDS))["seeds"]
    return {seed["name"]: len(str(seed.get("description") or "").split()) >= 4 for seed in seeds}


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        published = product.read(THEMES) if (product.root / THEMES).exists() else HEAD
        product.write(THEMES, HEAD + "".join(f"{line}\n" for line in MAP))
        rows = [
            {"source_system": source, "measure_key_pattern": f"{source}:{block}:%", "domain_key": place}
            for source, block, place in SEEN
            if place
        ]
        put_lists(store, indicator_subject=rows)
        store.put(
            "gold.coverage", [{"source": "none", "block_id": "", "block_name": "", "status": "", "silver_rows": 0}]
        )
        waiting = put_observations(store, [observation(source, block_id=block) for source, block, _ in SEEN])
        tables(store, "poc_dim_measure", "poc_dim_indicator", waiting_blocks=waiting)
        found = {(row["source_system"], row["block_id"]): row for row in store.rows("gold.dim_indicator")}

        def place(source: str, block: str) -> tuple[str, str]:
            return found[source, block]["domain_key"], found[source, block]["subject_area"]

        cases.same(
            "S-DIM-006-1", "GUS, Rynek pracy", found=lambda: place("gus_dbw", "B2")[0], expected="labour.employment"
        )
        for words, source, block, result in [
            ("the subject area follows", "gus_dbw", "B2", ("labour.employment", "labour_market")),
            ("the same block of another source", "gus_bdl", "B1", ("health.status", "health")),
            ("the list of today goes first", "gus_dbw", "B3", ("labour.wages", "labour_market")),
            ("a block that no theme of its source has", "gus_bdl", "B2", ("_U", "_U")),
            ("a part of the name of a block", "eurostat", "B", ("_U", "_U")),
        ]:
            cases.same("S-DIM-006-1", words, found=lambda s=source, b=block: place(s, b), expected=result)
        cases.same(
            "S-DIM-006-1",
            "one row per indicator, and no new column",
            found=lambda: (len(store.rows("gold.dim_indicator")), list(found["gus_dbw", "B2"])[-6:]),
            expected=(
                len(SEEN) + 2,
                ["additivity_basis", "domain_key", "subject_area", "feed", "is_special", "is_inferred"],
            ),
        )
        product.write(THEMES, published)
        indicators = [row for row in found.values() if not row["is_special"]]
        theme_x = [row for row in indicators if row["source_system"] == "gus_bdl"]
        cases.same(
            "S-DIM-006-2",
            "theme X",
            found=lambda: (
                "1 without a place"
                if report(RULE, gold__dim_indicator=theme_x) == ["without a place: 1 indicator of gus_bdl"]
                else "not reported"
            ),
            expected="1 without a place",
        )
        cases.same(
            "S-DIM-006-2",
            "indicators of all sources, the special members among them",
            found=lambda: report(RULE, gold__dim_indicator=store.rows("gold.dim_indicator")),
            expected=["without a place: 2 indicators of eurostat", "without a place: 1 indicator of gus_bdl"],
        )
        cases.same(
            "S-DIM-006-2",
            "nothing to report",
            found=lambda: report(RULE, gold__dim_indicator=[r for r in indicators if r["source_system"] == "gus_dbw"]),
            expected=[],
        )
        two = ["gus_dbw,X,labour.employment,B1", "gus_dbw,X,health.status,B2", "gus_bdl,X,health.status,B1"]
        cases.same(
            "S-DIM-006-3",
            "2 rows for one theme",
            found=lambda: said(product, *two)[0].split(" for the theme")[0],
            expected="refused: 2 places",
        )
        cases.same(
            "S-DIM-006-3",
            "all that can be refused",
            found=lambda: said(
                product, *two, "gus_dbw,Y,labour.wages,B1 B7", "gus_dbw,Z,nowhere.at_all,B8", "gus_bdl,W,health,B9"
            ),
            expected=[
                "refused: 2 places for the theme X of gus_dbw: health.status, labour.employment",
                "refused: 2 themes for the block B1 of gus_dbw: X, Y",
                "refused: no place health in the tree, for the theme W of gus_bdl",
                "refused: no place nowhere.at_all in the tree, for the theme Z of gus_dbw",
            ],
        )
        cases.same("S-DIM-006-3", "the finished list", found=lambda: checked(product)(product.root), expected=[])
        cases.same(
            "S-DIM-006-1",
            "the finished list has the theme of GUS",
            found=lambda: [
                row["domain_key"]
                for row in csv.DictReader(io.StringIO(product.read(THEMES)))
                if (row["source_system"], row["theme"]) == ("gus_dbw", "Społeczeństwo > Rynek pracy")
            ],
            expected=["labour.employment"],
        )
        cases.same(
            "S-DIM-006-4",
            "release_calendar, dimension_alias",
            found=lambda: (
                f"{sum(descriptions(product)[name] for name in ('release_calendar', 'dimension_alias'))} descriptions"
            ),
            expected="2 descriptions",
        )
        cases.same(
            "S-DIM-006-4",
            "all lists",
            found=lambda: f"{sum(not known for known in descriptions(product).values())} without",
            expected="0 without",
        )
        eleven = "refused: the tree has 11 domains, not 12"
        cases.same(
            "S-DIM-006-5",
            "level 1",
            found=lambda: "12" if (checked(product)(product.root), said(product, tree=without(product, "state")))
            == ([], [eleven]) else "another number",
            expected="12",
        )  # fmt: skip
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
