"""Scenario check of QUAL-006: three values of a KPI, compared with those the publisher gives by another way.

Written by the architect before the code. The names that others use are agreed in
.assembly/agreed/warehouse/quality/publisher_check.py. warehouse/quality/publisher_check.yaml is the list WAYS below: a
KPI to the source and area of our series, the form of the answer and the address. All of them were tried on 2026-12-27.
What the coder also has to know about warehouse/quality/publisher_check.py:

    theirs(way: dict[str, str]) -> dict[str, float]
                period to value, read from the address with ingestion.to_landing.patterns.http.ask (from
                ingestion.to_landing.patterns import http, then http.ask(address)). Two forms:
                json-stat  "value" is an object from the number of the place to the value; the place of a period is
                           dimension.time.category.index[<period>]. The address chooses one member of every other
                           dimension. "2026-10" and "2024" are written as ours, a quarter is "2026-Q3" in both.
                bdl        results[0].values is a list of {"year": "2024", "val": 5.1}
    ours(kpi: str, source: str, area: str) -> dict[str, float]
                period to value of our series of the KPI without a breakdown (breakdown_json "{}"), also for a draft:
                warehouse.kpi.read(r2.catalog(), "gold", {kpi}) and warehouse.kpi.rows(<its "inputs">, {kpi})[kpi],
                with the period from warehouse.publish.period_label(date_key, frequency). When the series has several
                frequencies, only the rows of the frequency_default of the KPI (list kpi, warehouse/seed_rows.py). {}
                when read() answers no inputs.
    compare(kpi, ours, theirs, today) -> dict
                {"kpi", "date": today, "result", "text", "values"} for three periods of ours: the newest, the one before
                and the oldest. "values" is [{"period", "ours", "theirs"}], the oldest first; theirs is None where the
                publisher has no value. Both numbers are rounded to the largest number of decimals in all values of
                ours before they are compared. text: "equal, 3 of 3"; or "different: " and
                "2026-10, ours 5.1, theirs 5.2" for each difference, joined by "; ", with "theirs missing" for None.
                With fewer than three periods, what there is; without any, result "different", text "no values of ours".
    due(check: dict | None, today: str) -> bool
                Never compared, or older than 6 months: one of 2026-06-27 is due from 2026-12-28 on. "by hand" is never
                due again.
    main(today: str = "")
                Every KPI of the list kpi with the status "published" and every KPI of the .yaml that is due. One
                without a way gets {"kpi", "date", "result": "by hand", "text": "the publisher offers no second way",
                "values": [], "looked": ""}. Each result goes to FOLDER/<kpi>.json with r2.storage_client(). A
                publisher that does not answer (http.PublisherError) leaves the old file and is named in a
                "::warning::". It
                prints "by hand, look once: a, b" for all that wait for the first look of the owner ("looked" is ""),
                also those of earlier runs, and "different, not to be published: c".
    looked(kpi: str, day: str)
                Writes the day into "looked" of a "by hand" file.
                By hand: python -m warehouse.quality.publisher_check <kpi>
"""

from __future__ import annotations

import contextlib
import importlib
import io
import json
from pathlib import Path
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.small_files import bucket
from ops.proof.stand_in import stand_in
from ops.proof.step_line import step_line

