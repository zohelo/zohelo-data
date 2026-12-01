# NBP Treasury securities yields at primary auctions (`nbp_markets`)

**Extraction (1 Dec 2026, register PLG-043, Task #3509).** Narodowy Bank Polski publishes the table "Information on
Treasury securities yield at sale auctions" as one small workbook at a fixed URL on static.nbp.pl,
`dane/rynki/rynki.xlsx` (about 24 kB, sheets PL and ENG): one row per Treasury bill tenor and bond line with the yield
at the stop price of its last primary auction and that auction's date. NBP replaces the file after auctions (several a
month), so it holds no history: each changed copy is a snapshot, and the history is the set of copies kept from 1 Dec
2026 (accumulating, like `ceidg`). The nbp.pl pages that link the file answer runners with a bot-protection page,
which we never work around; the owner copied the link in a browser (30 Nov 2026, #2873), and static.nbp.pl answers
runners (robots.txt 404, no rules; Dev probe 46403991867, layout probe 46611572012). The declaration
`nbp_markets.yaml` lands it through the shared `bulk_file` pattern (entity `auction_yields`), one request; version =
Last-Modified, a copy is written only when its SHA-256 changed. Restart unit: one file. Schedule: a Landing-only read
every weekday at 16:37 UTC (a copy not read before the next auction is lost; O46 short-window rule) and one full run a
week, Friday 17:13 UTC.

**Bronze to Gold.** Bronze `bronze.nbp_markets_cells`: every cell of every copy (shared `xlsx_cells` decoder,
`all_versions`, no `bronze_latest_only`); a workbook whose sheets are not exactly PL and ENG is rejected. Silver
`silver.nbp_markets_auction_yields` (line × auction date) reads the PL sheet: the header row ('rentowność*',
'data ostatniej aukcji'), the sections 'Krótkoterminowe:' and 'Długoterminowe:', and one row per line. The line code
comes from the name by rule (bills `tbill_<weeks>w`, bonds the series in lower case such as `ok0128`, with its maturity
date); a line whose name fits neither rule fails `not_null`, a yield or date that is not a number fails
`accepted_values`, an empty yield is no row. The same line and auction date in several copies is one observation: the
newest copy's value is kept, and `values_seen` > 1 (copies disagree) is a warning. Gold
(`poc_build_nbp_markets.sql`): every Silver value, block `auction_yields`, one measure per line, frequency D (the
auction day), Poland, per cent as published. No KPI: primary-market yields of single lines are not the
secondary-market 10-year benchmark (`bond_yield_10y`). The amounts sold at auctions are in the Ministry of Finance's
Treasury debt data (PLG-008).

**Terms.** NBP website terms (https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl_en.pdf): saving and copying
"for personal use", the source and a link to www.nbp.pl must be given; reuse is not stated, so the licence is
`unresolved` and the source stays internal until NBP answers.

## Gold by rule

Measure key: `nbp_markets:auction_yields:pct:<line>` (`tbill_33w`, …, `ok0128`, `ws0447`, …). One frequency (D) per
measure; `date_key` is the auction date. Cells that are not plain observed values: none are loaded; an empty yield is
no row, a text in a yield or date cell stops the build.
