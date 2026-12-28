"""Scenario check of DIM-044: the working list of measures, dim_measure, is written to gold_stage and not to gold.

Written by the architect before the code. Only the config of warehouse/models/gold/poc_dim_measure.sql changes: its
alias stays dim_measure, and the schema is that of the folder gold_stage in warehouse/dbt_project.yml. The rows and
columns stay, and so does everything that reads the model by ref(). The comment of the model ends with the record of
requests that the architect took from the statistics of Cloudflare, in this line:

    Requests from outside to gold.dim_measure, 2026-11-27 to 2026-12-27: 0 (bi.zohelo.com/api/catalog, its only reader).

With 0 requests the change goes on; with one or more it stops and the architect is asked.
"""

from __future__ import annotations

from datetime import date
import re

from ops.proof.cases import Cases
from ops.proof.observations import observation
from ops.proof.store import ROOT

MODEL = "warehouse/models/gold/poc_dim_measure.sql"
PROVES = ["warehouse/models/gold/poc_dim_measure.sql"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
RECORD = r"Requests from outside to gold\.dim_measure, (\d{4}-\d\d-\d\d) to (\d{4}-\d\d-\d\d): (\d+)\b"
SEEN = [
    observation("ilostat", block_id="work", measure="jobs", unit_code="THS", unit_name="thousand", value=17.5),
    observation("ilostat", block_id="work", measure="jobs", unit_code="THS", value=17.0, date_key=date(2024, 1, 1)),
    observation("ilostat", block_id="work", measure="rate", unit_code="PC", unit_name="percent", value=3.1),
    observation("eurostat", block_id="LFSA", measure="jobs", unit_code="NR", value=17400.0, frequency="Q"),
    observation("un_wpp", block_id="wpp", measure="births", unit_code="own", value=250.0),
    observation("nbp", block_id="gold", measure="price", value=512.4),
]  # fmt: skip


def answer(text: str) -> str:
    """Whether the change goes on, after the record of 30 days in the comment of the model."""
    found = re.search(RECORD, " ".join(text.split()))
    if not found:
        return "no record"
    first, last = (date.fromisoformat(day) for day in found.groups()[:2])
    if (last - first).days < 30:
        return "a record of less than 30 days"
    return "stops" if int(found[3]) else "goes on"


def main() -> int:
    cases = Cases()
    model = (ROOT / MODEL).read_text(encoding="utf-8")
    line = "Requests from outside to gold.dim_measure, 2026-11-27 to 2026-12-27: {} (bi.zohelo.com/api/catalog)."
    cases.same("S-DIM-044-3", "0 requests, the record of the model", found=lambda: answer(model), expected="goes on")
    cases.same("S-DIM-044-3", "12 requests", found=lambda: answer(line.format(12)), expected="stops")
    cases.same("S-DIM-044-3", "1 request", found=lambda: answer(line.format(1)), expected="stops")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
