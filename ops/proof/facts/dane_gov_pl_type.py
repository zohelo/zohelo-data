"""Scenario check of FACTS-035: the description of the datasets of dane.gov.pl says what kind of table it is.

Written by the architect before the change. The whole file is finished: it waits beside this check and is put in place
by the assembly line, so no model writes it. CAT-008 gives the table its name of a list of one source; the check of the
repository asks every table with such a name for its kind.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases

PROVES = ["warehouse/models/gold/_dane_gov_pl.yml"]
ROOT = Path(__file__).resolve().parents[3]


def described() -> dict[str, dict[str, Any]]:
    """The models of the file by their names."""
    body = yaml.safe_load((ROOT / PROVES[0]).read_text(encoding="utf-8"))
    return {model["name"]: model for model in body["models"]}


def main() -> int:
    """All scenarios of FACTS-035."""
    cases = Cases()
    one = "S-FACTS-035-1"
    cases.same(
        one,
        "open_data_datasets_pl",
        found=lambda: described()["open_data_datasets_pl"]["config"]["meta"]["table_type"],
        expected="source_dimension",
    )
    cases.same(
        one,
        "models and columns stay",
        found=lambda: {name: [column["name"] for column in model["columns"]] for name, model in described().items()},
        expected={
            "open_data_datasets_pl": ["dataset_number", "date_key"],
            "poc_build_dane_gov_pl": ["measure_key", "frequency", "date_key", "geography_key", "value"],
        },
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
