# NBP monetary and banking statistics (`nbp_monetary`)

**Extraction (30 Nov 2026, registers PLG-004 and PLG-005, Tasks #3398 and #3399).** Narodowy Bank Polski publishes
each table of its monetary and financial statistics as one complete workbook at a fixed URL on static.nbp.pl, every
month with the whole history from December 1996 and earlier months revised in place. The nbp.pl pages that link the
files answer runners with a bot-protection page, which we never work around; the owner copied the links from those
pages in a browser (30 Nov 2026, #2873), and static.nbp.pl answers runners (robots.txt 404, no rules; Dev probe
46399165310). The declaration `nbp_monetary.yaml` lands eight files through the shared `bulk_file` pattern, one
request at a time; version = Last-Modified, a copy is written only when its SHA-256 changed (`snapshot`). Restart
unit: one file.

| Entity | File | Register | Content |
|---|---|---|---|
| `podaz_bilansowa` | `podaz_bilansowa_en.xlsx` | PLG-004 | M3 and its components (AM) and counterparts (CK): stocks, monthly changes (`_1M`, from 2004) and annual growth rates (`_12MP`, from 2005) |
| `miary_pieniadza` | `miarypieniadza_nowe_en.xlsx` | PLG-004 | monetary aggregates M0-M3 |
| `pieniadz_rezerwowy` | `pieniadz_rezerwowy_en.xlsx` | PLG-004 | reserve money and counterparts |
| `bilans_nbp` | `bilans_nbp_en.xlsx` | PLG-004 | balance sheet of NBP (monetary approach), assets and liabilities |
| `bilans_pozostalych_mif` | `bilans_bankow_en.xlsx` | PLG-005 | aggregated balance sheet of other MFIs |
| `bilans_skonsolidowany_mif` | `bilans_skons_en.xlsx` | PLG-005 | consolidated balance sheet of MFIs |
| `nalez_zobow_mif` | `nalez_zobow_mif_en.zip` | PLG-005 | assets and liabilities of MFIs: 46 tables by counterparty sector, instrument, currency and original maturity |
| `nalez_zobow_banki` | `nalez_zobow_banki_en.zip` | PLG-005 | the same 46 tables for banks |

Not declared: `wsta.xlsx` (a three-date summary of the M3 table, contained in `podaz_bilansowa`) and the frozen
archives before 2003 on nbp.pl/wp-content (bot-protected).

**Bronze to Gold.** Bronze `bronze.nbp_monetary_cells`: every cell (shared `xlsx_cells` decoder) and every merged area
of each workbook (`cell_type` `merge`), latest-only; a workbook whose sheets are not exactly the declared ones is
rejected. Silver `silver.nbp_monetary_series`: every value of every sheet, one row per workbook × sheet × table × item ×
month. Each sheet has the month in column 1 and its items in columns numbered by NBP in the row above the data; that
number is the item's code, never the column position. Some sheets hold a second table (accrued interest) under its own
title. Values as stored (PLN million, or per cent on the growth sheets); the published `n/a` is kept as status
`not_available`, never 0; a value under no numbered column or any other text stops the build (`accepted_values`).
Gold (`poc_build_nbp_monetary.sql`, block `monetary`): M3, M2, M1 and currency in circulation (stocks), the M3
annual growth rate (transaction-based), MFI loans to households and to non-financial corporations, and MFI deposits
of households and of non-financial corporations, monthly, Poland. Each item is picked by sheet, table and published
number and guarded by its label (`tests/nbp_monetary_selected_items.sql`).

**Terms.** NBP website terms (https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl_en.pdf): saving and copying
"for personal use", the source and a link to www.nbp.pl must be given; reuse is not stated, so the licence is
`unresolved` and the source stays internal until NBP answers. Schedule: Tuesdays 13:35 UTC (O46), after the monthly
releases of about the 18th-23rd.
