# Shared definitions: baseline requirements (draft)

Module: what several layers use: `warehouse/{seeds,tests,macros,dimensions}/` and the package marker in `ingestion/`.
Tags and "Enforced by" as in `../source-definition/requirements.md`. Counts are in `inventory.md` and `gaps.md`.

## SH-01 Shared lists are seeds `observed`
- Given a list used by several models
- When it changes
- Then it changes in one seed file, and the build checks it

Evidence: `warehouse/seeds/`, `_seeds.yml`. Enforced by: dbt. 3 seeds are not described (`gaps.md` E1).

## SH-02 Rules of the data are tests `observed`
- Given a rule that must hold in the data
- When the models are built
- Then a test checks it, and its file says what it checks

Evidence: `warehouse/tests/`. Enforced by: the build.

## SH-03 The dimension registry `observed`
`warehouse/dimensions/` holds 40 files, all `draft`. Their README says nothing is built and no code reads them.
Both are out of date: Gold is built, `warehouse/catalog.py` publishes these files in the data catalog, and a change
in them counts as a code change for the next build (`warehouse/changed.py`). Whether they are the definition of the
dimensions, beside `docs/model.md` and the dbt models: owner, 22 Dec 2026 (`confirmed`): retire them (#3748).
