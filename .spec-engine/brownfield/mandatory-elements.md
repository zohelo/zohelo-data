# Mandatory elements

Owner approach, 22 Dec 2026 (`confirmed`): for new and existing work alike, there are mandatory elements that
must be there, whether or not the work is already done. The audit finds where each area stands, what is missing,
and adds the missing elements. The lists below are a proposal (`inferred`) built from the framework
(`AGENTS.md` brownfield mode) and `docs/playbook.md`.

The owner confirmed the list for every data source on 22 Dec 2026, shown as nine plain-language items. Items 1 to 8
are S1 to S8; item 9 ("what we are allowed to publish, recorded in one place") is S9 and S10. S1 to S10 are therefore
`confirmed` as mandatory; the Basis column says how each was known before. The list for every area (A1 to A6) is
still a proposal (`inferred`).

## For every repository and its documents
| # | Element | Basis |
|---|---|---|
| R1 | Each fact is recorded in one place only; everything else links to it | `confirmed` (22 Dec 2026) |

## For every area of the product
| # | Element |
|---|---|
| A1 | An inventory produced by a script |
| A2 | A requirements file: each statement tagged observed, inferred or confirmed, with evidence |
| A3 | For each requirement, the check that fails when it is broken, or an explicit "nothing" |
| A4 | A gap list against the mandatory elements, produced by a script |
| A5 | Open questions recorded with their answers |
| A6 | Links to the issues and documents that already exist, without copies |

## For every data source (definition stage)
| # | Element | Basis |
|---|---|---|
| S1 | Classification: family, KPI flag, short name, domains, status (status to be worked out by script, #3709) | `observed`, enforced |
| S2 | Terms of use recorded (`Terms:`) | `confirmed` mandatory (22 Dec 2026) |
| S3 | A parked source states why | `observed` rule |
| S4 | An onboarded source has a declaration | `observed`, enforced |
| S5 | Extraction strategy stated | `observed` rule |
| S6 | A schedule, or a stated reason why there is none | `observed` rule |
| S7 | Refresh mode and retention stated | `observed`, enforced |
| S8 | Route description (`docs/sources/<name>.md`) | `observed` rule |
| S9 | Source and licence rows used for publication | `observed`, enforced |
| S10 | The licence is recorded only in the publication list (`source.csv`, `licence.csv`); the register links to it | `confirmed` (22 Dec 2026). Not yet true: both records exist (#3708) |


## For every data source (fetching stage, `confirmed` by the owner, 22 Dec 2026)
| # | Element |
|---|---|
| F1 | Inspect, extract and verify steps |
| F2 | Identifies itself to the provider |
| F3 | Retries a failed request a limited number of times |
| F4 | Every web request has a time limit |
| F5 | Stores a receipt with SHA-256 for every file |
| F6 | Certificate checks are never switched off |
| F7 | Never overwrites a stored raw file |
| F8 | New sources, and sources being changed, use the shared pattern or say why not |
| F9 | A source that reads web pages checks robots.txt automatically |

F1 to F6 are measured in `fetching/gaps.md`. F7 holds for every source through the storage client (#3717), F9 through
`reads_pages` and `ingestion/common/robots.py` (#3716). F8 cannot yet be measured reliably from the code. Gap: #3715
(F1, F2).

## For every data source (Bronze stage, `confirmed` by the owner, 22 Dec 2026)
| # | Element |
|---|---|
| B1 | Load and verify steps |
| B2 | Bronze tables named in the declaration |
| B3 | A table for rejected files |
| B4 | The raw file's SHA-256 recorded in Bronze |
| B5 | Latest version or all versions, stated |
| B6 | Loaded files move to the Archive |
| B7 | An Archive retention rule |
| B8 | The verify step fails when a newest file is neither loaded nor rejected (#3720) |

All 148 sources meet B1 to B7 by declaration and code (`loading/gaps.md`). B8 is enforced by the shared check; sources with their own verify were not checked.

## For every Silver table (`confirmed` by the owner, 22 Dec 2026)
| # | Element |
|---|---|
| S1 | A SQL model |
| S2 | Grain checked for duplicates |
| S3 | Key columns checked for empty values |
| S4 | The raw file's SHA-256 (required; added to a table when it is changed) |
| S5 | States what one row is |
| S6 | Row ceiling, incremental or per entity |

Measured in `silver/gaps.md`. Gaps: #3725 (S2, S5); S4 is closed table by table.

## For every Gold table and published KPI (`confirmed` by the owner, 22 Dec 2026)
| # | Element |
|---|---|
| G1 | The table has a description |
| G2 | The table is checked for duplicates |
| G3 | The table has at least one data test |
| K1 | The KPI has a definition in English and Polish |
| K2 | The KPI has a unit |
| K3 | The KPI has a subgroup |
| K4 | The KPI has a mapped source |
| K5 | The KPI has a metric definition |
| K6 | The KPI has a source with a settled licence |

Measured in `gold/gaps.md`. Gaps: #3732 (G1-G3, K5). K6 is settled source by source when a website needs the indicator.
A KPI is published, not draft, when a script finds it meets K1 to K6 (#3733).

## For running the platform (`confirmed` by the owner, 22 Dec 2026)
| # | Element |
|---|---|
| O1 | Every job has a time limit |
| O2 | Every workflow states its permissions |
| O3 | Every source has a schedule or a stated reason |
| O4 | A failed scheduled task raises an alert |
| O5 | Destructive scripts only report unless told to apply |
| O6 | A spending limit is in force before scheduled runs are switched on (not met, #3697) |

O1 to O4 are measured in `operations/gaps.md`. Gap: #3697 (O6).

## For the data portal (`confirmed` by the owner, 22 Dec 2026)
| # | Element |
|---|---|
| W1 | Data routes need a signed-in, allowed account |
| W2 | The API only reads |
| W3 | Lint, type check and build before merge |
| W4 | Accessibility check before merge |

All four are met by the code (`data-portal/gaps.md`).

## For project documents (`confirmed` by the owner, 22 Dec 2026)
| # | Element |
|---|---|
| D1 | Every link inside the repository resolves |
| D2 | Every file under `docs/` can be reached from README, AGENTS or CLAUDE |
| D3 | No paragraph is written in two files |
| D4 | Statements in the working rules match the repository |

D1 to D3 are measured in `documents/gaps.md`; D4 is in `documents/requirements.md` PD-03. No open gap.

## For shared definitions (`confirmed` by the owner, 22 Dec 2026)
| # | Element |
|---|---|
| E1 | Every seed is described |
| E2 | Every singular test says what it checks |
| E3 | No macro is left unused |

Measured in `shared/gaps.md`.
