"""Scenario check of DIM-034: a code that no shared list knows keeps its values, is marked and is counted per source.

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

from ops.proof.cases import Cases
from ops.proof.observations import HOLDER
from ops.proof.product import Product, described
from ops.proof.store import Store
from ops.proof.worlds.dimensions_unmatched import TABLE, Lists, seen

PROVES = ["{FOLDER}/unmatched_code.sql", "{FOLDER}/_unmatched_code.yml"]


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        lists = Lists(store)
        lists.of_before()
        models = ["poc_dim_series", "poc_dim_breakdown", "poc_dim_breakdown_member"]
        first = [seen("AGE_X", value=17.5), seen("AGE_15-24", "15 to 24"), seen("AGE_16-24", "16 to 24")]
        lists.build(*first, full_refresh_models=models, changed_blocks=[])
        cases.same(
            "S-DIM-034-1",
            "ilostat, code AGE_X",
            found=lambda: f"{lists.kept('AGE_X', 17.5)}, ilostat: {lists.counted('ilostat')} not matched",
            expected="value kept, ilostat: 1 not matched",
        )
        cases.same("S-DIM-034-3", "nbp", found=lambda: lists.counted("nbp"), expected="0")
        cases.same(
            "S-DIM-034-3",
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
        lists.member("AGE_X")
        lists.build(
            seen("AGE_X", "15 to 29", value=17.5),
            seen("AGE_X", block="other"),
            seen("AGE_OLD", "of old"),
            seen("AGE_15-24", "15 to 24"),
            changed_blocks=[HOLDER],  # as on the next days: only the rows of this block are replaced
        )

        cases.same(
            "S-DIM-034-3",
            "a name in one block names no code of another, and a code is counted once",
            found=lambda: (lists.member("AGE_X", "other")["is_inferred"], lists.counted("ilostat", "age")),
            expected=(True, "2"),
        )
        names = ("source_system", "kind", "not_matched", "codes")
        cases.same(
            "S-DIM-034-3",
            "the description file",
            found=lambda: described(product, "unmatched_code", "report", names, [], 3 * 200),
            expected="complete",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
