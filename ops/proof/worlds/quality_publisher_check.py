"""What the checks of QUAL-006 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
import importlib
import io
import json
from pathlib import Path
from typing import Any
from unittest import mock

from ops.proof.small_files import bucket
from ops.proof.stand_in import stand_in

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
    by_hand = {"kpi": "fx_rate", "date": "2026-01-01", "result": "by hand", "text": "", "values": []}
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
