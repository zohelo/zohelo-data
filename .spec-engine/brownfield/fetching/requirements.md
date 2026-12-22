# Fetching: baseline requirements (draft)

Module: how source data is downloaded and stored in Landing. Scope: `ingestion/to_landing/` (including the shared
`patterns/`), and the family and write helpers `ingestion/common/{landing_write,gus_publications,report_lists}.py`.
Loading into Bronze, and the Archive and retention steps that run after it, belong to the loading module. The
definition of a source is in `../source-definition/`.

Tags and "Enforced by" as in `../source-definition/requirements.md`. Counts are in `inventory.md` and `gaps.md`;
they come from reading the code, not from running it. No extractor was run for this audit.

## FE-01 Three steps per source `observed`
- Given a source
- When its fetching runs
- Then `landing.inspect` compares Landing with the provider, `landing.extract` downloads what is missing or changed and `landing.verify` checks what was stored

Evidence: `run.py` `ORDER` and `implemented()`, `ingestion/to_landing/patterns/bulk_file.py` `main()`. Enforced by:
`run.py plan` (a listed step must be implemented). Four sources lack one of the three (`gaps.md` F1).

## FE-02 Raw files in one layout with a receipt `observed`
- Given a downloaded file
- When it is stored
- Then it lands under `01_landing/<source>/<snapshot|delta>/<data|metadata>/<entity>/<version>__<ingested>.<ext>`
- And a receipt written after it records SHA-256, size, source URL and both times

Evidence: `docs/landing.md` "Layout", `bulk_file.py` `put_landed()`. Enforced by: `landing.verify` (per source) and
`bronze.verify`.

## FE-03 Exact bytes, with declared reductions `observed`
- Given a provider's file
- When it is stored
- Then the bytes are the provider's own
- And where a declaration or a recorded decision says so, only the allowed part is stored (news headlines, OpenStreetMap tag counts)

Evidence: `docs/landing.md`, `bulk_file.py` `reduce_file()`, decision O49, `docs/topics.md`. Enforced by: nothing.

## FE-04 Nothing is overwritten or stored twice `observed` + `inferred`
- Given a file already in Landing
- When the provider's bytes are unchanged
- Then nothing new is written
- And changed bytes land as a new version beside the old one

Evidence: `bulk_file.py` `load_file()` (compares the newest SHA-256, then writes a key with the download time);
`ingestion/common/landing_write.py` `put_new()` (refuses a key with other bytes). Enforced by: the storage client
(`ingestion/common/r2.py` `create_only_landing`): every write under `01_landing/` is create-only, so R2 refuses an
existing key. The one deliberate rewrite (`reduce:` in `bulk_file.py`) names the version it replaces (`IfMatch`).

## FE-05 Every write is checked `observed`
- Given an upload
- When it finishes
- Then size and SHA-256 of the stored object are compared with the download and a difference fails the run

Evidence: `bulk_file.py` `put_landed()`, `landing_write.py`. Enforced by: code.

## FE-06 Polite, identified access `observed` (rule) + `inferred` (coverage)
- Given a request to a provider
- When it is sent
- Then it carries the platform's User-Agent, requests run one at a time within the provider's limits
- And a refusal by robots.txt, bot protection or TLS is not gone around

Evidence: `docs/playbook.md` step 1, decision O44, `bulk_file.py`, `report_lists.py` `Reader`. Enforced by: nothing.
The User-Agent text is defined 20 times in the code, in four variants (`observed`). 5 sources check robots.txt
automatically (`observed`); for the others the check, if any, was done once by a person or agent (`inferred`).

Owner, 22 Dec 2026 (`confirmed`): sources that read web pages check robots.txt automatically. Done: `reads_pages: true` in
the declaration makes Landing check every request (`ingestion/common/robots.py`, #3716).

## FE-07 Failures are bounded and visible `observed`
- Given a failed request
- When the error is temporary (network, 408, 429, 5xx)
- Then it is retried a limited number of times
- And any other 4xx fails at once and the run reports it

Evidence: `bulk_file.py` `download()` (`RETRIES`, `RETRY_STATUSES`), `report_lists.py` `Refused`. Enforced by: code.
Own extractors each implement this themselves; their retry rules were not compared (`observed`: not checked).

## FE-08 Secrets by name only `observed`
- Given a provider that needs a key or login
- When the source is declared and run
- Then the value comes from a `SOURCE_*` environment variable and never from the repository

Evidence: `ingestion/to_landing/ceidg/extract.py`, `gus_bdl/api.py`, the secret scan in the `check` job. Enforced
by: secret scan.

## FE-09 Manual drops `observed`
- Given a provider that refuses the runners
- When the owner downloads the files and uploads them to the drop folder
- Then they are landed in the normal layout without contacting the provider

Evidence: `docs/landing.md` "Manual drops", `patterns/manual_drop.py`, decision D43. Enforced by: code.

## FE-10 Shared pattern before own code `observed`
- Given a new standard source
- When it is built
- Then it needs only its declaration and register entry, on a shared pattern

Evidence: `docs/landing.md` "Common ingestion framework" (stated goal), `patterns/bulk_file.py`. Today 67 of 148
sources use it and 81 have their own code; `put_new` is written 9 times (`observed`). Enforced by: nothing.
Owner, 22 Dec 2026 (`confirmed`): this applies to new sources and to sources being changed.
The design text still says every source has its own extractor (`observed`: out of date).
