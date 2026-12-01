# NBP cash circulation and payment cards (`nbp_payments`)

**Extraction (1 Dec 2026, registers PLG-041 and PLG-045, Tasks #3472 and #3473).** Narodowy Bank Polski publishes the
statistics of banknotes and coins in circulation (Cash and Issue Department) and of payment cards, card transactions,
ATMs and card acquiring (payment systems) as complete workbooks at fixed URLs on static.nbp.pl, with the whole history
in every release. The nbp.pl pages that link the files answer runners with a bot-protection page, which we never work
around; the owner copied the links in a browser (30 Nov 2026, #2873), and static.nbp.pl answers runners (robots.txt
404, no rules; Dev probe 46403991867, layout probe 46562110939). The declaration `nbp_payments.yaml` lands the eight
files through the shared `bulk_file` pattern, one request at a time; version = Last-Modified, a copy is written only
when its SHA-256 changed (`snapshot`). Restart unit: one file.

| Entity | File | Register | Content |
|---|---|---|---|
| `cash_structure` | `dane/statystyka/obrot-gotowkowy/structure.xlsx` | PLG-041 | sheet `1-structure`: banknotes (500 to 10 zł) and coins (5 zł to 1 gr, with the 2 zł Nordic Gold alloy coin apart) in circulation at the end of the month, million pieces, with totals and the value in million zł; monthly from January 2007 |
| `cash_flows` | `dane/statystyka/obrot-gotowkowy/lodgements-withdrawals.xlsx` | PLG-041 | sheet `2-lodgements, withdrawals`: banknotes and coins lodged at and withdrawn from NBP in the quarter, table 2.1 volume (million pieces) and 2.2 value (million zł); from 2007Q1 |
| `cash_return_rate` | `dane/statystyka/obrot-gotowkowy/frequency-rate.xlsx` | PLG-041 | sheet `3-FRoR`: frequency rate of return of banknotes and coins by cycles (returns to NBP in the last four quarters per piece in circulation) and by days; from 2007Q4 |
| `cards` | `systemy/platniczy/cards_number.xlsx` | PLG-045 | payment cards in issue: total, individual and business customers, contactless, debit, credit, prepaid, charge, by technology and cash function, with shares; quarterly from 1998Q4 |
| `card_transactions_number` | `systemy/platniczy/transactions_number.xlsx` | PLG-045 | number of card transactions by card type, cash (ATM, branch, cash back, other) and cashless (devices, card not present), inside and outside Poland, with shares; quarterly from 1999Q1, annual from 1998 |
| `card_transactions_value` | `systemy/platniczy/transactions_value.xlsx` | PLG-045 | the same rows as values in zloty |
| `atms` | `systemy/platniczy/ATMs.xlsx` | PLG-045 | ATMs and cash deposit machines, volume and value of their transactions by type; quarterly from 2004Q4, annual from 2005 |
| `acquiring` | `systemy/platniczy/aquiring.xlsx` (NBP's spelling) | PLG-045 | merchants, outlets, POS terminals (contactless, mobile, cash back) and the number and value of acquired transactions (POS, internet, cash back) by cards issued in and outside Poland; quarterly from 2015Q2, annual from 2016 |

Not declared: the Polish copies, the charts on the structure sheet's later pages and the reports (PDF).

**Bronze to Gold.** Bronze `bronze.nbp_payments_cells`: every cell of each workbook (shared `xlsx_cells` decoder),
latest-only; a workbook whose sheets are not exactly the declared ones is rejected. Silver:
`silver.nbp_payments_cash` (workbook × item × period) reads each cash table's header row by its text ('At the end of
the month', '(At) end of quarter'), the group (Banknotes, Coins) at or left of each column, the denomination or flow
below it and the unit from the table heading ('(million pcs)', '(million zł)'), and maps them to codes by a closed
list; `silver.nbp_payments_cards` (workbook × frequency × item × period) reads the period labels of the first header
row ('1998 Q4', '1998') and builds each row's item path from the outline columns left of the first period (a row's
parent is the nearest item above with a lower level; 'Inside/Outside the territory of Poland' rows hang off the
nearest item above, 'Share in %' rows off the row above); the code is a slug of the path, checked against a closed
list. A renamed or moved heading fails `not_null`/`accepted_values` or the completeness tests instead of feeding
another series. ' - ' (not collected, or a denomination not issued: 500 zł before February 2017) is no row, never 0.
Gold (`poc_build_nbp_payments.sql`): every Silver value, block `cash` and block `cards`, Poland. Values as published:
million pieces, million zł, zł (card and ATM values are printed in zloty, not millions), numbers, per cent, times,
days.

**Published quirks.** The 2.2 value table prints 2020Q4 as 'VI Q  20' (between 'III Q  20' and 'I Q  21'): the model
corrects that one label by name, and the completeness test fails on any gap or repeat in a table's quarters. The
acquiring sheet holds a stray '`' instead of a number in its 2023Q2 cell for merchants with POS terminals for mobile
payments: no row. The ATM workbook prints no unit for the transaction values; the magnitudes (PLN 37.3 billion of
withdrawals in 2004Q4 for 117.6 million withdrawals) are zloty, loaded as `pln`. The ATM counts from 2024Q1 are not
comparable with earlier quarters (the sheet's note 3: ATM operators report directly since 2024, without double
counting; 20,875 ATMs at the end of 2023 on the new basis). The frequency rates of return are rolling four-quarter
values. The card sheets print 36 zeros (e.g. virtual cards in 1998-2000), kept as published.

**KPIs.** New, `draft`, in `finance.money_banking`: `banknotes_coins_in_circulation` (monthly value, PLN million; NBP's
issue definition includes the banks' vault cash, so it is not `currency_in_circulation` of the money supply),
`payment_cards_in_issue`, `card_transactions_number`, `card_transactions_value` (zloty) and `atms_number`, all
quarterly.

**Terms.** NBP website terms (https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl_en.pdf): saving and copying
"for personal use", the source and a link to www.nbp.pl must be given; reuse is not stated, so the licence is
`unresolved` and the source stays internal until NBP answers. Schedule: monthly, the 9th at 14:37 UTC (after the
circulation structure's monthly release); the quarterly files are landed only when they changed.

## Gold by rule

Measure key: `nbp_payments:<block>:<unit>:<measure code>`; cash `circulation_<item>` (structure),
`<volume|value>_<banknotes|coins>_<lodgements|withdrawals>` and `<banknotes|coins>_return_<cycles|days>`; cards
`<cards|transactions_number|transactions_value|atms|acquiring>_<q|a>__<item path slug>`. One frequency per measure
(M for the circulation, Q or A for the rest). Cells that are not plain observed values: none are loaded; ' - ', the
stray '`' and empty cells are no row, any other text in a value cell stops the build.
