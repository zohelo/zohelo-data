# Silver: baseline requirements (draft)

Module: how Bronze is cleaned into typed Silver tables. Scope: `warehouse/models/silver/`, the Silver entity models in
`warehouse/entity/` (not `gold_*.sql`), `warehouse/entity.py`, their tests and the loaders that apply them.

Tags and "Enforced by" as in `../source-definition/requirements.md`. Counts are in `inventory.md` and `gaps.md`;
they come from the files. Nothing was built or queried for this audit.

## SI-01 Newest version per entity `inferred`
- Given several landed versions of an entity
- When Silver is built
- Then it holds the newest one, unless the source accumulates

Evidence: `docs/playbook.md` step 5, `bronze_latest_only`. Enforced by: Bronze (one version per entity). The SQL of
every model was not read.

## SI-02 Typed values, source codes kept `observed` (rule) + `inferred` (coverage)
- Given Bronze text values
- When Silver is built
- Then numbers and dates are typed, codes are resolved to labels and kept as published
- And mapping to shared dimensions waits for Gold

Evidence: `docs/playbook.md` step 5, `warehouse/entity/bdl_observations.sql`. Enforced by: nothing.

## SI-03 One row per grain `observed`
- Given a Silver table
- When it is built
- Then no two rows share its grain, and a duplicate fails the build or rejects the entity

Evidence: `docs/playbook.md` step 5, `warehouse/entity.py`. Enforced by: dbt tests, `unique_key` in loaders.
On 22 Dec 2026 the 9 tables that had no check held no repeated rows (opendata and the small tables in full, DBW and Eurostat
on a sample of files). The Eurostat loader checks datasets of up to 30 million rows; a larger one does not fit in memory.

## SI-04 Keys are never empty `observed`
- Given a key column
- When the table is built
- Then an empty value fails the build or rejects the entity

Evidence: `_<source>.yml` tests, `not_null` in loaders. Enforced by: tests. Which columns are keys was not checked.

## SI-05 Traceable to the raw file `observed`
- Given a Silver row
- When its origin is asked
- Then `raw_sha256` leads to the Landing file

Evidence: `docs/playbook.md` step 5 (`not_null` on `raw_sha256`). 35 tables do not carry it (`gaps.md` S4).
Owner, 22 Dec 2026 (`confirmed`): every Silver table carries it; added when a table is changed.

## SI-06 Documented grain `observed`
- Given a Silver table
- When someone reads its description
- Then it says what one row is

Evidence: `docs/playbook.md` step 5. 29 tables have no wording for it (`gaps.md` S5). Enforced by: nothing.

## SI-07 Bounded rebuild `observed`
- Given a model
- When it rebuilds
- Then it is within its row ceiling, or incremental or per entity

Evidence: `full_rebuild:`, `warehouse/entity.py`. Enforced by: `repo_check` and the build.
