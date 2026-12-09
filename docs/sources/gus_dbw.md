# GUS Dziedzinowe Bazy Wiedzy (DBW) (`gus_dbw`)

**Extraction (24 Oct 2026).** The DBW website publishes every indicator as bulk ZIP files
(one per cross-section × presentation × periodicity, some also per year), each with one
semicolon CSV of ids (`id_zmienna;id_przekroj;id_wymiar_1;id_pozycja_1;…;id_okres;
id_sposob_prezentacji_miara;id_daty;id_brak_wartosci;id_tajnosci;id_flaga;wartosc;precyzja`).
The indicator listing (`getAggregatesById`) gives each file with its last-update date, so
entity = file stem (e.g. `1000_156_93_4_pl`), version = that date, and a daily run lands
only files whose date is newer than Landing (`ingestion/to_landing/gus_dbw/extract.py`).
Each ZIP also holds `<id>_Slowniki.csv`, the labels of every id it uses, loaded as `bronze.dbw_dictionary_items` (parsed line by line: GUS leaves quotes inside the descriptions undoubled). No account, no key, no VPN. Bronze keeps the CSV as text; Silver
(`warehouse/entity/dbw_observations.sql`) types the ids and the value (decimal comma).
Labels of the ids come from the DBW dictionaries, loaded later into Gold. The old
pipeline's `01_landing/gus_dbw/native/` and `_control/` stay as they are (owner, 21 Oct).

