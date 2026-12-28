"""Scenario check of DIM-008: a code that no shared list knows keeps its values, is marked and is counted per source.

Written by the architect before the code.

gold.dim_breakdown_member (warehouse/models/gold/poc_dim_breakdown_member.sql) keeps its rows, keys and columns and gets
two columns at its end:

    is_matched   boolean  only for a code of a dimension that a map promotes (promoted_to is set): false when the
                          map has no row for the code, or one with match_type 'unmapped'; else true. Empty for all
                          other codes
    is_inferred  boolean  true while the source gives no name for the code (label is empty): the row is a placeholder.
                          When the name comes, the row gets it, with the same member_sk

No full build and no step for the stored table is needed: the plan of a build sees that the code of this one model
changed and makes its table anew from the stored build stages (full_refresh_models in warehouse/changed.py). So the
settings of the model stay as they are. The check begins with a table of before that has rows and lacks the columns.

unmatched_code.sql makes the table meta.unmatched_code (schema='meta' in its config), a report and not a dimension: one
row per source of ref('poc_dim_source') without the special ones, and per kind 'age', 'area' and 'sex', also when there
is nothing to count. Columns:

    source_system, kind
    not_matched  number of different codes: for age and sex those of dim_breakdown_member with is_matched false and
                 promoted_to = kind, whatever their block; for area the source_code of ref('poc_map_geography') that are
                 not matched
    codes        these codes in the order of the alphabet, joined by ', ', the first 20; empty when there is none

The description file has table_type report and rows_at_most.

warehouse/dimension_rules/unmatched.py has after_build(db). It reads meta.unmatched_code and returns one text per source
with something to count, in the order of the sources, the kinds in the order of the alphabet:

    ilostat: 3 not matched (age: AGE_X, AGE_Y; area: ZZ9)
"""

from __future__ import annotations

from typing import Any

from ops.proof.cases import Cases
from ops.proof.observations import HOLDER, observation, put_observations
from ops.proof.product import Product, described, key, report, tables
from ops.proof.store import ProofError, Store

FOLDER = "warehouse/models/gold/dimensions"
MEMBERS = "warehouse/models/gold/poc_dim_breakdown_member.sql"
RULE = "warehouse/dimension_rules/unmatched.py"
PROVES = [MEMBERS, f"{FOLDER}/unmatched_code.sql", f"{FOLDER}/_unmatched_code.yml", RULE]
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


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        lists = Lists(store)
        lists.of_before()
        models = ["poc_dim_series", "poc_dim_breakdown", "poc_dim_breakdown_member"]
        first = [seen("AGE_X", value=17.5), seen("AGE_15-24", "15 to 24"), seen("AGE_16-24", "16 to 24")]
        lists.build(*first, full_refresh_models=models, changed_blocks=[])
        cases.same(
            "S-DIM-008-1",
            "ilostat, code AGE_X",
            found=lambda: f"{lists.kept('AGE_X', 17.5)}, ilostat: {lists.counted('ilostat')} not matched",
            expected="value kept, ilostat: 1 not matched",
        )
        for code, result in [("AGE_15-24", "matched"), ("AGE_16-24", "matched"), ("J1", "no shared list")]:
            cases.same("S-DIM-008-1", f"the mark of {code}", found=lambda c=code: lists.mark(c), expected=result)
        cases.same("S-DIM-008-3", "nbp", found=lambda: lists.counted("nbp"), expected="0")
        cases.same(
            "S-DIM-008-3",
            "every source has three rows, the special one none",
            found=lambda: sorted(
                (r["source_system"], r["kind"], r["not_matched"], r["codes"]) for r in store.rows(TABLE)
            ),
            expected=[
                ("eurostat", "age", 0, None),
                ("eurostat", "area", 2, "PLX98, PLX99"),
                ("eurostat", "sex", 0, None),
                ("ilostat", "age", 1, "AGE_X"),
                ("ilostat", "area", 0, None),
                ("ilostat", "sex", 0, None),
                ("nbp", "age", 0, None),
                ("nbp", "area", 0, None),
                ("nbp", "sex", 0, None),
            ],
        )
        before = lists.member("AGE_X")
        lists.build(
            seen("AGE_X", "15 to 29", value=17.5),
            seen("AGE_X", block="other"),
            seen("AGE_OLD", "of old"),
            seen("AGE_15-24", "15 to 24"),
            changed_blocks=[HOLDER],  # as on the next days: only the rows of this block are replaced
        )

        def named() -> str:
            after = lists.member("AGE_X")
            same = (
                after["member_sk"]
                == before["member_sk"]
                == key("breakdown_member", "ilostat", "ilostat:work", "age", "AGE_X")
            )
            if (before["is_inferred"], after["is_inferred"]) != (True, False) or before["label"] is not None:
                return "it was no placeholder"
            return f'{"same key" if same else "another key"}, name "{after["label"]}"'

        cases.same("S-DIM-008-2", "AGE_X = 15 to 29", found=named, expected='same key, name "15 to 29"')
        cases.same(
            "S-DIM-008-2",
            "a name in one block names no code of another, and a code is counted once",
            found=lambda: (lists.member("AGE_X", "other")["is_inferred"], lists.counted("ilostat", "age")),
            expected=(True, "2"),
        )
        cases.same(
            "S-DIM-008-4",
            "table of before, then one block",
            found=lambda: (
                f"{sum(not marked(row) for row in store.rows('gold.dim_breakdown_member'))} members without a mark"
            ),
            expected="0 members without a mark",
        )
        cases.same(
            "S-DIM-008-1",
            "a code that the map gives up",
            found=lambda: lists.mark("AGE_OLD"),
            expected="not matched",
        )
        cases.same(
            "S-DIM-008-1",
            "the columns",
            found=lambda: list(lists.member("AGE_X")),
            expected=[*OLD, "is_matched", "is_inferred"],
        )
        names = ("source_system", "kind", "not_matched", "codes")
        counts = [
            ("ilostat", "area", 1, "ZZ9"),
            ("ilostat", "age", 2, "AGE_X, AGE_Y"),
            ("nbp", "age", 0, None),
            ("eurostat", "sex", 1, "Q"),
        ]
        cases.same(
            "S-DIM-008-1",
            "the report after the build",
            found=lambda: report(RULE, meta__unmatched_code=[dict(zip(names, row, strict=True)) for row in counts]),
            expected=["eurostat: 1 not matched (sex: Q)", "ilostat: 3 not matched (age: AGE_X, AGE_Y; area: ZZ9)"],
        )
        cases.same(
            "S-DIM-008-3",
            "nothing to report",
            found=lambda: report(RULE, meta__unmatched_code=[dict(zip(names, counts[2], strict=True), codes="")]),
            expected=[],
        )
        cases.same(
            "S-DIM-008-3",
            "the description file",
            found=lambda: described(product, "unmatched_code", "report", names, [], 3 * 200),
            expected="complete",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
