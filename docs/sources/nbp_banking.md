# NBP capital adequacy and senior loan officer survey (`nbp_banking`)

**Extraction (1 Dec 2026, registers PLG-038 and PLG-044, Tasks #3464 and #3465).** Narodowy Bank Polski publishes the
capital adequacy of the banking sector (COREP) and the senior loan officer opinion survey on bank lending policy and
credit demand ("Situation on the credit market") as complete workbooks at fixed URLs on static.nbp.pl, with the whole
history in every release. The nbp.pl pages that link the files answer runners with a bot-protection page, which we
never work around; the owner copied the links in a browser (30 Nov 2026, #2873), and static.nbp.pl answers runners
(robots.txt 404, no rules; Dev probe 46403991867, layout probe 46553206750). The declaration `nbp_banking.yaml` lands
the three files through the shared `bulk_file` pattern, one request at a time; version = Last-Modified, a copy is
written only when its SHA-256 changed (`snapshot`). Restart unit: one file.

| Entity | File | Register | Content |
|---|---|---|---|
| `capital_adequacy` | `dane/statystyka/inne/capital_adequacy_corep_its.xlsx` | PLG-038 | sheet `Capital_Ratio`: own funds, CET1 and Tier 1 capital, total risk exposure amount and its credit (standardised, IRB), operational (basic indicator) and market components, total capital, CET1 and Tier 1 ratios; sheet `Own_Funds`: CET1 components, Additional Tier 1 and Tier 2 capital; quarterly from March 2014 |
| `credit_survey_net` | `dane/rynek-kredytowy/source-net.xlsx` | PLG-044 | sheet `Time series`: 17 questions (credit standards, terms, their factors, loan demand; enterprises and households) with their items, net percentages, one survey a quarter from January 2004 |
| `credit_survey_dif` | `dane/rynek-kredytowy/source-dif.xlsx` | PLG-044 | the same rows as diffusion indices (the "considerably" answers weighted 100%, the "somewhat" answers 50%) |

Not declared: the banking-sector workbook `dane_sektora_bankowego_EN.xlsx` (PLG-037, 4.5 MB, 18 sheets), which is to
join this source as more entities; the Polish copies and the survey reports (PDF).

**Bronze to Gold.** Bronze `bronze.nbp_banking_cells`: every cell of each workbook (shared `xlsx_cells` decoder),
latest-only; a workbook whose sheets are not exactly the declared ones is rejected. Silver:
`silver.nbp_banking_capital_adequacy` (sheet × item × quarter) reads each column's item from the three heading rows
under 'Period' (a component under the nearest item at or left of its column, as the workbook nests them) and its unit
from the row below ('Stocks in PLN million', '%'); `silver.nbp_banking_credit_survey` (statistic × question × item ×
quarter) reads the questions ('Q.1: Credit standards (S)') and their items from column 2 and the survey quarters from
the two header rows. Both map the published texts to codes (a closed list for the capital items, the question number
and a slug of the item text for the survey), so a renamed or moved heading fails `not_null`/`accepted_values` or the
completeness tests instead of feeding another series. An empty cell is no row (never 0): the `Own_Funds` sheet leaves
cells empty for statistical confidentiality (its note), e.g. eligible profit for 2026Q2. Gold
(`poc_build_nbp_banking.sql`): every Silver value, block `capital_adequacy` (one measure per sheet × item) and block
`credit_survey` (one measure per statistic × question × item), all quarterly, Poland. Values as published: PLN
million, per cent, and the survey's fractions (unit `share`).

**Published zeros.** The basic indicator approach for operational risk is 0 from 2025Q1 (CRR3 removed it), Additional
Tier 1 capital is 0 in seven quarters of 2022-2023 and eligible profit in 2018Q2 (14 printed zeros in all); the
survey prints 0 where as many banks eased as tightened (1,211 of the 8,464 values of each file of 26 Oct 2026,
scattered between non-zero quarters). Both are kept as published.

**Survey dating.** Each survey column carries two quarters: the one its state questions (S) describe and the one its
prediction questions (P) ask about, which is the quarter in which the survey is run (the October 2026 survey: state
Q3.2026, prediction Q4.2026). Silver dates each value by the quarter its question refers to, so a prediction is never
dated after its survey. The surveys are dated by the prediction row and the state quarter is the one before it,
checked against the state row's text: the April 2020 survey prints its state quarter as 'Q1.2019' between Q4.2019 and
Q2.2020, a typo allowed by name in the model; any other mismatch fails `accepted_values` on `cell_status`. Q.3
carries no (S)/(P) mark and asks about the past three months, so it is S. Since February 2021 every answer is weighted
by the bank's share in the market segment (the net file's `Metadata` sheet).

**KPIs.** `bank_total_capital_ratio` gets the NBP series next to KNF's (`knf_banking`, published as a share; NBP's in
per cent, unit `pct`); `bank_cet1_ratio`, `credit_standards_housing_loans` and `credit_standards_consumer_loans` (Q.8
net percentages, fractions) are new, `draft`. Enterprises have no total in the survey (four items: large and small
and medium-sized enterprises × short and long term loans), so no enterprise KPI is set.

**Terms.** NBP website terms (https://static.nbp.pl/dokumenty/regulaminy/regulamin_nbppl_en.pdf): saving and copying
"for personal use", the source and a link to www.nbp.pl must be given; reuse is not stated, so the licence is
`unresolved` and the source stays internal until NBP answers. Schedule: two quarterly runs, the 6th of February, May,
August and November at 13:41 UTC (after the survey's late-January, April, July and October release) and the 24th of
March, June, September and December (COREP about ten weeks after the quarter); each run lands only the files that
changed.

## Gold by rule

Measure key: `nbp_banking:<block>:<unit>:<measure code>`; capital adequacy `<item>` (Capital_Ratio) or
`own_funds_<item>` (Own_Funds; that sheet repeats the CET1 total, kept on both), survey
`<net|diffusion>_q<question>_<item slug>`. One frequency (Q) per measure. Cells that are not plain observed values:
none are loaded; an empty or confidential cell is no row, a text in a value cell stops the build.
