# Shared definitions: baseline requirements (draft)

Module: what several layers use: `warehouse/{seeds,tests,macros}/` and the package marker in `ingestion/`.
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

## SH-03 No separate dimension registry `confirmed`
The draft dimension files were retired (owner, 22 Dec 2026, `confirmed`, #3748): `docs/model.md` and the dbt models
are the definition.
