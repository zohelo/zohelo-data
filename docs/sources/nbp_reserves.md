# NBP official reserve assets and foreign currency liquidity (`nbp_reserves`)

**Extraction (1 Dec 2026, registers PLG-046 and PLG-047, Tasks #3457 and #3458).** Narodowy Bank Polski publishes
its official reserve assets and the IMF template on international reserves and foreign currency liquidity as complete
workbooks at fixed URLs on static.nbp.pl, with the whole history in every release and one sheet per currency (PLN,
EUR, USD). The nbp.pl pages that link the files answer runners with a bot-protection page, which we never work
around; the owner copied the links in a browser (30 Nov 2026, #2873), and static.nbp.pl answers runners (robots.txt
404, no rules; Dev probe 46403991867, layout probe 46549148928). The declaration `nbp_reserves.yaml` lands the three
files through the shared `bulk_file` pattern, one request at a time; version = Last-Modified, a copy is written only
when its SHA-256 changed (`snapshot`). Restart unit: one file.

| Entity | File | Register | Content |
|---|---|---|---|
| `reserve_assets_monthly` | `dane/aktywa-rezerwowe/rez_m.xlsx` | PLG-046 | official reserve assets and their components (monetary gold, SDRs, reserve position in the IMF, other reserve assets) at month ends from January 1998, months across the columns |
| `reserve_assets_annual` | `dane/aktywa-rezerwowe/rez_y.xlsx` | PLG-046 | official reserve assets at year ends from December 1993 (rounded to the million) |
| `reserves_liquidity` | `dane/bilans-platniczy/pap.xlsx` | PLG-047 | IMF SDDS template, 264 lines (I reserve and other foreign currency assets, II predetermined and III contingent short-term net drains by residual maturity, IV memo items) by month from January 2017; two sheets of footnotes and methodological notes (Bronze only) |

Not declared: `pap.zip` (the same workbook zipped) and the 2000-2021 template archive under nbp.pl/wp-content
(refuses runners).

**Bronze to Gold.** Bronze `bronze.nbp_reserves_cells`: every cell of each workbook (shared `xlsx_cells` decoder),
latest-only; a workbook whose sheets are not exactly the declared ones is rejected. Silver:
`silver.nbp_reserves_reserve_assets` (workbook × currency × component × period) reads the month names and the years
above them in rez_m (a column whose month name and place in its year disagree gets no period and fails the build) and
the 'December YYYY' rows of rez_y; components map from their English names by a closed list.
`silver.nbp_reserves_liquidity` (currency × template line × residual maturity × month) names each template line by its
place and checks the words of its label: the template repeats 'Total' and 'Short position' under many parents, so a
label alone cannot say which line it is, and a row inserted or moved by NBP fails `not_null` instead of shifting
codes. The four residual-maturity lines (total, up to 1 month, 1 to 3 months, 3 months to 1 year) belong to the
nearest line above them. Both models check that each sheet's unit text names the sheet's own currency. An empty cell
is no row (never 0), and a text in a value cell stops the build. Gold (`poc_build_nbp_reserves.sql`): every Silver
value, block `reserve_assets` (one measure per component × frequency × currency; month ends `_m`, year ends `_a`)
and block `reserves_liquidity` (one measure per line × maturity × currency), Poland. Values as published: currencies
are never converted, nested lines are never summed with their parents, outflows and short positions stay negative.

**Zeros.** 69,376 of the 98,509 Gold values (543 of the 808 series, over their whole history) are 0: the template
prints 0 in every line that does not apply to Poland (options, credit lines, most memo items). They are numeric cells
in NBP's workbook, NBP's own zeros, not empty cells, and are kept.

**One line, two meanings.** NBP labels both III.3(b) and III.3(c) 'Banks and other financial institutions
headquartered in Poland (+)' (Polish label likewise); in the IMF template (c) is 'headquartered outside the
reporting country'. Line (c) keeps its letter (`iii_3_c`) and a neutral name; both are 0 throughout.

**Gold volume.** Line I.A(4) 'volume in millions of fine troy ounces' is a quantity, the same number on the three
sheets (checked by `nbp_reserves_liquidity_complete`); Gold takes it once, from the PLN sheet, with unit
`mln_troy_oz`.

**Overlaps.** rez_m and the template's line I.A carry the same official reserve assets (rez_m to one decimal, the
template rounded to the million); both are kept as their own measures. WDI total reserves (FI.RES.TOTL.CD) and IMF
IFS cover Poland in US dollars, annually; NBP is its own series (O31).

**KPIs.** New, `draft`: `official_reserve_assets` (rez_m, EUR, month end), `monetary_gold_volume` (million fine troy
ounces) and `reserves_predetermined_drains` (template II.1 total, EUR, net); v2 map rows `ready` for the first two.

**Terms.** NBP website terms (https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl_en.pdf): saving and copying
"for personal use", the source and a link to www.nbp.pl must be given; reuse is not stated, so the licence is
`unresolved` and the source stays internal until NBP answers. Schedule: the 22nd of each month, 14:23 UTC, after both
monthly files are updated (about the 19th-20th for the previous month); the year-end file (January) is picked up by
the same run.
