# Source definition: architecture notes

Only `observed` facts, plus marked inferences.

- Two layers of definition (`observed`): the register is research and status (218 files); the declaration is what
  runs (148 files). They are joined by `source_system`.
- Three definition files outside the two folders complete a source (`observed`): `warehouse/seed_rows/source/`,
  `warehouse/seed_rows/licence/`, `docs/sources/<source>.md`.
- Readers (`observed`, full list in `inventory.md`): `run.py` (plan, authorisation, checks),
  `ingestion/common/scheduler.py` (schedules), `warehouse/declared.py` (Gold lists, ceilings),
  `ops/repo_check.py` (consistency), `ops/backlog_sync.py` (issues from the register), `warehouse/publish.py`
  (licence gate through the seeds).
- Validation is split (`observed`): declaration shape in `run.py`, cross-file consistency in `ops/repo_check.py`.
  Both run in the single `check` job or locally. There is no JSON schema for either file type.
- Tests (`observed`): no committed tests; `AGENTS.md` says not to restore removed tests. The owner confirmed on 22 Dec 2026 that the existing
  check is extended to keep the specs true, with no test suite (Q7, #3710).
- (`inferred`) The declaration is the stable contract between ingestion and the warehouse; the register is the
  product backlog of sources.
