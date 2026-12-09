# GUS Local Data Bank (BDL) (`gus_bdl`)

**Extraction (owner decision 13 Oct 2026).** Entity = subgroup (P####, an API `subject`
with variables); version = its `lastUpdate` (`/subjects/{id}`, Warsaw local time). The
initial load is the website's subgroup export ("CSV – tablica relacyjna" ZIP; large
subgroups in parts), one browser and one route, no IP rotation. Changed subgroups are
refreshed whole through the API with the registered key, so every Landing version is a
complete subgroup and the newest version wins, whichever channel produced it. Website
CSV columns = `Kod;Nazwa;<subgroup dimensions>;Rok;Wartosc;Jednostka miary;Atrybut`; the
dimension values equal the API variables' name components n1…n5, which is how Silver
maps website rows to variable ids.

The reviewed [BDL v1 OpenAPI](https://bdl.stat.gov.pl/api/v1/swagger/doc/swagger.json)
has no bulk export and no changed-variable feed. Complete collection must enumerate
the API. The public API exposes the same statistical scope as the BDL application,
including annual and short-period statistics from 1995 onward.

```text
BASE=https://bdl.stat.gov.pl/api/v1

# Variables: zero-based pages, stable source-ID ordering
$BASE/variables?lang=pl&page={PAGE}&page-size={PAGE_SIZE}&sort=id
$BASE/variables/{VARIABLE_ID}?lang=en

# All observations for a variable: omit year and exhaust pages
$BASE/data/by-variable/{VARIABLE_ID}?lang=en&page={PAGE}&page-size={PAGE_SIZE}

# Metadata catalogues and details, in pl and en where labels are translated
$BASE/subjects?lang={LANG}&page={PAGE}&page-size={PAGE_SIZE}&sort=id
$BASE/subjects/{SUBJECT_ID}?lang={LANG}
$BASE/units?lang={LANG}&page={PAGE}&page-size={PAGE_SIZE}&sort=id
$BASE/units/{UNIT_ID}?lang={LANG}
$BASE/units/localities?parent-id={12_CHARACTER_MUNICIPALITY_ID}&lang={LANG}&page={PAGE}&page-size={PAGE_SIZE}
$BASE/units/localities/{LOCALITY_ID}?lang={LANG}
$BASE/attributes?lang={LANG}
$BASE/aggregates?lang={LANG}
$BASE/levels?lang={LANG}
$BASE/measures?lang={LANG}
$BASE/years?lang={LANG}
```

The live catalogue reported **172,573 variables** and **4,694 ordinary units** on
8 September 2026. Localities have no valid root listing: enumerate ordinary units,
then call `/units/localities` for every level-6 municipality using its 12-character
BDL ID. Preserve leading zeroes in unit IDs. Fetch Polish and English metadata, and
retain `lastUpdate`, descriptions, dimensions, units, aggregates, attributes,
precision and formatted values.

The official anonymous limits are 5 requests/second, 100/15 minutes, 1,000/12 hours,
and 10,000/seven days; with a registered key (`X-ClientId`, secret `SOURCE_GUS_BDL_API_KEY`)
10/s, 500/15 min, 5,000/12 h and 50,000/7 days. Response headers `X-Rate-Limit-Limit`,
`X-Rate-Limit-Remaining`, and `X-Rate-Limit-Reset` may require a slower rate. A
complete run is necessarily multi-cycle: the known minimum already exceeds 534,000
requests before continuation pages. Checkpoint each validated page. Conditional
requests and resource `lastUpdate` help, but neither proves global completeness or
identifies every changed variable.

BDL data are published under CC BY 4.0. Attribute GUS/Statistics Poland and identify
BDL as the source. The official documentation states no geography restriction.

Primary evidence:

- [Official English BDL API guide](https://api.stat.gov.pl/Home/BdlApi?lang=en)
- [BDL v1 OpenAPI](https://bdl.stat.gov.pl/api/v1/swagger/doc/swagger.json)

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)).

**Measure key.** The rule of `poc_build_bdl.sql`, read from the subgroup's own Silver file
(`gold_gus_bdl_labels.sql`): label positions where no variable of the subgroup says `ogółem` name the measure; a
first label that names a month, a quarter, a half-year (`pierwsze półrocze`, `drugie półrocze`: `S`, 1 January and 1
July) or `rok` becomes the frequency and the date. A cumulative period from January is its own measure (D45, D48):
`styczeń-<month>` is `YTD` monthly and `1-3 kwartały` `YTD` quarterly, on the first day of the closing month or
quarter, with `:YTD` before `@<frequency>` in the measure key; the value stays as published, never differenced. The
plain `styczeń` and `1 kwartał` inside such a run keep their plain monthly and quarterly keys, as GUS labels them. A
cumulative label that does not start in January or the first quarter would be counted as not loaded (`cumulative
period not from January`); BDL has none (Dev probe 46813357368: 14 period labels in 48 subgroups, 27.3 M Silver
rows with a value, all now placed). Subgroups P2552 and P2798 hold no value at all (every cell empty or a 0 under a
no-value sign; Dev probe 46813974707) and stay rejected as empty: no period rule loads them. Some subgroups label a
stock at the end of a period this way (the REGON counts P3007, P3008, P2613, P2615: `1 kwartał`, `pierwsze półrocze`,
`1-3 kwartały`, `rok`); their values stay as published and under the label's kind, so one quarterly stock is split
over four measures (Q, S, YTD@Q, A). The curated stage's hand-made
exceptions (measure positions of two subgroups, chained price bases, year and level filters) are not part of the
rule.

**Cells that are not plain observed values.** An empty value is not loaded; a 0 under a no-value sign is not loaded
(#2852: website signs `x`, `X`, `n`; API attribute ids 4, 14, 50, 91), a number other than 0 under such a sign is;
two different published values for one key reject the subgroup in Silver already. A value for a year after the year
of the subgroup's version, and every row of a subgroup named a projection (`prognoza`), has status `forecast`. An
exact 0 without such a sign is a zero BDL publishes and is loaded as published, as Eurostat's (#2973): the API gives
it attribute 0 (`/attributes`: name "0", no symbol), apart from the no-value signs and from 15 `-` (no information
after a change of units or variables; no Silver row carries it), and the website export writes an empty cell empty
and this zero as `0`, both within one variable and unit (`/attributes` as read in Dev run 43275462132; counts in Dev
runs 45829968475 and 45833898232, #1178). In the subgroups of gminas and statistical localities most rows are such
zeros (P2179 97%, P2035 89%, P2017 84% of the values); a reader that wants no zeros filters on `value`.

**GUS BDL geography by code.** A BDL unit id carries the TERYT code of its area, so Poland, a
voivodeship, a powiat and a gmina are mapped by that code through the map's rows of the 7-digit
TERYT codes (`gold_gus_bdl_map.sql`, run once per run; the build stage and the builder's check of
a changed map read its result). The rows `gold_stage.map_geography` holds for these ids are matched by
name and are not used here: they leave four in ten gmina ids unmatched and give some gminas the
area of a namesake. A code TERYT no longer has stays unmatched; it is never matched by name.

**One area, several units (GUS BDL).** BDL publishes one area under several units: a region
(level 3) that is a whole voivodeship, a gmina before and after it got town rights, the TERYT code
of an older export beside the unit id, another unit under a borrowed id. Two rows under one
`geography_key` would repeat `series_key × date_key`, and choosing between them would be a silent
pick. `gold_gus_bdl_units.sql` orders the units of an area by rule (the area's own unit before a
region that stands in for it, the current TERYT code before a changed one, the unit id before the
TERYT code), and `gold_gus_bdl_cells.sql` gives each cell (series × year) to the first unit that
has it. The same cell of a later unit stays in Gold under `_X` with the source code
`<code>#<area>`, whatever its value, so no row is dropped and no value is chosen; so does every
row of a unit whose name is not the name of its id (a borrowed id) and of units the rule cannot
order. The builder reads that form when the map changes, so giving regions their own keys later
rebuilds only the blocks that hold one.
