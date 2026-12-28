"""Scenario check of EXPL-018: the list of all measures as one light file.

Written by the architect before the code. The names of warehouse/explorer/measures_file.py and every name of a line are
agreed in .assembly/agreed/warehouse/explorer/measures_file.py. What the coder also has to know:

    measures()  connection is r2.catalog() (from ingestion.common import r2). Texts come from meta.catalogue_entry
                (.assembly/agreed/warehouse/catalogue/entries.py): name_en, name_pl, unit, publisher, and
                subject, of which only the part before the first "." is kept ("labour.employment" is "labour").
      a measure  one line per row of gold.dim_indicator that is not is_special; "id" is its measure_key. "frequency":
                 the finest of `frequencies` ("|A|M|"), in the order H, D, W, M, Q, S, A. "areas": the members of its
                 row "geography" in gold.measure_dimensions, country to "country", wojewodztwo to "voivodeship", powiat
                 to "county", gmina to "commune", in this order, all others left out. "firstYear" and "lastYear" from
                 first_date and last_date. "table": "gold.fact_<subject_area>_<word>", the word of the frequency from
                 subject_fact_frequencies of ops/gold_shape.yaml.
                 "ways" and "reason" from adding_up.rule(source_system, measure_key, unit_key): ["sum"] when areas may
                 be added, else []; the reason with a capital letter and a full stop, "" stays "".
                 "public": terms_for.terms_for(source_system, block_id) is not None.
                 "keys": {measure_key: {"publisher", "unit", "checked"}}; checked is freshness.newest in the details of
                 the entry "source:<source_system>", "" when it is not known.
                 "block": the id when it has only letters a to z and A to Z, digits, "_", "-", "." and ":"; else the
                 first 16 signs of the sha256 of the id.
      a KPI      one line per entry of the kind kpi whose details say "status": "published"; "id" is its key. Its
                 measures are those of gold.bridge_kpi_measure, the ones of the first name in "sources" of its details
                 first: frequency, table, ways and reason are those of the first; areas are those of all; the years go
                 from the first to the last of all; public only when all are; keys holds all of them. A KPI without a
                 measure in gold.dim_indicator has no line.
      order      KPIs first, then by name_en (name_pl when it is empty), then by id.
    main()      Writes content(measures(r2.catalog()), now, everyone) to FILE as plain JSON (ensure_ascii=False, no
                blanks between the parts, ContentType "application/json") with r2.storage_client() to the bucket
                STORAGE_LAKEHOUSE_BUCKET_NAME. now is the present time in UTC when left out. With 1,000,000 bytes or
                more after gzip.compress() it writes nothing, prints "::error::measures: 1.2 MB, not written" and
                answers 1.
    Call the other programs through their modules, so that the proof can put its own answers there:
    from ops.access import terms_for; from warehouse.kpi_rules import adding_up.

warehouse/explorer/steps.yaml:
    explorer.measures_file: {run: "warehouse.explorer.measures_file:main", after: catalogue.entries}
warehouse/explorer/__init__.py holds one line that says what the folder is for.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.explorer_gold import BIRTHS, KPI, NEWEST, PRICE, RATE
from ops.proof.worlds.explorer_measures_file import lines, one

PROVES = ["warehouse/explorer/measures_file.py", "warehouse/explorer/steps.yaml"]


def main() -> int:
    """All scenarios of EXPL-018."""
    cases = Cases()

    cases.same(
        "S-EXPL-018-2",
        'terms open: "public": false',
        found=lambda: {line["id"]: line["public"] for line in lines()},
        expected={KPI: True, BIRTHS: True, RATE: True, PRICE: False},
    )

    def left_out() -> str:
        before, after = lines(), lines(everyone=True)
        same = after == [line for line in before if line["public"]] and len(after) == len(before) - 1
        return "marked lines left out" if same else f"{after}"[:300]

    cases.same("S-EXPL-018-3", "public: true", found=left_out, expected="marked lines left out")

    def order() -> str:
        found = [line["id"] for line in lines()]
        return "KPIs first" if found == [KPI, BIRTHS, PRICE, RATE] else f"{found}"

    cases.same("S-EXPL-018-4", "the order", found=order, expected="KPIs first")
    cases.same(
        "S-EXPL-018-4",
        "a KPI stands on its measures, a draft has no line",
        found=lambda: [
            one(KPI)[name] for name in ("kpi", "subject", "table", "firstYear", "lastYear", "block", "keys")
        ],
        expected=[
            *(True, "labour", "gold.fact_labour_market_annual", 2024, 2026, KPI),
            {RATE: {"publisher": "GUS", "unit": "percent", "checked": NEWEST}},
        ],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
