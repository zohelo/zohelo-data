# Loading into Bronze: baseline requirements (draft)

Module: how Landing files are loaded into Bronze, then moved to the Archive and pruned. Scope: `ingestion/to_bronze/`,
and `ingestion/common/{bulk_bronze,bronze_files,entity_tables,databank_bronze,lineage,archive,retention}.py`.

Tags and "Enforced by" as in `../source-definition/requirements.md`. Counts are in `inventory.md` and `gaps.md`;
they come from declarations and code. Nothing was run for this audit.

## BR-01 Load and verify `observed`
- Given a source with files in Landing
- When its loading runs
- Then `bronze.load` loads what Bronze lacks and `bronze.verify` compares Landing with Bronze

Evidence: every declaration's `activities`. Enforced by: `run.py plan`.

## BR-02 Source-shaped, no interpretation `inferred`
- Given a source record
- When it is loaded
- Then it is one Bronze row with values kept as text, plus the raw file's SHA-256, version and ingestion time
- And casting and meaning are left to Silver

Evidence: `docs/landing.md`, `docs/playbook.md` step 3, `bulk_bronze.py` `provenance()`. Enforced by: nothing.
Whether all 148 loaders keep values as text was not checked.

## BR-03 The receipt is checked before loading `observed`
- Given a Landing or Archive file
- When a loader reads it
- Then its size and SHA-256 must match the receipt, or the run fails

Evidence: `bulk_bronze.py` `read_raw()`. Enforced by: code (shared loader; other loaders not checked).

## BR-04 Nothing is loaded twice `observed`
- Given a file already loaded or rejected
- When the load runs again
- Then nothing is appended

Evidence: `bulk_bronze.py` `load()`, `bronze_files.py` `loaded_hashes()`. Enforced by: code; `bronze.verify` warns on duplicates.

## BR-05 A file that cannot be decoded is rejected with a reason `observed`
- Given a file with an unknown layout or a decoding error
- When it is loaded
- Then it is recorded in the source's rejected-files table and no rows are guessed

Evidence: `bulk_bronze.py` `load()`, `bronze_files.py` `record_rejections()`. Enforced by: code.
A load with rejected files still ends successfully (`observed`).

## BR-06 Verification proves completeness `observed`
- Given the newest Landing files
- When `bronze.verify` runs
- Then each is in Bronze or rejected with a reason (stated rule, `docs/playbook.md`)

Evidence: `ingestion/common/lineage.py` `main()`, used by 136 sources. **The code does not enforce the rule**: it counts
`latest_unexplained` and prints it, but only superseded versions left in Bronze make the step fail.
Owner, 22 Dec 2026 (`confirmed`): the step must fail in that case (#3720).

## BR-07 One version or all versions, declared `observed`
- Given a new version of a file
- When it is loaded
- Then Bronze keeps only the latest version, or every version for an accumulating source

Evidence: `bronze_latest_only`, `all_versions`, entity tables. Enforced by: `bronze.verify`.

## BR-08 Landing is emptied only after proof `observed`
- Given a file Bronze holds
- When `landing.archive` runs
- Then it is copied to the Archive, the copy is verified, and only then it is deleted from Landing

Evidence: `ingestion/common/archive.py`, `docs/landing.md`. Enforced by: code.
