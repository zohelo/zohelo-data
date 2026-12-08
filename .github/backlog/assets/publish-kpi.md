# Publishing a draft KPI (product owner, 2 Nov 2026)

Source for the `data/metadata/catalogue-v1/kpis-40/publish-*` Tasks. Rewritten for D51 (#3609): a KPI is a metric
under `warehouse/semantic_models/kpi/` over the facts, normalised through `gold.bridge_kpi_measure`; there is no
metrics table or model (`repo_check` fails a new `poc_metrics_*`). Each Task names its KPIs (`<k>`), the value-range
bounds and the fixture values; everything else is this recipe.

## Steps (per KPI `<k>`)

1. `python -m warehouse.semantic <k>` writes `warehouse/semantic_models/kpi/<k>.yml` (label and description
   from the KPI's definitions); commit the file as generated (`repo_check` `semantic models` compares it).
2. `warehouse/macros/value_range/<source_system>.sql` of each source of the KPI: the Task's bounds in `bounds`
   (docs/source-registration.md, "Value ranges"); `tests/kpi_value_range.sql` checks them from now on.
3. The KPI's row in `warehouse/seed_rows/kpi/` (D36: edited in place, in `_shared.csv` or in the file of the source
   whose pull request added it) and the status table of `.github/backlog/assets/catalogue-seeds.md`: `published`.
4. `warehouse/published/fixtures/catalog/catalog.json`: a `kpis[]` entry shaped like `population`, with the KPI's
   kpi.csv fields, `source_keys` and `geo_levels` as the Task says, periods `1990`–`2024`, status `published`.
5. `warehouse/published/fixtures/manifest.json`: a `metrics[]` entry shaped like `inflation`: the fact of the KPI's
   default frequency, `metric` `<k>`, `normalisation` `gold.bridge_kpi_measure`, the KPI's unit_key and
   frequency_default.
6. `warehouse/published/fixtures/kpi/<k>/latest.json`: the Task's values (synthetic, D26), in the layout of
   `fixtures/kpi/unemployment_rate/latest.json` (key order, 2-space indent, `checked_at` 2026-01-01T00:00:00Z); each
   value's `unit_key` is its kpi_measure unit_key, or the KPI's when that is empty. One row per value in the table of
   `.github/backlog/assets/latest-fixtures.md`.

## Trial (Dev · branch runs)

`dev/<task slug>_trial.py`: `warehouse/kpi.py` `read()` and `rows()` for the Task's KPIs (the rows `gold.publish`
exports); annotate one notice `kpi rows` with `{<k>: {source_system: rows}}` and the test
`tests/kpi_value_range.sql` result. It writes nothing. Run it on the branch, then delete `dev/` before the PR. A
KPI × source of the Task with 0 rows: comment the notice on the issue and stop.

## After the merge

The next Pipeline `silver/gold: build models` and `gold: publish` runs are green and the publish annotation lists
the KPIs under `written`. The zohelo and zohelo-bi fixture copies follow in their own Tasks.
