"""Scenario check of FACTS-024: the names of the coming shared lists are agreed in ops/gold_shape.yaml.

Written by the architect before the change. The file keeps `conformed_dimensions`, the list of names, and gets the 15
new names in it. A second entry says for each new name what one row is, in one line that begins with "one ":

    conformed_dimension_rows:
      activity: "one activity of a classification of economic activities (NACE, PKD)"

The words are the coder's, taken from docs/model.md; no two names have the same line. The names that are agreed today
may have a line too, and later issues may add names.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases

ROOT = Path(__file__).resolve().parents[3]
PROVES = ["ops/gold_shape.yaml"]
TODAY = """age calendar document geography indicator organisation person sex source transit_route transit_stop unit"""
NEW = """geography_version activity spending_purpose education_level occupation disease government_function price_base
    concept frequency observation_status breakdown breakdown_slot breakdown_member series"""


def shape() -> dict[str, Any]:
    """The file as it is read by the checks."""
    return dict(yaml.safe_load((ROOT / PROVES[0]).read_text(encoding="utf-8")))


def odd() -> list[str]:
    """Agreed names that are not in the list exactly once."""
    listed = list(shape()["conformed_dimensions"])
    return [name for name in (TODAY + " " + NEW).split() if listed.count(name) != 1]


def lines() -> dict[str, str]:
    """The lines of the new names that say what one row is."""
    rows = shape()["conformed_dimension_rows"]
    given = {name: rows.get(name) for name in NEW.split()}
    return {name: text for name, text in given.items() if isinstance(text, str) and _good(name, text)}


def _good(name: str, text: str) -> bool:
    return text.startswith("one ") and "\n" not in text and len(text) > len("one row") and text != f"one {name}"


def kind(table: str) -> str:
    """What the check of a pull request says about the name of a table."""
    from ops.repo_check import table_type

    return table_type(table, set(shape()["conformed_dimensions"]), {"pig_midas"}) or "refused"


def main() -> int:
    """All scenarios of FACTS-024."""
    cases = Cases()
    one, two, three = (f"S-FACTS-024-{number}" for number in (1, 2, 3))
    new = NEW.split()
    cases.same(
        one,
        "the new names",
        found=lambda: f"{len(set(shape()['conformed_dimensions']) & set(new))} added",
        expected="15 added",
    )
    cases.same(one, "no agreed name is gone or stands there twice", found=odd, expected=[])
    cases.same(two, "what one row is", found=lambda: f"{len(lines())} lines", expected="15 lines")
    cases.same(
        two,
        "names that have no line of their own",
        found=lambda: sorted(name for name in new if list(lines().values()).count(lines().get(name, "")) != 1),
        expected=[],
    )
    cases.same(
        three,
        "tables of the new names are shared lists",
        found=lambda: sorted({kind(f"dim_{name}") for name in new}),
        expected=["conformed_dimension"],
    )
    cases.same(
        three,
        "a table whose name is not agreed, beside one of a source",
        found=lambda: [kind("dim_disease"), kind("dim_pig_midas_deposit"), kind("dim_fruit")],
        expected=["conformed_dimension", "source_dimension", "refused"],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