**Gold per block (docs/gold-coverage.md, D35; #2983).** `warehouse/observations.py --source gus_dbw` builds
`gold.gus_dbw_observations`, `_series`, `_measures` and `_geography` with `warehouse/entity/gold_gus_dbw_*.sql`.
The Pipeline activity `gold.observations` is authorized in `ingestion/sources/gus_dbw.yaml` (#3287): the
first load is started by hand with a filter (`*` or block ids), and the platform's weekly run continues it and
rebuilds only changed blocks. Every DBW block is Polish, so the load order is one group, smallest blocks first.

- **Block:** indicator × cross-section × presentation × periodicity, the file id without language and
  year. Most yearly files end in the year (`581_57_93_4_2020_pl`); 570 are named
  `<indicator>_<cross-section>_<presentation>_<year>_282_pl` (282 is the period "rok"), and their block is
  `<indicator>_<cross-section>_<presentation>_282`. A block is read with the dictionary files of its Silver
  files; a file without its dictionary rejects the block.
- **Periods:** DBW names a period `<cycle> - <kind of data> - <name>`; all of Silver uses 68 period ids, one
  label each (Dev probe 46735209549). Annual, half-yearly, quarterly and monthly data are placed on the first
  day of the period in the year `id_daty` (A, S, Q, M). The other kinds are their own measures (D45), with a
  period-kind code before `@<frequency>`:
  - `YTD`, "dane narastające" from January, the first quarter or the first half-year ("styczeń - marzec",
    "1 kwartał - 3 kwartał", "1 kwartał", "1 półrocze - 2 półrocze"): M, Q or S, on the first day of the closing
    month, quarter or half-year; 3.18 M Silver rows with a value in 374 blocks. DBW publishes no "styczeń"
    alone, so a monthly year-to-date series starts in February.
  - `3Y`, "dane trzyletnie" ("rok - dane trzyletnie - rok", "co dwa lata - dane trzyletnie - rok"): A, on
    1 January of the year `id_daty`; 55 k rows in 13 blocks. DBW gives one year per figure and does not say
    whether it opens or closes the three years; the period label keeps DBW's wording.
  - `Y<MM>`, a full year from another month ("rok - dane roczne - lipiec - czerwiec" → `Y07`, "co trzy lata -
    dane roczne - 2 czerwca - 1 czerwca" → `Y06`): A, on 1 January of the year `id_daty`, as DBW gives it;
    11.7 k rows in 12 blocks.
  - Not loaded, counted as "period not on the calendar": cumulative periods that start in July ("miesiąc -
    dane narastające - lipiec - marzec", 11 labels, 2 blocks, about 2,200 rows: a year to date of a July year,
    which D45 does not define) and "rok - dane roczne - lipiec - grudzień" (a half-year worded as annual,
    2 blocks, 156 rows). These four blocks (`872_1221_5_2`, `872_1221_117_2`, `872_1221_5_4`, `872_1221_117_4`)
    hold nothing else and stay rejected as empty (Dev trial 46741420444).
  Values are as published; a year to date is never differenced into months.
- **Geography:** DBW has names, not codes. The source code is `<NAME> #<position id>`; it is looked up in
  `gold_stage.map_geography` whole first, then by the name (D46). The map's DBW rows are generated from
  `dim_geography` (current TERC) and read no DBW table: POLSKA, the voivodeships (also `REGION <NAME>`), the NUTS
  macroregions and regions, the subregions, and the powiaty: `POWIAT <NAME>`, a city with powiat rights
  `POWIAT M. <NAME>` (the capital also `POWIAT M. ST. WARSZAWA`). A name is kept only where it is one unit. Ten
  pairs of land powiaty share a name (bielski, brzeski, grodziski, krośnieński, nowodworski, opolski, ostrowski,
  tomaszowski, średzki, świdnicki): their DBW position ids map through seed `dbw_area` (a position id is the same
  in every block; the evidence per row is the voivodeship DBW lists before the powiat, which agrees with TERC for
  99.7% of the uniquely named powiaty). A position of a unit that was merged keeps `_X` there (the city powiat
  Wałbrzych of 1999–2002). Former powiaty without a current name (`POWIAT WARSZAWSKI`), gminas, towns, Warsaw
  districts and countries stay `_X` with the code kept; a block without a territorial dimension is `_Z`.
  Gminas need more than a name: DBW words them as bare names (`KRAKÓW`, `DOBRA`, `DOBRA - OBSZAR WIEJSKI`) and
  435 names have two or more position ids (Dev probe 46743530855).
- **NUTS twins:** a cross-section that lists a voivodeship and the NUTS region that is the same area
  ("DOLNOŚLĄSKIE", "REGION DOLNOŚLĄSKIE") gives two rows for one Gold area. The twin's row is left out
  only when the voivodeship's row has the same value; otherwise both stay and the block is rejected on
  the grain.
- **Signs:** see "Gold by rule" below. A 0 with a no-value sign is never a value.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)).

**Measure key.** `gus_dbw:<block>:<presentation id>[:<cycle>][:<period kind>]@<frequency>`: measure = indicator ×
presentation, as `poc_build_dbw.sql`. The frequency comes from the period's own name (`id_okres`: "kind of data"
annual, half-yearly, quarterly, monthly, or the spacing of a year to date), not from the block id; `<cycle>` appears
only where a monthly figure is taken once a quarter or once a year; `<period kind>` (`YTD`, `3Y`, `Y<MM>`, D45) only
for a period that is not one plain month, quarter, half-year or calendar year (see Periods above). The territorial
dimension is the dimension slot with the most positions named like Polish areas in the block's own dictionary; the
other dimensions are breakdowns, DBW's dimension and position ids as published. Detail:
[sources/gus_dbw.md](sources/gus_dbw.md).

**Cells that are not plain observed values.** An empty value is not loaded; a 0 with a no-value sign
(`id_brak_wartosci` other than 253 "Nie dotyczy") or under confidentiality (`id_tajnosci` other than 43 "Dane
jawne") is not loaded; a non-zero number under confidentiality or with sign 38 (figure withheld) is loaded as
`confidential`, one with another no-value sign (42, 725) as `flagged`; `id_flaga` gives `provisional`, `estimated`,
`break`, `low_reliability` and `forecast` (30 "Prognoza"), none, 0 and the final, revised, full population, not
applicable and informative-note flags are `ok`. These ids are every id in DBW's Silver (Dev run 45745873785); the
run summary counts the rows left out by reason (`gold_gus_dbw_not_loaded.sql`).
