"""Scenario check of KPI-017: our own calculations are a source of their own.

Written by the architect before the code. warehouse/kpi_rules/calculated_source.yaml is a list without a program;
warehouse/kpi_rules/calculated.py (KPI-007) reads it. It holds, in this form:

    source_key: calculated
    name: {en: calculated, pl: obliczone}
    text: {en: "calculated from: {names}", pl: "obliczono z: {names}"}
    count: {en: "calculated from {count} sources", pl: "obliczono z {count} źródeł"}
    names:                      the publishers of warehouse/seed_rows/source whose name here differs from "publisher"
      GUS: {en: Statistics Poland, pl: GUS}
      Narodowy Bank Polski: {en: NBP, pl: NBP}
      European Commission: {en: Eurostat, pl: Eurostat}
    terms:                      the strictest first. "when" names columns of warehouse/seed_rows/licence with their
    value;
                                the terms of a value belong to the first line that fits
      - {name: restricted, when: {commercial_ok: "false"}}
      - {name: same terms, when: {share_alike: "true"}}
      - {name: open, when: {}}

{names} lists each publisher once, in the order of the inputs, with ", " between them.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases

PROVES = ["warehouse/kpi_rules/calculated_source.yaml"]
ROOT = Path(__file__).resolve().parents[3]


def body() -> dict[str, Any]:
    """The list."""
    return dict(yaml.safe_load((ROOT / "warehouse/kpi_rules/calculated_source.yaml").read_text(encoding="utf-8")))


def rows(name: str, key: str) -> dict[str, dict[str, str]]:
    """A list kept as rows, by its key."""
    files = sorted((ROOT / "warehouse/seed_rows" / name).glob("*.csv"))
    return {row[key]: row for path in files for row in csv.DictReader(path.open(encoding="utf-8"))}


def text(line: str, language: str, *sources: str) -> str:
    """The name of a value made from these sources."""
    held, known = body(), rows("source", "source_key")
    publishers = dict.fromkeys(known[source]["publisher"] for source in sources)
    names = [held["names"].get(name, {}).get(language, name) for name in publishers]
    return str(held[line][language]).format(names=", ".join(names), count=len(names))


def group(row: dict[str, str]) -> int:
    """The place of these terms in the order from strict to open."""
    return next(n for n, line in enumerate(body()["terms"]) if all(row[k] == v for k, v in line["when"].items()))


def strictest(*keys: str) -> str:
    """The terms of a value made from inputs with these terms."""
    known = rows("licence", "licence_key")
    return str(body()["terms"][min(group(known[key]) for key in keys)]["name"])


def main() -> int:
    """All scenarios of KPI-017."""
    cases = Cases()
    pair = ("gus_dbw", "nbp_interest_rates")
    cases.same(
        "S-KPI-017-1",
        "real interest rate",
        found=lambda: (text("count", "en", *pair), text("text", "en", *pair)),
        expected=("calculated from 2 sources", "calculated from: Statistics Poland, NBP"),
    )
    cases.same(
        "S-KPI-017-1",
        "in Polish",
        found=lambda: (text("count", "pl", *pair), text("text", "pl", *pair)),
        expected=("obliczono z 2 źródeł", "obliczono z: GUS, NBP"),
    )
    cases.same(
        "S-KPI-017-1",
        "a publisher without a line in names, and one with two databases",
        found=lambda: text("text", "en", "world_bank_wdi", "gus_dbw", "gus_bdl", "eurostat"),
        expected="calculated from: World Bank, Statistics Poland, Eurostat",
    )
    cases.same(
        "S-KPI-017-1",
        'the source itself is "calculated"',
        found=lambda: (body()["source_key"], body()["name"], "calculated" in rows("source", "source_key")),
        expected=("calculated", {"en": "calculated", "pl": "obliczone"}, False),
    )
    cases.same(
        "S-KPI-017-1",
        "names holds only publishers that exist",
        found=lambda: sorted(
            body()["names"].keys() - {row["publisher"] for row in rows("source", "source_key").values()}
        ),
        expected=[],
    )
    cases.same(
        "S-KPI-017-2",
        "open and restricted",
        found=lambda: (strictest("cc_by_4_0_gus", "gus_copyright"), strictest("gus_copyright", "cc_by_4_0_gus")),
        expected=("restricted", "restricted"),
    )
    cases.same(
        "S-KPI-017-2",
        "other pairs",
        found=lambda: (
            strictest("cc_by_4_0_gus", "eurostat_reuse"),
            strictest("eurostat_reuse", "cc_by_sa_4_0_uis"),
            strictest("cc_by_sa_4_0_uis", "unresolved"),
        ),
        expected=("open", "same terms", "restricted"),
    )
    cases.same(
        "S-KPI-017-2",
        "every key of terms that exists has a place",
        found=lambda: sorted({group(row) for row in rows("licence", "licence_key").values()}),
        expected=[0, 1, 2],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
