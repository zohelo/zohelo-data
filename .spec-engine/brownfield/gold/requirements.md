# Gold and publishing: baseline requirements (draft)

Module: how Silver becomes the shared model and the published files. Scope: `warehouse/models/gold*`,
`warehouse/semantic_models/`, `warehouse/{facts,observations,semantic,publish,publish_v2}.py`,
`warehouse/published/`, `warehouse/seed_rows/`. The model itself is `docs/model.md` and the file contract
`docs/published.md`; neither is repeated here.

Tags and "Enforced by" as in `../source-definition/requirements.md`. Counts are in `inventory.md` and `gaps.md`;
they come from the files. Nothing was built or queried for this audit.

## GP-01 One common shape per observation `observed`
- Given a statistical source
- When it enters Gold
- Then it goes through one build stage with the common columns and shared dimensions

Evidence: `docs/playbook.md` step 7, `docs/model.md`. Enforced by: `repo_check` (`gold_blocks`), dbt tests.

## GP-02 One value per series and period `observed`
- Given the facts
- When they are built
- Then no series has two values for one date, and a duplicate fails the build

Evidence: `warehouse/tests/fact_grain*.sql`, `warehouse/facts.py`. Enforced by: tests and writer.

## GP-03 Values as published, never mixed `observed`
- Given values of different sources or units
- When they are stored or published
- Then each is kept as published; only pure scale is converted, never currencies or bases

Evidence: `docs/model.md` "Fact kinds", `docs/published.md` "Units" (D33). Enforced by: `warehouse/kpi.py`, warning test.

## GP-04 No licence, no publication `observed`
- Given a source whose licence is unresolved or missing
- When files are published
- Then none of its numbers is in them

Evidence: `docs/published.md` "Licence gate" (O37), `publish.py` `licence_gated()`. Enforced by: code.
106 of 306 KPIs have no mapped source with a settled licence (`gaps.md` K6).
Owner, 22 Dec 2026 (`confirmed`): a licence is settled when a website needs the indicator.

## GP-05 Published files are checked `observed`
- Given a published file
- When it is written
- Then JSON files are checked against their schema, and latest values are read back against Gold

Evidence: `publish.py` `schema_checked()`, `docs/published.md` "Who checks what". Enforced by: code. Parquet, calendar
and map files have no such schema check on writing (`inferred` from the calls found).

## GP-06 Draft indicators are marked `observed`
- Given a KPI
- When it is published
- Then the newer contract (v2) includes it whatever its status, marked `draft` or `published`; v1 includes only `published`

Evidence: `docs/published.md` (O37), `publish.py`. 299 of 306 KPIs are `draft`. What a KPI needs to become
`published` is not written down (`inferred`).
Owner, 22 Dec 2026 (`confirmed`): a script works it out from K1 to K6 (#3733).
