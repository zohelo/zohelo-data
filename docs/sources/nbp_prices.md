# NBP core inflation and inflation expectations (`nbp_prices`)

**Extraction (30 Nov 2026, registers PLG-035 and PLG-036, Tasks #3451 and #3452).** Narodowy Bank Polski publishes
its core inflation indices and the inflation expectations of enterprises from its Quick Monitoring survey as one
complete workbook each at a fixed URL on static.nbp.pl, with the whole history in every release. The nbp.pl pages that
link the files answer runners with a bot-protection page, which we never work around; the owner copied the links in a
browser (30 Nov 2026, #2873), and static.nbp.pl answers runners (robots.txt 404, no rules; Dev probe 46403991867,
layout probes 46538497566 and 46538939416). The declaration `nbp_prices.yaml` lands both files through the shared
`bulk_file` pattern, one request at a time; version = Last-Modified, a copy is written only when its SHA-256 changed
(`snapshot`). Restart unit: one file.

| Entity | File | Register | Content |
|---|---|---|---|
| `core_inflation` | `dane/inflacja/core.xlsx` | PLG-035 | CPI and four core measures (net of administered prices, net of most volatile prices, net of food and energy prices, 15% trimmed mean): sheet `monthly_data` from January 2001 and `quarterly_data` from 2001Q1 (same period of the previous year = 100 and previous period = 100), `annual_data` from 2001 (annual average, previous year = 100) |
| `inflation_expectations` | `dane/statystyka/oczekiwania-inflacyjne/oczekiwania-inflacyjne-przedsiebiorstw-en.xlsx` | PLG-036 | sheet `Data`: one survey a quarter (March, June, September, December) from September 2008, per cent of firms per answer on how prices will change over the next 12 months, and the balance statistic |

Not declared: the Polish copy of the expectations workbook (the same table) and the NBP inflation reports (PDF).

**Bronze to Gold.** Bronze `bronze.nbp_prices_cells`: every cell of each workbook (shared `xlsx_cells` decoder),
latest-only; a workbook whose sheets are not exactly the declared ones is rejected. Silver:
`silver.nbp_prices_core_inflation` (sheet × index × base × period) reads the index name two rows above the first
period row and the base one row above it, and `silver.nbp_prices_inflation_expectations` (answer × quarter) reads the
answers under the 'Survey date' header row and the column numbers NBP prints below them. Both map the published texts
to codes by closed lists, so a renamed or moved heading fails `not_null`/`accepted_values` instead of feeding another
series; an empty cell is no row (never 0), and a text in a value cell stops the build. Gold
(`poc_build_nbp_prices.sql`): every Silver value, block `core_inflation` with one measure per index × base ×
frequency (the frequency is part of the measure code), block `inflation_expectations` with one measure per answer
and the balance, quarterly (the survey month's quarter), Poland. Values as published: indices stay indices (rate =
value − 100 in the KPI notes), per cent of firms and the balance as printed.

**The expectations question changed twice.** The sheet's notes: since 2017 firms compare the next 12 months with
the latest CPI rate x% ("rise faster than by x%", "at the rate of x%", "more slowly", "unchanged", "fall", "don't
know"); in 2014Q3-2016Q4, with non-positive inflation, the question named 0.3% and had eight answers; in 2008Q3-2014Q2
it asked about prices rising "faster than currently", "at similar rate" or "at slower rate". NBP prints one series
per answer across all three wordings (the first three answers carry an asterisk); the series are kept as published,
and the break is a note for any reader of the KPI `inflation_expectations_firms`.

**KPIs.** `core_inflation` (net of food and energy, monthly, y/y) is added as the NBP series next to Eurostat's HICP
measure (O31: a CPI-based national measure, a different index); `core_inflation_net_administered`,
`core_inflation_net_volatile`, `core_inflation_trimmed_mean` and `inflation_expectations_firms` are new, `draft`.

**Terms.** NBP website terms (https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl_en.pdf): saving and copying
"for personal use", the source and a link to www.nbp.pl must be given; reuse is not stated, so the licence is
`unresolved` and the source stays internal until NBP answers. Schedule: the 18th of each month, 15:47 UTC, after the
core inflation release (the day after GUS's monthly CPI release, about the 15th-16th); the quarterly survey
file is picked up by the same run after its late-January, April, July and October release.
