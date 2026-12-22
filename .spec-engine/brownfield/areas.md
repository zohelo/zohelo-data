# zohelo-data: which areas have a baseline

28 areas from the scripted area map: 12 done, 6 partly, 10 open (22 Dec 2026). Done means a module under
`.spec-engine/brownfield/` specifies it; it does not mean every file was read or every gap closed.

| Area | Files | State | Module or note |
|---|---|---|---|
| `ingestion/common` | 20 | done | fetching, loading, operations |
| `ingestion/register` | 218 | done | source-definition |
| `ingestion/sources` | 148 | done | source-definition |
| `ingestion/to_bronze` | 284 | done | loading |
| `ingestion/to_landing` | 136 | done | fetching |
| `ops` | 31 | done | operations |
| `warehouse/entity` | 101 | done | silver, gold |
| `warehouse/models` | 930 | done | silver, gold |
| `warehouse/published` | 37 | done | gold |
| `warehouse/seed_rows` | 861 | done | gold |
| `warehouse/semantic_models` | 190 | done | gold |
| `warehouse` | 19 | done | gold, silver, operations |
| `(root)` | 12 | partly | run.py in operations; project rules open |
| `.github` | 57 | partly | workflows in operations; backlog files open |
| `docs/sources` | 148 | partly | linked from source-definition, not checked file by file |
| `warehouse/macros` | 251 | partly | not read as a module |
| `warehouse/seeds` | 21 | partly | licence, source and unit lists only as used by publishing |
| `warehouse/tests` | 280 | partly | used as evidence in silver and gold |
| `.claude` | 11 | open | AI working rules |
| `docs/architecture` | 1 | open | project documents |
| `docs/domains` | 6 | open | project documents |
| `docs/standards` | 9 | open | project documents |
| `docs` | 16 | open | project documents |
| `ingestion` | 1 | open | one empty package file |
| `portal/app` | 169 | open | data portal |
| `portal/worker` | 1 | open | data portal |
| `portal` | 4 | open | data portal |
| `warehouse/dimensions` | 41 | open | shared dimension definitions |
