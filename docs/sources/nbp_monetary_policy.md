# NBP central bank interest rates, yearly files (`nbp_monetary_policy`)

**Extraction (1 Dec 2026, register PLG-042, Task #3490).** Narodowy Bank Polski publishes the monthly table "Central
bank interest rates" as one small workbook per year at a fixed URL on static.nbp.pl,
`dane/statystyka/inne/Instrumenty<yy>a.xlsx`; the current year's file is updated as the year goes on (18 Nov 2026),
past years get their last update in December. The nbp.pl pages that link the files answer runners with a
bot-protection page, which we never work around; the owner copied the links in a browser (30 Nov 2026, #2873), and
static.nbp.pl answers runners (robots.txt 404, no rules; Dev probe 46403991867, layout probe 46580959728, header dump
46585355090). The declaration `nbp_monetary_policy.yaml` lands the five files 2022-2026 (entities `rates_<year>`)
through the shared `bulk_file` pattern, one request at a time; version = Last-Modified, a copy is written only when its
SHA-256 changed (`snapshot`). Restart unit: one file. Years before 2022 are only under nbp.pl/wp-content, which
refuses runners. A new year's file (Instrumenty27a.xlsx) is added to the declaration by a pull request once NBP
publishes it, never guessed at run time.

**Content.** The register first described the files as monetary policy operations (NBP bills, standing facilities);
the files hold the table of central bank interest rates instead: the refinancing, rediscount, lombard,
deposit and discount rates, the reserve requirement ratios on deposits and on repo funds, the interest rate on
required reserves and the reference rate (the rate on 7-day open market operations), per cent per annum, one column
per month (Roman numerals). A month's value is the rate in force at the end of the month: the footnotes list the dates
the rates changed, and a change effective on 5 March 2026 shows in March. The policy rates by date of change are
already in `nbp_interest_rates` (PLG-006); the reserve requirement ratios and the interest on required reserves are
new here (`nbp_interest_rates` has only the ratios in force today). This table stays a series of its own (O31).

**Bronze to Gold.** Bronze `bronze.nbp_monetary_policy_cells`: every cell of each workbook (shared `xlsx_cells`
decoder), latest-only; a workbook must hold cells in exactly one sheet, `Arkusz1` (every file read) or `Arkusz2` (where
the register's first probe saw the table), else it is rejected. Silver `silver.nbp_monetary_policy_rates` (item ×
month) finds the row 'Item' with the year beside it, the month row below and the items in column 1, maps each item's
name to a code by a closed list (a renamed item fails `not_null`), and checks the file's year against the entity's
year. A month not yet published is an empty cell, so no row (never 0); the reserve ratio on repo funds is a published 0
per cent, kept. Gold (`poc_build_nbp_monetary_policy.sql`): every Silver value, block `monetary_policy_rates`, one
measure per item, monthly, Poland, per cent as published.

**KPIs.** `reserve_requirement_ratio` (new, `draft`): the main ratio (on zloty and foreign currency funds in bank
accounts and on funds from the issuance of securities). The policy rates are not mapped to `policy_rate` or
`nbp_reference_rate` from here: `nbp_interest_rates` carries them by date of change.

**Terms.** NBP website terms (https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl_en.pdf): saving and copying
"for personal use", the source and a link to www.nbp.pl must be given; reuse is not stated, so the licence is
`unresolved` and the source stays internal until NBP answers. Schedule: monthly, the 21st at 14:23 UTC; each run lands
only the files that changed.

## Gold by rule

Measure key: `nbp_monetary_policy:monetary_policy_rates:pct:<item>` (`refinancing_rate`, `rediscount_rate`,
`lombard_rate`, `deposit_rate`, `discount_rate`, `reserve_ratio_deposits`, `reserve_ratio_repo`,
`required_reserves_rate`, `reference_rate`). One frequency (M) per measure. Cells that are not plain observed values:
none are loaded; an empty cell is no row, a text in a value cell stops the build.
