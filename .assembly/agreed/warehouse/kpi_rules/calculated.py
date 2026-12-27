"""Calculated measures (KPI-007), defined in warehouse/kpi_rules/calculated.yaml. real_wage_growth and
real_interest_rate stand there from the beginning."""

from pathlib import Path
from typing import Any


def measures(root: Path | None = None) -> dict[str, dict[str, Any]]:
    """KPI to its lines in calculated.yaml: formula, result, unit, frequency and inputs."""


def value(kpi: str, inputs: dict[str, float | None], root: Path | None = None) -> dict[str, Any]:
    """{"value": 4.854, "reason": ""}, or {"value": None, "reason": "no value: prices missing"}. Not rounded."""


def page(kpi: str, root: Path | None = None) -> dict[str, Any]:
    """What a page shows: {"formula": "wages / prices", "inputs": ["wages", "prices"], "count": "2 inputs",
    "source": {"en": "calculated from: ...", "pl": ...}, "sources": "calculated from 2 sources", "terms": <key of the
    strictest terms of the inputs>}."""


def sql(root: Path | None = None) -> str:
    """The whole text of warehouse/models/gold_stage/kpi/calculated.sql."""


def check_pull_request(root: Path) -> list[str]:
    """Faults of the list, and calculated.sql when it differs from sql()."""
