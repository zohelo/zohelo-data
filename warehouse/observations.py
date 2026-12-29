#!/usr/bin/env python3
"""Gold observations of a big source, one block at a time (docs/gold-coverage.md, owner direction O36).

Every loaded Silver block of the source (Eurostat: a dataset; GUS BDL: a subgroup; a source whose Silver
is dbt tables: a table) is put into Gold by rule, without an activation list: the block's Silver files go
through the source's build stage
(warehouse/entity/gold_<source>_*.sql, the common observation shape) and projections shared
by all sources (gold_observations.sql, gold_series.sql, gold_measures.sql, gold_geography.sql, and the source
combination dimension of the block, gold_breakdown*.sql: Gold redesign P3, #3649). Gold holds exactly one
file per block in each table, as Silver does (design #875):

  04_gold/<source>/<table>/<block>/<recipe>.<content>.parquet   gold.<source>_observations | _series |
                                                                  _measures | _geography | _breakdown |
                                                                  _breakdown_slot | _breakdown_member
  04_gold/<source>/<fact>/<block>/<recipe>.<content>.parquet    gold.fact_<subject_area>_<frequency>

Subject facts (Gold redesign P4, #3665, choice 4): the block's rows take the fact projection (FACT_COLUMNS: the
natural keys, the surrogate keys poc_sk computes in dbt, gold_block = rule:<source>:<block>), sorted by FACT_SORT.
The rows of a measure whose subject area is statistical (seeds/subject_area.csv; the domain of its longest
seed_rows/indicator_subject pattern) and whose frequency has a fact (ops/gold_shape.yaml) go to
gold.fact_<subject_area>_<frequency>, partition gold_block; the others stay in gold.<source>_observations. The block's
_measures row says why (domain_key, subject_area, additivity and its basis, as dim_indicator decides them), and the
pairs measure -> those four values enter the recipe, so a changed list rebuilds the blocks it touches (and moves their
rows between facts: a block's partition is emptied in a fact that no longer holds it). Tables written before P4 are
evolved (columns appended, null in older files).

``<content>`` is a digest of the file's own bytes, so an upload never replaces an object: a key a table
holds is never rewritten (a rebuild after an interrupted run writes new keys), and an existing key
with other bytes stops the run. ``<recipe>`` names what the file was made from: the block's Silver
files (their names carry the Landing SHA-256 and the Silver model), the Gold SQL, and the mapping of
the geography codes and the promoted breakdown codes the block holds. A block is rebuilt only when its recipe
changed: a new source version rebuilds that block, a changed rule rebuilds every block, a changed row of
gold_stage.map_geography rebuilds the blocks that hold that code (gold.<source>_geography lists each block's codes),
a changed row of gold_stage.map_sex or map_age the blocks that hold that code (gold.<source>_breakdown_member), and a
block that left Silver leaves Gold. What Gold holds is read from the tables' file lists; data is read
only to find the blocks a changed map touches. The tables are committed separately (the subject facts
and the other tables side by side, _measures last); a block counts as built only when all of them hold
the same recipe, so a run that stops between the commits rebuilds the block next time. A
gold.<source>_series table written before P3 keeps its JSON columns (LEGACY_COLUMNS, null in the files
written since) until P3 PR 5 drops them.

Limits of a run (decision D35; these replace the #822 row ceilings, which are for dbt models): the
time budget; a block estimated to need more than the time left waits for a run with enough; at most
MAX_REMOVE_SHARE of the blocks held may be removed in one run, so a partial Silver listing cannot empty
Gold (above it nothing is removed and the run fails).

The grain is checked on every block before it is accepted: one row per series_key × date_key, and one breakdown_sk
per breakdown text of each dataset of the block (gold_breakdown_combinations.sql; the dataset is the block, or a finer
part of it the source declares, DATASET_MARK), so the combination key is as fine as series_key.
measure_key begins with the source and the block, so a duplicate can only occur inside one block
and the per-block check covers the whole table. A block that breaks the grain or yields no rows is
rejected (gold.observations_rejected, keyed by its recipe and the geography map) and never loaded in
part; the block keeps the version Gold already holds, if any, and stays listed as rejected. A block
without rows whose every row with a value sits on a period the calendar cannot place is recorded there
too, under the same key, as an explained exclusion (error `excluded: `, #3689), reported apart. A block
that fails for another reason (storage, memory) is tried once more alone with the full memory limit,
then reported and retried by the next run. Work runs in parallel processes; finished blocks are committed in chunks,
so a run that stops resumes where it stopped. Prints one JSON result line, with the series of the built blocks by the
age and sex match of their breakdown (exact, broader, narrower, partial, unmapped, conflict; none: no such slot), and
where the commits' time went: per table, seconds by phase of entity_tables.replace in total and per commit, the data
files added and deleted and the manifests held (commit_phases, also in notices of their own: #3687).

Load order (owner decision O43): blocks that hold Polish regions, then blocks that hold Poland, another
country or an aggregate such as the EU, then the rest; smaller blocks first within a group. The group of a
waiting block comes from the geography codes of its Silver files (one column, read once per run for the
blocks to build): the structure messages Eurostat publishes name one GEO code list for all datasets, not
the codes of each. A block whose group nothing decided (no geography column, as GUS DBW, or not read in time) is
ordered with the countries and reported under "group not read", never as countries.

The Pipeline activity ``gold.observations`` (run.py) calls ``activity``: a run that reaches its time budget
ends green with a warning and the next run continues; a run without a filter only continues a load (Gold
already holds a block of the source), so the first load of a source is started by hand, with a filter.
Every run ends with a coverage annotation: series in Gold over loaded series.
"""

