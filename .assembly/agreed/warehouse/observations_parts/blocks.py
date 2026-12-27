"""The blocks of a source in the order in which they are loaded, and the tables they go into.

Moved here from warehouse/observations.py by FACTS-001.
Holds, unchanged: ENTITY, table_ids, fact_frequencies, statistical_subjects, fact_names, gold_block, fact_state,
fact_tables, create_retried, evolve, LEGACY_COLUMNS, ensure_fact, ensure_table, ROW_GROUP, SWAP_WAIT_SECONDS,
load_swapped, dbt_table_files, table_rows, silver_blocks, scan_local, blocks_of, MAP_DIGEST, expected_area,
remapped_blocks, POLISH_REGION_KEYS, REGION_KEYS, area_group, without_geography, PROBE_FILES, load_order,
recipe_of_file.
"""

from pathlib import Path

WAREHOUSE = Path(__file__).resolve().parents[1]
SUBJECT_AREAS = WAREHOUSE / "seeds" / "subject_area.csv"
GOLD_SHAPE = WAREHOUSE.parent / "ops" / "gold_shape.yaml"
