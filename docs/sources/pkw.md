# PKW election results (`pkw`)

**Built (16 Nov 2026, register PLG-029, #486).** National Electoral Commission (PKW / KBW) result files of each
election site `https://<election>.pkw.gov.pl/<election>/`, declared as 25 files of the shared `bulk_file` pattern (no
extractor code): Sejm 2023, European Parliament 2024 and President 2025 (rounds 1 and 2) as ZIP with one CSV (UTF-8
with BOM, semicolons), the voivodeship assemblies (sejmiki) 2024 as XLSX; counts and per-cent files by voivodeship,
powiat and gmina, and the sejmiki town/country file (Poland).

- **Route.** The "dane w arkuszach" page is a script shell. File names come from the site's bundle
  (`/<election>/j/<stamp>.min.js`, module `csv_links`; samorzad2024 `SamorzadCsvController`); pe2024 and prezydent2025
  add a stamp, `data/csv/<name>_csv.<ts>.zip`, where `ts` is the file's entry in `data/config.blob` (protobuf index,
  directory `csv`). A wrong name or stamp answers the HTML shell with status 200: `format: zip` rejects it, so a
  changed stamp fails `landing.extract` (and needs the declaration updated) instead of landing HTML.
- **Entity and version.** One file; version = Last-Modified; a copy lands only when its SHA-256 changed; restart
  unit one file. The files are static after the official results: monthly check (3rd, 19:20 UTC; slower than O46's weekly maximum, elections are irregular).
- **Bronze.** `bronze.pkw_cells`: one row per non-empty cell (member or sheet, row, column, text), the shape of the
  workbook sources; CSV members read by DuckDB, XLSX by `ingestion/common/xlsx_cells.py`; a file that is not UTF-8,
  has rows of different widths or is not a ZIP is rejected (`bronze.pkw_rejected_files`).
- **Silver.** `silver.pkw_results`: one row per value cell with the election, level, area (TERYT code padded to 6
  digits and cut to the level; abroad, ships and code-less rows kept with `area_kind`), header, measure class
  (turnout, eligible voters, ballots issued, valid and invalid votes, list votes and shares, candidate votes,
  other protocol columns) and the value as published.
- **Gold.** `build_pkw` (blocks `sejm`, `pe`, `sejmik`, `prezydent`; frequency D at the election day;
  `pkw:<type>:<unit>:<measure>`): Poland and voivodeships with every modelled measure (lists and candidates as the
  breakdown), powiats and gminas with turnout (and eligible voters and ballots issued for the President, whose files
  print no turnout). Gminas map by the 6-digit code to the TERC gmina of type 1, 2, 3 or 8; voivodeships without a
  code and the EP 2024 rows of cities with powiat rights by name (`macros/sources/pkw.sql`). `pkw_elections`: one row
  per election and round. Draft KPI `voter_turnout`. Two committees of one name in the sejmiki town/country file
  (`is_ambiguous`: 12 cells, 6 keys) stay in Silver and out of Gold: the file has no column that tells them apart.
- **Left out.** Poland totals of the Sejm, EP and President (no national file is declared; abroad and ships are
  no area, so the voivodeships do not add up to the national result), polling-district files (protocols, about 31,000 rows per
  election), candidate-by-area files of Sejm and EP, districts (okręgi), the Senate, local councils and mayors,
  older elections (`danewyborcze.kbw.gov.pl`, not inventoried) and committee-member files (personal data).
- **Full coverage (#3502, owner decision O36):** every published value of `silver.pkw_results`, every election,
  level, area, protocol column, list and candidate, including the votes per list or candidate by powiat and gmina and
  the abroad and ships rows, goes to the per-block Gold tables (`gold.pkw_observations`, `_series`, `_measures`,
  `_geography`; activity `gold.observations`, D35; rule under "Gold by rule" below). The curated `build_pkw`, its KPI
  and `pkw_elections` stay the KPI layer and are unchanged; each of its rows is a row of the new tables. Dev trial
  46596690360 (production Silver, 1 Dec 2026): 633,203 rows, every Silver cell with a number less the 12
  `is_ambiguous` cells; 552,604 series and 133 measures (protocol columns 101 of them), frequency D, 2023-10-15 to
  2025-06-01; 0 duplicates by series_key x date_key, 0 rejected; 2,974 area codes matched, abroad (95 codes) and ships
  (2) kept as `_X` (14,878 rows); all 21,616 curated rows found with the same value. President 2025, round 2, summed
  over the gmina files: Nawrocki 10,386,173 in Polish areas and 220,420 abroad and on ships, Trzaskowski 9,853,459 and
  383,649.
- **Licence.** Unresolved: PKW and KBW state no reuse terms; internal only (licence gate). Attribution if used:
  "Źródło: Państwowa Komisja Wyborcza".

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)). The Silver table `pkw_results` is one block; its stage is
`warehouse/entity/gold_pkw_build.sql`.

**Measure key.** `pkw:pkw_results:<unit>:<election type>:<measure>@D`, election type `sejm`, `pe`, `sejmik` or
`prezydent`. `<measure>` is Silver's measure class: `turnout`, `eligible_voters`, `ballots_issued`, `valid_votes`,
`valid_votes_pct`, `invalid_votes`, `invalid_votes_pct`, `list_votes`, `list_share`, `candidate_votes`; every other
protocol column (commissions, ballots, envelopes) is its own measure `protocol:<header slug>` (the header as
published, lower case, Polish letters without diacritics, other characters `_`), named by the header. Units are
Silver's: `pct`, `persons`, `votes`, `number` (a protocol column of a per-cent file is `pct`), each with a `unit_map`
row of the source. The period is the election day (frequency D); the President's two rounds are two dates of the same
measures, and each election type has its own measures, so a measure_key has one frequency.

**Geography and breakdown.** The area is the row's area: Poland (sejmiki town/country file), voivodeship, powiat or
gmina by TERYT code; voivodeships of the files without a code and the EP 2024 rows of cities with powiat rights by name,
through the source's static rows of the map (the curated stage's source codes, `macros/sources/pkw.sql`). Lists and
candidates are the breakdown, as published: `{"committee": …}` (the Poland file adds `"settlement": "miasto"` or
`"wies"`; the total column has none) and `{"candidate": …}`; every other measure is `{}` and the total series.

**Areas.** Abroad (one row per country) and ships are no Gold area: they stay `_X` with the code
`<level>:<Silver area_key>` (for example `gmina:abroad::Niemcy`), so they are in Gold and never counted into a Polish
area.

**Cells that are not plain observed values.** The files carry no flags: status `ok`. An empty cell has no Bronze row
and so no row here; a published 0 is a 0. Not loaded: a cell without a number (value null in Silver: none so far; the
Silver completeness test fails on one) and the 12 cells of two committees of one name in the sejmiki town/country
file (`is_ambiguous`: never picked).
