# MF public finance sector debt (`mf_public_debt`)

**Extraction (2 Nov 2026).** The Ministry of Finance publishes the quarterly public finance
sector debt workbook (`Dlug_publiczny_<quarter>.xlsx`) as the second attachment of the stable page
`https://www.gov.pl/web/finanse/szeregiczasowe` (the first is the Treasury debt workbook); the page
`zadluzenie-sektora-finansow-publicznych` has only PDF reports. Each release is a new
`https://www.gov.pl/attachment/<uuid>`. The declaration `mf_public_debt.yaml` lands it through the
shared `bulk_file` pattern as entity `public_debt` (`url_from`, pattern `/attachment/`, `pick: last`;
`landing: inspect` lists every match). Version = Last-Modified (download time when absent); written
only when the SHA-256 changed. Restart unit: the workbook. Terms: gov.pl (register PLG-009). **Bronze to Gold (11 Nov 2026).** The workbook's cells go to `bronze.mf_public_debt_cells` (one row per non-empty cell: sheet, row, column, source text, number format; shared decoder `ingestion/common/xlsx_cells.py`, latest-only). Silver `silver.public_debt`: the six sheets in long form (`xlsx_wide_series`), unit `mln_pln` or `ratio` (the '%'-formatted debt-to-GDP rows). Gold: build stage `poc_build_public_finance.sql` (debt to GDP for State Treasury, PDP and general government EDP debt, quarterly and the 31 December value as the year (measure suffix `:YE`), which is the MF series of the v2 KPI `gg_debt_gdp` next to Eurostat (O31); the same debts and EDP debt by ESA instrument in million PLN). Schedule: Wednesdays 13:55 UTC. Dev probes 43084312730, 43085156243 reached www.gov.pl from Actions (an earlier refusal seen by the release-calendar probe did not recur); api.dane.gov.pl timed out from Actions, so it is not an alternative route.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)).

**Measure key.** `mf_public_debt:public_debt:<unit>:<sheet>:<block title>[#<n>]:<item label>[#<occurrence>]@<A|Q|M>`
(`mf_treasury_debt:treasury_debt:…` alike): every sheet, block (a header row) and item of the workbook as Silver
reads it (macro `xlsx_wide_series`), labels as published; `#<n>` only when a sheet has several blocks of one title,
the occurrence only for a label repeated in a block. One frequency per block from the months of its period ends
(only December A, only quarter ends Q, else M; the figures are stocks at the period end, so a 31 December value of a
quarterly or monthly block is that block's point). Unit as Silver names it: `mln_pln`, `ratio` (a fraction, 1 = 100
%; the curated stage's ×100 is not applied), `number` (Treasury duration). Poland only (`PL`), no breakdowns.

**Cells that are not plain observed values.** Ministry of Finance (public debt, Treasury debt, state budget): Silver
keeps numbers only, so a cell without a number (`b.d.`, `-`) is no row; a value that is not a finite number is not
loaded, nor a period end after the day of the workbook's version (a projection; none today), nor two period ends of
one measure in one period (both stay out; none today). No flags (`ok`).