from __future__ import annotations

from pathlib import Path

from warehouse.observations_parts.blocks import ROW_GROUP as ROW_GROUP
from warehouse.observations_parts.blocks import dbt_table_files as dbt_table_files
from warehouse.observations_parts.blocks import ensure_fact as ensure_fact
from warehouse.observations_parts.blocks import fact_frequencies as fact_frequencies
from warehouse.observations_parts.blocks import fact_names as fact_names
from warehouse.observations_parts.blocks import fact_tables as fact_tables
from warehouse.observations_parts.blocks import load_swapped as load_swapped
from warehouse.observations_parts.blocks import recipe_of_file as recipe_of_file
from warehouse.observations_parts.blocks import scan_local as scan_local
from warehouse.observations_parts.blocks import statistical_subjects as statistical_subjects
from warehouse.observations_parts.blocks import table_ids as table_ids
from warehouse.observations_parts.blocks import table_rows as table_rows
from warehouse.observations_parts.commit import COMMIT_EVERY as COMMIT_EVERY
from warehouse.observations_parts.commit import COMMIT_THREADS as COMMIT_THREADS
from warehouse.observations_parts.commit import MAX_REMOVE_SHARE as MAX_REMOVE_SHARE
from warehouse.observations_parts.commit import MIN_REMOVABLE as MIN_REMOVABLE
from warehouse.observations_parts.commit import run
from warehouse.observations_parts.settings import FACT_COLUMNS as FACT_COLUMNS
from warehouse.observations_parts.settings import FACT_PARTITION as FACT_PARTITION
from warehouse.observations_parts.settings import FACT_SORT as FACT_SORT
from warehouse.observations_parts.settings import SOURCES as SOURCES
from warehouse.observations_parts.settings import TABLES as TABLES
from warehouse.observations_parts.work import DATASET_MARK as DATASET_MARK
from warehouse.observations_parts.work import IO_THREADS as IO_THREADS
from warehouse.observations_parts.work import fetch as fetch
from warehouse.observations_parts.work import split_rows as split_rows
from warehouse.observations_parts.work import upload_new as upload_new
from warehouse.observations_parts.work import worker_catalog_calls as worker_catalog_calls
from warehouse.observations_parts.work import worker_client as worker_client

MODELS = Path(__file__).parent / "entity"


def main(argv=None) -> int:
    """Command line: 0 when every block is built, 2 when blocks are left or a removal was refused."""
    return 0 if run(argv)["result"] in ("complete", "not_started") else 2


def activity(source: str, minutes: float, block_filter: str = "") -> int:
    """The Pipeline activity ``gold.observations``. ``block_filter``: block ids or globs, comma separated;
    `*` is every block; empty continues a load that was started and never starts the first one. A run that
    reaches its time budget is not a failure: its blocks are committed and the next run continues (0, with a
    warning annotation). Failed blocks or a refused removal fail the run (2)."""
    argv = ["--source", source, "--minutes", f"{max(minutes, 5):.0f}"]
    patterns = [part.strip() for part in block_filter.replace(" ", ",").split(",") if part.strip()]
    if not patterns:
        argv.append("--continue-only")
    elif "*" not in patterns:
        argv += ["--only", *patterns]
    return 0 if run(argv)["result"] in ("complete", "not_started", "incomplete_time_budget") else 2


if __name__ == "__main__":
    raise SystemExit(main())
