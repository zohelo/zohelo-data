# NBP balance of payments and international investment position (`nbp_bop`)

**Built (11 Nov 2026, register PLG-002, PLG-003).** NBP publishes the balance of payments of Poland and the
international investment position as three complete XLSX workbooks at fixed URLs, landed whole through the
shared `bulk_file` pattern (version = Last-Modified, written only when the SHA-256 changed; restart unit: one
file): `https://static.nbp.pl/dane/bilans-platniczy/bop_m.xlsx` (entity `bop_m`, monthly BoP),
`bop_q.xlsx` (`bop_q`, quarterly BoP) and `iip_q.xlsx` (`iip_q`, quarterly positions), each with sheets
PLN, EUR and USD (IIP: "IIP PLN" …), million units, items in rows and periods in columns from 2004. The
nbp.pl pages that link the files answer automated clients with HTTP 403 (Dev probe 43085044303); the files
answer. Bronze: `bronze.nbp_bop_cells` (one row per non-empty cell, the shared standard-library reader
`ingestion/common/xlsx_cells.py`; a workbook whose sheets are not exactly its currency sheets is rejected). Silver: `silver.nbp_bop_observations` (workbook ×
currency × item × period; `item_code` fixed by rule and checked against the expected list; NBP's typo
"Finsncial derivatives" in bop_m is normalised). Gold: build stage
`build_nbp_bop` (PLN and EUR, one measure per workbook × currency × item; IIP components and their parent
totals are separate measures, never to be summed together). The workbooks hold amounts only: the shares of GDP of the current
account and of the net position are not published there. Licence: NBP website Terms of Use, unresolved
(internal, owner decision of 14 Oct 2026).

**International trade in services by partner and item (1 Dec 2026, register PLG-048, Task #3510).** A fourth workbook,
`https://static.nbp.pl/dane/bilans-platniczy/mhu-dane-en.xlsx` (entity `services`, about 2.3 MB, released each autumn;
Last-Modified 7 Oct 2026), landed the same way; the link comes from the owner's NBP file inventory of 30 Nov 2026
(#2873). Sheets Explanatory notes, Pivot table and Data, exactly (else rejected). The Data sheet is a long table (layout
probe 46611572012): header Data type, Year, Country name, International accounting item, Services Name, Value; one
record per flow (Credit = exports, Debit = imports, Net) × year (2010-2025) × partner (43: World, EU, euro area,
continents and single countries) × EBOPS 2010 item (32 codes, S and its components), million PLN ("The data are
presented in mm PLN"). Silver `silver.nbp_bop_services` (flow × year × partner × item) checks the six header cells,
keeps the codes and partner names as published, and has no row for a record without a value (4,380 of 66,048 in the
probe; never 0); published zeros are kept. `silver.nbp_bop_observations` reads only the three BoP and IIP workbooks.
Gold: block `services` of `build_nbp_bop` (one measure per flow × item, the partner as breakdown `{"partner": …}`,
`World` the total), and the per-block table `nbp_bop_services` (below). KPIs: `exports_services` (credit, S, World) and
`imports_services` (debit, S, World), NBP series in million PLN next to UNCTAD's and WTO's in US$ (O31; currencies
are never converted, D33).

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)).

**Measure key.** `nbp_bop:nbp_bop_observations:mln_<currency>:<workbook>:<item code>@<M|Q>`: workbook (bop_m, bop_q,
iip_q), currency sheet (PLN, EUR, USD; never converted) and Silver's item code define the measure; no breakdowns.
Poland only (`PL`).

**Cells that are not plain observed values.** A cell without a number or outside the period grid is not loaded (it
fails Silver's tests); the newest period of each workbook is `provisional` (NBP revises it with the next release),
every earlier one `ok`, as in the curated stage.

**Trade in services (`nbp_bop_services`, PLG-048).** Measure key `nbp_bop:nbp_bop_services:mln_pln:<flow>:<item
code>@A`: flow (credit, debit, net) and the EBOPS item code as published define the measure; the breakdown is
`{"partner": <name as published>}`, `World` is the total (`is_total`). Aggregate partners and their members, and items
and their parent items, are separate series: sums double-count. Status `ok` (the workbook has no flags). A record
without a value is not loaded; nothing is 0-filled.
