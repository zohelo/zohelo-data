# zohelo-data: which areas have a baseline

28 areas from the scripted area map: 9 done, 6 partly, 13 open (22 Dec 2026). Done means a module under
`.spec-engine/brownfield/` specifies it; it does not mean every file was read or every gap closed.

| Area | Files | State | Module or note |
|---|---|---|---|
| `ingestion/register` | 218 | done | source-definition |
| `ingestion/sources` | 148 | done | source-definition |
| `ingestion/to_bronze` | 284 | done | loading |
| `ingestion/to_landing` | 136 | done | fetching |
| `warehouse/entity` | 101 | done | silver, gold |
| `warehouse/models` | 930 | done | silver, gold |
| `warehouse/published` | 37 | done | gold |
| `warehouse/seed_rows` | 861 | done | gold |
| `warehouse/semantic_models` | 190 | done | gold |
| `docs/sources` | 148 | partly | linked from source-definition, not checked file by file |
| `ingestion/common` | 20 | partly | download, load, archive and retention helpers done; scheduler, reporting and storage access open |
| `warehouse` | 19 | partly | facts, observations, semantic and publish in gold; entity.py in silver; build, queue, catalogue and change detection open |
| `warehouse/macros` | 251 | partly | not read as a module |
| `warehouse/seeds` | 21 | partly | licence, source and unit lists only as used by publishing |
| `warehouse/tests` | 280 | partly | used as evidence in silver and gold |
| `(root)` | 12 | open | run.py and project rules |
| `.claude` | 11 | open | AI working rules |
| `.github` | 57 | open | pipelines and backlog |
| `docs` | 16 | open | project documents |
| `docs/architecture` | 1 | open | project documents |
| `docs/domains` | 6 | open | project documents |
| `docs/standards` | 9 | open | project documents |
| `ingestion` | 1 | open | one empty package file |
| `ops` | 31 | open | platform operations |
| `portal` | 4 | open | data portal |
| `portal/app` | 169 | open | data portal |
| `portal/worker` | 1 | open | data portal |
| `warehouse/dimensions` | 41 | open | shared dimension definitions |
