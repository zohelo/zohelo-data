"""What the checks of DIM-008 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from typing import Any

from ops.proof.observations import HOLDER, observation, put_observations
from ops.proof.product import tables
from ops.proof.store import ProofError, Store

FOLDER = "warehouse/models/gold/dimensions"
MEMBERS = "warehouse/models/gold/poc_dim_breakdown_member.sql"
RULE = "warehouse/dimension_rules/unmatched.py"
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
TABLE = "meta.unmatched_code"
OLD = """member_sk source_system dataset_key block_id slot dimension_id code label is_total promoted_to conformed_key
    match_type gold_block""".split()  # noqa: SIM905 - the names as the model lists them
MAP = [
    ("ilostat", "age", "AGE_15-24", "Y15-24", "exact"),
    ("ilostat", "age", "AGE_OLD", None, "unmapped"),
    ("ilostat", "age", "AGE_16-24", "Y15-24", "narrower"),
    ("eurostat", "age", "Y15-24", "Y15-24", "exact"),
]
AREAS = [("eurostat", "PL", True), ("eurostat", "PLX99", False), ("eurostat", "PLX98", False), ("ilostat", "POL", True)]
SOURCES = [("ilostat", False), ("eurostat", False), ("nbp", False), ("_U", True)]


def seen(code: str, name: str | None = None, block: str = "work", value: float = 1.0) -> dict[str, Any]:
    """A value of ilostat for one group of age, and the name of the group when the source gives one."""
    label = None if name is None else f'{{"age": "{name}"}}'
    texts = {"breakdown_json": f'{{"age": "{code}", "job": "J1"}}', "breakdown_label_json": label}
    return observation("ilostat", block_id=block, is_total=False, value=value, **texts)


class Lists:
    def __init__(self, store: Store) -> None:
        self.store = store
        names = ("source_system", "source_dimension", "source_code", "age_key", "match_type")
        store.put("gold_stage.map_age", [dict(zip(names, row, strict=True)) for row in MAP])
        sex = {"source_system": "none", "source_dimension": "sex", "source_code": "F", "sex_key": "F"}
        store.put("gold_stage.map_sex", [{**sex, "match_type": "exact"}])
        store.put("gold.dim_source", [{"source_system": name, "is_special": special} for name, special in SOURCES])
        store.put(
            "gold_stage.map_geography",
            [
                {"source_system": source, "source_code": code, "geography_key": "PL" if ok else "_X", "matched": ok}
                for source, code, ok in AREAS
            ],
        )

    def of_before(self) -> None:
        """The stored table before this issue: rows, and none of the new columns."""
        row = {**dict.fromkeys(OLD, "before"), "member_sk": 1, "slot": 1, "is_total": False, "gold_block": HOLDER}
        self.store.put("gold.dim_breakdown_member", [row])

    def build(self, *rows: dict[str, Any], **planned: Any) -> None:
        beside = observation(
            "eurostat", block_id="LFSA", breakdown_json='{"age": "Y15-24"}', breakdown_label_json='{"age": "15-24"}'
        )
        waiting = put_observations(self.store, [*rows, beside, observation("nbp", block_id="gold")])
        models = ["poc_dim_series", "poc_dim_breakdown", "poc_dim_breakdown_member"]
        tables(self.store, *models, waiting_blocks=waiting, **planned)
        if (root() / FOLDER / "unmatched_code.sql").exists():
            tables(self.store, "unmatched_code")

    def member(self, code: str, block: str = "work") -> dict[str, Any]:
        rows = [
            row
            for row in self.store.rows("gold.dim_breakdown_member")
            if (row["code"], row["block_id"]) == (code, block)
        ]
        if len(rows) != 1:
            raise ProofError(f"{len(rows)} rows for {code}")
        return rows[0]

    def mark(self, code: str) -> str:
        found = self.member(code)
        if "is_matched" not in found:
            raise ProofError("no column is_matched")
        return {True: "matched", False: "not matched", None: "no shared list"}[found["is_matched"]]

    def counted(self, source: str, kind: str | None = None) -> str:
        if not self.store.exists(TABLE):
            raise ProofError(f"no table {TABLE}")
        rows = [r for r in self.store.rows(TABLE) if r["source_system"] == source and kind in (None, r["kind"])]
        return str(sum(row["not_matched"] for row in rows)) if rows else "nothing"

    def kept(self, code: str, value: float) -> str:
        """The value of a code is in the block and in the series, and its combination names the missing group."""
        values = [
            row["value"] for row in self.store.rows("gold_stage.build_nbp_prices") if code in row["breakdown_json"]
        ]
        series = [row for row in self.store.rows("gold.dim_series") if code in row["series_key"]]
        slots = [
            row
            for row in self.store.rows("gold.dim_breakdown")
            if code in (row["slot_1_code"], row["slot_2_code"]) and row["age_key"] == "_X"
        ]
        kept = values == [value] and len(series) == 1 and len(slots) == 1 and self.mark(code) == "not matched"
        return "value kept" if kept else "value lost or not marked"


def root() -> Any:
    from ops.proof import store as stores

    return stores.ROOT


def marked(row: dict[str, Any]) -> bool:
    """A member has the mark of a placeholder, and that of a match when its dimension is a shared one."""
    return row.get("is_inferred") is not None and (row.get("is_matched") is None) == (row["promoted_to"] is None)
