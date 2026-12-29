# GUGiK PRNG, state register of geographical names (`gugik_prng`)

**Built (12 Nov 2026, register PL-ENV-002, #2971).** Route: the national part of the register as two packages on
`opendata.geoportal.gov.pl/prng/` (localities `PRNG_MIEJSCOWOSCI_XLSX.zip`, physiographic objects
`PRNG_OBIEKTY_FIZJOGRAFICZNE_XLSX.zip`, about 23 MB each), the links the "Dane do pobrania" WMS GetFeatureInfo of the
PRNG page returns; declared as files of the shared `bulk_file` pattern (no extractor code). Entity = one package,
version = Last-Modified, written only when the SHA-256 changed; restart unit one file. Bronze `bronze.prng_names`
(`ingestion/to_bronze/gugik_prng/load.py`, DuckDB `read_xlsx`): one row per sheet row, every attribute as text, the
export date the package names; a package whose header, sheet or row count is not the declared layout is rejected
into `bronze.prng_rejected_files`. Silver `silver.prng_objects` (one row per PRNG identifier: names, status, category,
kind, SIMC id, territory and coordinates as published, decimal latitude and longitude of a main point) and
`silver.prng_object_gminas` (object × TERYT gmina code). Gold block `gold_stage.build_gugik_prng`, registered in
`warehouse/macros/sources/gugik_prng.sql`: counts of named objects in Poland and in each voivodeship, powiat and
gmina of a published point (main point, or the start and end points of a linear object) (localities by kind, physiographic objects by category), daily at the export date;
KPI `localities` (draft). Monthly check (the 5th). Licence: "Dane są dostępne bezpłatnie i do dowolnego
wykorzystania" (PRNG page), attribution "Źródło: GUGiK, PRNG". Left out: the world-names part (`PRNG_SWIAT_*.zip`)
and the GML/SHP twins of the same records.

Gold list `gold.dim_gugik_prng_object` (#3531): one row per named object, keyed by `prng_id`, at the newest copy of
each package; every Silver attribute as published (geographic names are the register's content; it holds no data on
persons). `gmina_key`, `powiat_key` and `voivodeship_key` are `TERC:<code>` keys from the gmina codes the register
publishes for the object's points (the main point, or the start and end points of a linear object): a level gets a
key only when all points agree on one code; otherwise, and for an object without a gmina code, it is `_Z`
(`gmina_count` tells the two apart). Mapped through the `gugik_prng` rows of `gold_stage.map_geography`. This is the
register's Gold coverage (docs/gold-coverage.md): every loaded named object is in Gold; no observation is invented.
The object × gmina list stays in `silver.prng_object_gminas`.