PROVES = [
    "warehouse/quality/publisher_check.py",
    "warehouse/quality/publisher_check.yaml",
    "warehouse/quality/steps.yaml",
]
ROOT = Path(__file__).resolve().parents[3]
EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
WAYS = {
    kpi: {"source": "eurostat", "area": "PL", "form": "json-stat", "address": f"{EUROSTAT}{address}"}
    for kpi, address in {
        "unemployment_rate": "une_rt_a?geo=PL&age=Y15-74&sex=T&unit=PC_ACT",
        "inflation": "prc_hicp_minr?geo=PL&unit=RCH_A&coicop18=TOTAL",
        "gdp_volume_growth": "nama_10_gdp?geo=PL&unit=CLV_PCH_PRE&na_item=B1GQ",
        "gdp_per_capita": "nama_10_pc?geo=PL&unit=CP_EUR_HAB&na_item=B1GQ",
        "population": "demo_pjan?geo=PL&unit=NR&age=TOTAL&sex=T",
        "gdp_qoq_sa": "namq_10_gdp?geo=PL&unit=CLV_PCH_PRE&s_adj=SCA&na_item=B1GQ",
        "industrial_production": "sts_inpr_m?geo=PL&indic_bt=PRD&nace_r2=B-D&s_adj=CA&unit=PCH_SM",
        "construction_output": "sts_copr_m?geo=PL&indic_bt=PRD&nace_r2=F&s_adj=CA&unit=PCH_SM",
        "retail_sales": "sts_trtu_m?geo=PL&indic_bt=VOL_SLS&nace_r2=G47&s_adj=CA&unit=PCH_SM",
        "business_climate": "ei_bsin_m_r2?geo=PL&indic=BS-ICI&s_adj=SA&unit=BAL",
        "gg_debt_gdp": "gov_10dd_edpt1?geo=PL&unit=PC_GDP&sector=S13&na_item=GD",
        "gg_balance_gdp": "gov_10dd_edpt1?geo=PL&unit=PC_GDP&sector=S13&na_item=B9",
        "total_fertility_rate": "demo_find?geo=PL&indic_de=TOTFERRT",
        "life_expectancy": "demo_mlexpec?geo=PL&sex=T&age=Y_LT1&unit=YR",
    }.items()
}
FOLDER = "_control/kpi_checks/"
RATE = f"{FOLDER}unemployment_rate.json"
OURS = {"2026-08": 5.0, "2026-09": 5.1, "2026-10": 5.1}
Values = dict[str, float]


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.quality.publisher_check")


def answer(values: Values) -> dict[str, Any]:
    """The answer of Eurostat with these values; the places are not in the order of the periods."""
    places = {period: len(values) - 1 - n for n, period in enumerate(sorted(values))}
    return {
        "value": {str(places[period]): value for period, value in values.items()},
        "dimension": {"time": {"category": {"index": places | {"2026-11": len(values)}}}},
    }


@contextlib.contextmanager
def publisher(said: dict[str, Any] | None) -> Any:
    """The publisher gives this answer to every address; None: it does not answer."""

    class PublisherError(RuntimeError):
        """As agreed."""

    def ask(url: str, **_: Any) -> Any:
        if said is None:
            raise PublisherError(f"{url} answered 500, 4 tries")
        got = mock.Mock(status_code=200, content=json.dumps(said).encode(), text=json.dumps(said))
        got.json.return_value = said
        asked.append(url)
        return got

    asked: list[str] = []
    with stand_in("ingestion.to_landing.patterns.http", ask=ask, PublisherError=PublisherError):
        yield asked


def compare(theirs: Values, ours: Values | None = None) -> dict[str, Any]:
    """The comparison of these values with ours."""
    return dict(module().compare("unemployment_rate", ours or OURS, theirs, "2026-12-27"))


def step(files: dict[str, Any], said: dict[str, Any] | None) -> tuple[dict[str, Any], list[str], list[str]]:
    """The files, the printed lines and the asked addresses of a weekly run; all other KPIs were compared yesterday."""
    fresh = {"date": "2026-12-26", "result": "equal", "text": "equal, 3 of 3", "values": []}
    held = {f"{FOLDER}{kpi}.json": fresh | {"kpi": kpi} for kpi in (*WAYS, "gdp_current_prices")}
    by_hand = {"kpi": "fx_rate", "date": "2026-01-01", "result": "by hand", "text": "", "values": [], "looked": ""}
    held[f"{FOLDER}fx_rate.json"] = by_hand
    out = io.StringIO()
    with (
        publisher(said) as asked,
        bucket({name: body for name, body in (held | files).items() if body}) as kept,
        mock.patch.object(module(), "ours", return_value=OURS),
        contextlib.redirect_stdout(out),
    ):
        module().main("2026-12-27")
        return {name: kept.json(name) for name in kept}, out.getvalue().strip().splitlines(), asked


