# NBP financial accounts and investment funds statistics (`nbp_financial`)

**Extraction (1 Dec 2026, registers PLG-039 and PLG-040, Tasks #3468 and #3469).** Narodowy Bank Polski publishes
the financial accounts and its investment funds statistics as complete workbooks at fixed URLs on static.nbp.pl, with
the whole history in every release. The nbp.pl pages that link the files answer runners with a bot-protection page,
which we never work around; the owner copied the links in a browser (30 Nov 2026, #2873), and static.nbp.pl answers
runners (robots.txt 404, no rules; Dev probe 46403991867, layout probe 46557689077). The declaration
`nbp_financial.yaml` lands the four files through the shared `bulk_file` pattern, one request at a time; version =
Last-Modified, a copy is written only when its SHA-256 changed (`snapshot`). Restart unit: one file.

| Entity | File | Register | Content |
|---|---|---|---|
| `krf_series` | `dane/statystyka/rachunki-finansowe/krf_szeregi.xlsx` | PLG-039 | quarterly financial accounts, long table: stocks from Q4 2003 and transactions from Q1 2004, by balance-sheet item (assets, liabilities, balancing item), instrument (ESA 2010) and sector |
| `krf_wtw_series` | `dane/statystyka/rachunki-finansowe/KRF_w-t-w_Szeregi.xlsx` | PLG-039 | quarterly from-whom-to-whom stocks from Q4 2012, by instrument, debtor sector and creditor sector |
| `rrf_series` | `dane/statystyka/rachunki-finansowe/rrf_szeregi.xlsx` | PLG-039 | annual financial accounts from 2003, consolidated and non-consolidated |
| `investment_funds` | `dane/statystyka/inne/investment-funds-statistics-quaterly-data.xlsx` | PLG-040 | Tab.1 entities of the funds market (counts), Tab.2 to Tab.5 assets, liabilities and net asset value (all funds by group; open-end, specialised open-end and closed-end funds by instrument and holder), Tab.6 sales and redemptions of units; quarterly from Q2 2010 |

Not declared: the wide tables `krf.xlsx`, `KRF_w-t-w.xlsx` and `rrf.xlsx` (the same figures as the long series
files, fewer periods) and the monthly lists of funds (`List-of-investment-funds-as-of-<date>.xlsx`, names change with
each date and are linked only from nbp.pl pages, which refuse runners).

**Bronze to Gold.** Bronze `bronze.nbp_financial_cells`: every cell of each workbook (shared `xlsx_cells` decoder),
latest-only; a workbook whose sheets are not exactly the declared ones is rejected. The pivot sheet `Tabela - Table`
of the three financial-accounts files is checked and not kept (Excel's pivot view of the long table beside it).
Silver: `silver.nbp_financial_accounts` (file × consolidation × data type × item × instrument × sector, or debtor ×
creditor, × period) finds the columns of each long table by their header text and keeps the codes as printed; the
unit is taken from the file's own statement ('Data are presented in PLN millions.'). `silver.nbp_financial_investment_funds`
(sheet × item × quarter) names each row by its path of labels: labels repeat under different parents ('Households'
under each fund type), and the parent of a row is the nearest row above it at a lower indentation level (bands of
spaces, model header). The quarter of a column is checked against its place under its year. Gold
(`poc_build_nbp_financial.sql`): every Silver value, block `financial_accounts` (one measure per file × series; codes
`q.…` quarterly, `wtw.…` from-whom-to-whom, `a_con.…` / `a_ncon.…` annual) and block `investment_funds` (one measure
per item), Poland. Values as published: million PLN (Tab.1: a number of entities), never rescaled; nested items are
never summed with their parents.

**Markers and zeros.** The financial accounts files print a number in every cell of the long tables; their zeros
(39,909 of the 114,222 values, Dev trial 46559835685; 861 of the 2,858 Gold series are 0 over their whole history,
instruments a sector does not hold) are NBP's own numeric cells and are kept ('Pusta komórka – zjawisko nie
występuje': an empty cell would be no row). The funds sheets mark '*' (values that do not meet the criterion of
statistical confidentiality) and '(.)' (no information or no reliable information; 1,153 and 805 cells in the file of
16 Nov 2026): Silver keeps them as rows with `cell_status` `confidential` / `not_available` and no value; Gold loads
no row for them. The note '**Agregated data for Q2 2022 includes estimated values' on Tab.2 and Tab.5 sets
observation status `estimated` for that quarter on those sheets.

**Overlaps.** Eurostat (nasq_10_f_bs, nasa_10_f_bs) and the ECB QSA carry the same accounts for Poland; NBP is the
national compiler and its own series (O31). The ECB investment fund statistics and KNF data overlap the funds tables.

**KPIs.** New, `draft`: `household_net_financial_worth` (quarterly accounts, households S.14, BF.90, million PLN) and
`investment_funds_net_assets` (Tab.2 net asset value total, million PLN); v2 map rows `ready`.

**Terms.** NBP website terms (https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl_en.pdf): saving and copying
"for personal use", the source and a link to www.nbp.pl must be given; reuse is not stated, so the licence is
`unresolved` and the source stays internal until NBP answers. Schedule: the 25th of January, February, April, May,
July, August, October and November, 15:41 UTC: after the funds release (about 45 days after the quarter) and the
financial accounts release (about 110 days after the quarter; the annual file comes with the October release).
