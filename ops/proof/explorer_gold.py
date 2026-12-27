"""Gold with three measures and one KPI for the proofs of the explorer (EXPL-001, EXPL-002, EXPL-017).

    from ops.proof.explorer_gold import gold, rules

    with bucket() as files, tables(gold()) as catalog, rules():
        importlib.import_module("warehouse.explorer.measures_file").main("2026-12-27T03:42:00Z")

    gus:BIRTHS:persons   births, 16 voivodeships, 2016 to 2025, women and men; men have no values before 2016 + late_men
    gus:RATE:pct         the registered unemployment rate, the KPI registered_unemployment_rate, Poland, 2024 to 2026
    zz_open:PRICE:pln    a price whose terms are not settled, Poland, 2024 to 2026

more adds measures of the source gus in the form of the rate, each in a block of its own.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
import json
from typing import Any
from unittest import mock

import pyarrow as pa

KPI = "registered_unemployment_rate"
BIRTHS, RATE, PRICE = "gus:BIRTHS:persons", "gus:RATE:pct", "zz_open:PRICE:pln"
VOIVODESHIPS = [f"{number:02}" for number in range(2, 33, 2)]
YEARS = range(2016, 2026)
NEWEST = "2026-12-23"
ENTRY = ("key", "kind", "name", "name_en", "name_pl", "description", "state", "unit", "subject", "publisher", "link")
ENTRY += ("terms", "terms_link", "details", "written")


def entry(kind: str, name: str, details: dict[str, Any], **more: str) -> dict[str, str]:
    """One row of meta.catalogue_entry."""
    row = dict.fromkeys(ENTRY, "") | {"key": f"{kind}:{name}", "kind": kind, "name": name}
    return row | {"written": "2026-12-27T03:00:00Z", "details": json.dumps(details)} | more


def _entries(more: list[str]) -> list[dict[str, str]]:
    gus = {"publisher": "GUS", "terms": "Free to use with the name of GUS.", "link": "https://stat.gov.pl"}
    other = {"publisher": "Open", "link": "https://example.org"}
    dates = {"freshness": {"newest": NEWEST}}
    rate = {"name_en": "Registered unemployment rate", "name_pl": "Stopa bezrobocia rejestrowanego", "unit": "percent"}
    births = {"name_en": "Births", "name_pl": "Urodzenia", "unit": "persons", "subject": "population"}
    found = [
        entry("source", "gus", dates, **gus),
        entry("source", "zz_open", dates, **other),
        entry("table", "gold.fact_population_annual", {"rows": 1}),
        entry("measure", BIRTHS, {"source": "gus"}, **gus, **births),
        entry("measure", RATE, {"source": "gus"}, **gus, **rate, subject="labour"),
        entry("measure", PRICE, {"source": "zz_open"}, **other, name_pl="Cena", unit="zł", subject="prices"),
        entry(
            "kpi",
            KPI,
            {"status": "published", "sources": ["gus"]},
            **gus,
            **rate,
            subject="labour.employment.registered",
        )
        | {"description": "Share of the labour force."},
        entry("kpi", "not_ready", {"status": "draft", "sources": ["gus"]}, **gus, name_en="A draft"),
    ]
    return found + [entry("measure", key, {"source": "gus"}, **gus, name_en=key, unit="percent") for key in more]


def gold(more: int = 0, late_men: int = 0, changed: tuple[str, ...] = ()) -> dict[str, Any]:
    """The tables. late_men: so many first years have no value for men. changed: measures whose newest value moved."""
    others = [f"gus:M{number:05}:pct" for number in range(more)]
    yearly = [RATE, PRICE, *others]
    facts: dict[str, list[dict[str, Any]]] = {"population": [], "labour_market": [], "prices": []}
    series: list[dict[str, Any]] = []

    def values(area: str, key: str, place: str, years: list[int], breakdown: int, base: float) -> None:
        source, block, _ = key.split(":")
        name = f"{key}|{place}|{breakdown}"
        common = {"series_key": name, "measure_key": key, "geography_key": place, "frequency": "A"}
        common |= {"source_system": source, "block_id": block, "gold_block": f"curated:{block}"}
        common |= {"breakdown_sk": breakdown, "observation_status_key": "A", "unit_key": key.split(":")[2]}
        for year in years:
            moved = 1.0 if key in changed and year == years[-1] else 0.0
            facts[area].append(common | {"date_key": date(year, 1, 1), "value": base + year % 10 + moved})
        more = {"first_date": date(years[0], 1, 1), "last_date": date(years[-1], 1, 1), "points": len(years)}
        # nobody's total: births are given for women and for men only
        more |= {"is_total": breakdown == 1, "sex_key": {1: "_T", 2: "F", 3: "M"}[breakdown]}
        series.append({name: common[name] for name in common if name != "observation_status_key"} | more)

    for number, code in enumerate(VOIVODESHIPS):
        values("population", BIRTHS, f"TERC:{code}", list(YEARS), 2, 100.0 * number)
        values("population", BIRTHS, f"TERC:{code}", list(YEARS)[late_men:], 3, 100.0 * number + 50)
    for key in yearly:
        values("prices" if key == PRICE else "labour_market", key, "PL", [2024, 2025, 2026], 1, 5.0)

    def indicator(key: str) -> dict[str, Any]:
        source, block, unit = key.split(":")
        births = key == BIRTHS
        area = "population" if births else "prices" if key == PRICE else "labour_market"
        row = {"measure_key": key, "source_system": source, "block_id": block, "dataset_key": f"{source}:{block}"}
        row |= {"unit_key": unit, "conformed_unit_key": unit, "subject_area": area, "domain_key": area}
        row |= {"frequencies": "|A|", "frequency": "A", "is_special": False, "measure_name": key}
        row |= {"first_date": date(2016 if births else 2024, 1, 1), "last_date": date(2025 if births else 2026, 1, 1)}
        return row | {"kpi_keys": KPI if key == RATE else None}

    keys = [BIRTHS, *yearly]
    special = indicator(RATE) | {"measure_key": "_U", "is_special": True}
    dimensions = [
        {"measure_key": key, "dimension": name, "members": members, "member_count": len(members)}
        for key in keys
        for name, members in [
            ("geography", ["wojewodztwo"] if key == BIRTHS else ["country"]),
            ("time", ["A"]),
            *([("sex", ["F", "M"])] if key == BIRTHS else []),
        ]
    ]
    empty = {f"slot_{number}_code": None for number in range(1, 9)}
    birth = {"source_system": "gus", "dataset_key": "gus:BIRTHS", "block_id": "BIRTHS", "gold_block": "curated:BIRTHS"}
    slot = birth | {"slot": 1, "dimension_id": "sex"}
    place = {"is_aggregate": False, "country_key": "PL"}
    combination = pa.schema(
        [("breakdown_sk", pa.int64()), *((name, pa.string()) for name in ("dataset_key", "gold_block", *empty))]
    )
    bridge = {"kpi_key": KPI, "measure_key": RATE, "definition": "Share of the labour force.", "target_unit_key": "pct"}
    return {
        "meta.catalogue_entry": _entries(others),
        "gold.dim_indicator": pa.Table.from_pylist([*map(indicator, keys), special]),
        "gold.measure_dimensions": dimensions,
        "gold.bridge_kpi_measure": [bridge | {"ratio": 1.0}],
        **{f"gold.fact_{area}_annual": rows for area, rows in facts.items()},
        "gold.dim_series": series,
        "gold.dim_breakdown": pa.Table.from_pylist(
            [
                empty | {"breakdown_sk": 1, "dataset_key": "gus:RATE", "gold_block": "curated:RATE"},
                *(
                    empty
                    | {"breakdown_sk": sk, "slot_1_code": code}
                    | {n: birth[n] for n in ("dataset_key", "gold_block")}
                    for sk, code in ((2, "F"), (3, "M"))
                ),
            ],
            combination,
        ),
        "gold.dim_breakdown_slot": [slot | {"promoted_to": "sex", "codes": 2}],
        "gold.dim_breakdown_member": [
            slot | {"code": code, "label": label, "is_total": False, "promoted_to": "sex", "conformed_key": code}
            for code, label in (("F", "kobiety"), ("M", "mężczyźni"))
        ],
        "gold.dim_geography": [
            place
            | {"geography_key": "PL", "name_pl": "Polska", "name_en": "Poland", "level_name": "country"}
            | {"level": 0, "wojewodztwo_key": ""},
            *(
                place
                | {"geography_key": f"TERC:{code}", "name_pl": f"Województwo {code}", "name_en": f"Voivodeship {code}"}
                | {"level_name": "wojewodztwo", "level": 1, "wojewodztwo_key": f"TERC:{code}"}
                for code in VOIVODESHIPS
            ),
        ],
    }


@contextmanager
def rules(open_sources: tuple[str, ...] = ("zz_open",)) -> Iterator[None]:
    """The terms and the rule for adding up answer without the lists of the repository: the terms of these sources
    are not settled; births may be added up, a rate and a price may not."""
    from warehouse.kpi_rules.adding_up import Rule

    def terms_for(source: str, *_: Any, **__: Any) -> dict[str, Any] | None:
        return None if source in open_sources else {"key": source, "commercial": True, "owner": ""}

    def rule(_source: str, measure: str, _unit: str, *_: Any) -> Rule:
        return Rule(True, True, "") if "BIRTHS" in measure else Rule(False, False, "a rate cannot be added up")

    with (
        mock.patch("ops.access.terms_for.terms_for", side_effect=terms_for),
        mock.patch("warehouse.kpi_rules.adding_up.rule", side_effect=rule),
    ):
        yield