def ours() -> Values:
    """Our series out of rows of two areas, two sources, a breakdown and two frequencies."""
    from datetime import date

    import pyarrow as pa

    row = {"source_system": "eurostat", "geography_key": "PL", "breakdown_json": "{}", "frequency": "A"}
    rows = [
        row | {"date_key": date(2024, 1, 1), "value": 2.9},
        row | {"date_key": date(2025, 1, 1), "value": 3.1},
        row | {"date_key": date(2025, 1, 1), "value": 9.0, "geography_key": "DE"},
        row | {"date_key": date(2025, 1, 1), "value": 9.1, "source_system": "world_bank_wdi"},
        row | {"date_key": date(2025, 1, 1), "value": 9.2, "breakdown_json": '{"sex":"F"}'},
        row | {"date_key": date(2025, 4, 1), "value": 9.3, "frequency": "Q"},
    ]
    with (
        mock.patch("ingestion.common.r2.catalog", return_value=mock.Mock()),
        mock.patch("warehouse.kpi.read", return_value={"inputs": {"x": None}, "lost": []}),
        mock.patch("warehouse.kpi.rows", return_value={"unemployment_rate": pa.Table.from_pylist(rows)}),
    ):
        return dict(module().ours("unemployment_rate", "eurostat", "PL"))


def theirs(form: str, said: dict[str, Any]) -> Values:
    """What is read from an answer of this form."""
    with publisher(said):
        return dict(module().theirs({"form": form, "address": "https://x.example"}))


def look() -> str:
    """The owner has looked at a KPI without a second way."""
    entry = {"kpi": "fx_rate", "date": "2026-12-27", "result": "by hand", "text": "", "values": [], "looked": ""}
    with bucket({f"{FOLDER}fx_rate.json": entry}) as kept:
        module().looked("fx_rate", "2026-12-28")
        return str(kept.json(f"{FOLDER}fx_rate.json")["looked"])


def main() -> int:
    """All scenarios of QUAL-006."""
    cases = Cases()
    more = OURS | {"2024-01": 4.0, "2024-02": 4.1}

    def first() -> str:
        files, _, asked = step({RATE: None}, answer(OURS))
        return f"{RATE}: {files[RATE]['text']}; asked: {asked == [WAYS['unemployment_rate']['address']]}"

    cases.same(
        "S-QUAL-006-1",
        "5.0, 5.1, 5.1 on both sides",
        found=first,
        expected="_control/kpi_checks/unemployment_rate.json: equal, 3 of 3; asked: True",
    )
    cases.same(
        "S-QUAL-006-1",
        "the kept result: the newest, the one before and the oldest",
        found=lambda: compare(more, more),
        expected={
            "kpi": "unemployment_rate",
            "date": "2026-12-27",
            "result": "equal",
            "text": "equal, 3 of 3",
            "values": [
                {"period": "2024-01", "ours": 4.0, "theirs": 4.0},
                {"period": "2026-09", "ours": 5.1, "theirs": 5.1},
                {"period": "2026-10", "ours": 5.1, "theirs": 5.1},
            ],
        },
    )
    cases.same("S-QUAL-006-1", "our values", found=ours, expected={"2024": 2.9, "2025": 3.1})
    cases.same("S-QUAL-006-1", "an answer of Eurostat", found=lambda: theirs("json-stat", answer(OURS)), expected=OURS)
    cases.same(
        "S-QUAL-006-1",
        "an answer of BDL",
        found=lambda: theirs("bdl", {"results": [{"id": 1, "values": [{"year": "2024", "val": 5.1, "attrId": 1}]}]}),
        expected={"2024": 5.1},
    )
    cases.same(
        "S-QUAL-006-1",
        "it runs every week",
        found=lambda: step_line("warehouse/quality/steps.yaml", "quality.publisher_check"),
        expected="warehouse.quality.publisher_check:main, when: weekly",
    )
    cases.same(
        "S-QUAL-006-2",
        "5.1 and 5.2",
        found=lambda: compare(OURS | {"2026-10": 5.2})["text"],
        expected="different: 2026-10, ours 5.1, theirs 5.2",
    )
    cases.same(
        "S-QUAL-006-2",
        "a period that the publisher does not have",
        found=lambda: [compare({"2026-08": 5.2, "2026-09": 5.1})[name] for name in ("result", "text")],
        expected=["different", "different: 2026-08, ours 5.0, theirs 5.2; 2026-10, ours 5.1, theirs missing"],
    )
    cases.same(
        "S-QUAL-006-2",
        "no values of ours",
        found=lambda: module().compare("a", {}, OURS, "2026-12-27")["text"],
        expected="no values of ours",
    )
    cases.same(
        "S-QUAL-006-2",
        "may the KPI be published",
        found=lambda: [
            module().good(check)
            for check in (
                {"result": "different"},
                {"result": "equal"},
                {"result": "by hand", "looked": ""},
                {"result": "by hand", "looked": "2026-12-28"},
                None,
            )
        ],
        expected=[False, True, False, True, False],
    )
    cases.same(
        "S-QUAL-006-2",
        "it is named",
        found=lambda: step({RATE: None}, answer(OURS | {"2026-10": 5.2}))[1],
        expected=["by hand, look once: fx_rate", "different, not to be published: unemployment_rate"],
    )
    cases.same(
        "S-QUAL-006-3",
        "5.1 and 5.1000001",
        found=lambda: compare(OURS | {"2026-10": 5.1000001})["result"],
        expected="equal",
    )
    cases.same(
        "S-QUAL-006-3",
        "5.0 and 5.2: the decimals are those of the whole series",
        found=lambda: compare(OURS | {"2026-08": 5.2})["result"],
        expected="different",
    )
    old = {"kpi": "unemployment_rate", "date": "2026-06-20", "result": "equal", "text": "old", "values": []}
    cases.same(
        "S-QUAL-006-4",
        "last one 2026-06-20",
        found=lambda: "made again" if step({RATE: old}, answer(OURS))[0][RATE]["date"] == "2026-12-27" else "left",
        expected="made again",
    )
    cases.same(
        "S-QUAL-006-4",
        "the limit",
        found=lambda: [
            module().due(check, "2026-12-27")
            for check in (
                old,
                old | {"date": "2026-06-26"},
                old | {"date": "2026-06-27"},
                old | {"date": "2020-01-01", "result": "by hand"},
                None,
            )
        ],
        expected=[True, True, False, False, True],
    )
    cases.same(
        "S-QUAL-006-4",
        "the publisher does not answer",
        found=lambda: (
            step({RATE: old}, None)[0][RATE]["text"],
            [line[:11] for line in step({RATE: old}, None)[1] if "unemployment_rate" in line],
        ),
        expected=("old", ["::warning::"]),
    )
    cases.same(
        "S-QUAL-006-5",
        "no address",
        found=lambda: '"{result}", listed for the owner'.format(
            **step({f"{FOLDER}gdp_current_prices.json": None}, answer(OURS))[0][f"{FOLDER}gdp_current_prices.json"]
        ),
        expected='"by hand", listed for the owner',
    )
    cases.same(
        "S-QUAL-006-5",
        "the list for the owner",
        found=lambda: step({f"{FOLDER}gdp_current_prices.json": None}, answer(OURS))[1],
        expected=["by hand, look once: fx_rate, gdp_current_prices"],
    )
    cases.same("S-QUAL-006-5", "the owner has looked", found=look, expected="2026-12-28")
    cases.same(
        "S-QUAL-006-5",
        "the list of ways",
        found=lambda: {
            kpi: way
            for kpi, way in yaml.safe_load(
                (ROOT / "warehouse/quality/publisher_check.yaml").read_text(encoding="utf-8")
            ).items()
            if kpi in WAYS
        },
        expected=WAYS,
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
