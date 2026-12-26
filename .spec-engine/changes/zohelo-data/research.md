# Research: zohelo-data

Step 3 of the design order, 26 Dec 2026, for all 18 parts of the [initial specification](initial-spec.md): comparable products, proven practices, standards and
layouts. Every finding quotes words from the linked page. The text under "What it means here" is our reading and names the findings and features it rests on;
it is a proposal for the specification, not a fact. A script opened every web page and found the words; for the PDF files (GSBPM, the European statistics quality
framework, the SDMX guide, the Polish act, the PxWeb slides and the study of forecasts) the words were compared with the downloaded text by hand-run script.
Pages of FRED, the OECD and ISO could not be opened from here: the ISO and DAMA lists come from secondary pages (arc42, Dataversity, Atlan), not from the standards.

A second AI session that did not write this text tried to disprove every finding and every conclusion, also against our code. All quotes held; about 40 conclusions or findings
were corrected or dropped, and 13 missing pages were added.

## Source register

- R-1 | Source register | product | "DBnomics is a free platform that aggregates publicly available economic data from national and international statistical institutions" | https://db.nomics.world/docs/ | 2026-12-26
- R-2 | Source register | product | "Since we reuse this work, we are effectively a data republisher that tries to process and understand data from a wide variety of sources, and present it to the public in a unified way." | https://docs.owid.io/projects/etl/architecture/ | 2026-12-26
- R-3 | Source register | product | "The metadata is ingested into ETL in the form of YAML files, which live next to the scripts." | https://docs.owid.io/projects/etl/architecture/metadata/ | 2026-12-26
- R-4 | Source register | product | "Every change from providers is archived, so that past revisions of time series remain accessible." | https://db.nomics.world/docs/ | 2026-12-26
- R-5 | Source register | practice | "Once you identify any third-party dependencies, at a minimum, design for the largest failure accounted for in their advertised SLAs." | https://sre.google/workbook/data-processing/ | 2026-12-26
- R-6 | Source register | standard | "It organizes data management into eleven connected knowledge areas with governance at the center." | https://atlan.com/dama-dmbok-framework/ | 2026-12-26
- R-7 | Source register | standard | "The GSBPM recognises several overarching processes with a strong statistical component" | https://www.istat.it/it/files//2021/09/GSBPM-v5_1.pdf | 2026-12-26
- R-8 | Source register | standard | "The regulation builds on the Open Data Directive and focuses on six categories with high social and economic potential: geospatial data, earth observation and environment, meteorological data, statistics, company ownership, and mobility data." | https://data.europa.eu/en/news-events/news/high-value-datasets-what-has-changed-and-what-will-come-next | 2026-12-26
- none | Source register | layout | it has no screen of its own; the catalogue page of a source is in Owner's portal

What it means here. Known and lacking here: comparable collectors keep the description of a source in a file beside its code (R-3) and state openly that they republish others' work (R-2). The register does both. For the order of work (feature 1.5) there is one public list: six kinds of data that EU law calls most valuable and wants free, readable by machine and offered in bulk (R-8, R-25). It also helps when asking for permissions (1.6). A publisher usually promises nothing, unlike a provider with a service agreement (R-5), so an entry should state the longest silence we accept.

## Fetching and original files

- R-9 | Fetching and original files | product | "Snapshot step: Take a snapshot of the upstream data product and store it." | https://docs.owid.io/projects/etl/architecture/workflow/ | 2026-12-26
- R-10 | Fetching and original files | product | "Incremental loading is the act of loading only new or changed data and not old records that we have already loaded." | https://dlthub.com/docs/general-usage/incremental-loading | 2026-12-26
- R-11 | Fetching and original files | product | "The challenge of incremental pipelines is that if we do not keep track of the state of the load (i.e., which increments were loaded and which are to be loaded), we may encounter issues." | https://dlthub.com/docs/general-usage/incremental-loading | 2026-12-26
- R-12 | Fetching and original files | practice | "To avoid retrying for too long, implementations typically cap their backoff to a maximum value." | https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/ | 2026-12-26
- R-13 | Fetching and original files | practice | "If errors are caused by load, retries can be ineffective if all clients retry at the same time." | https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/ | 2026-12-26
- R-14 | Fetching and original files | practice | "A timeout or failure doesn't necessarily mean that side effects haven't happened." | https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/ | 2026-12-26
- R-15 | Fetching and original files | practice | "The Circuit Breaker pattern helps prevent an application from repeatedly trying to run an operation that's likely to fail." | https://learn.microsoft.com/en-us/azure/architecture/patterns/circuit-breaker | 2026-12-26
- R-16 | Fetching and original files | standard | "If there are more than five consecutive redirects, crawlers" | https://www.rfc-editor.org/rfc/rfc9309.html | 2026-12-26
- R-17 | Fetching and original files | standard | "SHOULD NOT use the cached version for more than 24" | https://www.rfc-editor.org/rfc/rfc9309.html | 2026-12-26
- R-18 | Fetching and original files | standard | "Servers send the "Retry-After" header field to indicate how long the user" | https://www.rfc-editor.org/rfc/rfc9110.html | 2026-12-26
- R-19 | Fetching and original files | standard | "a User-Agent header field in each request unless specifically configured not" | https://www.rfc-editor.org/rfc/rfc9110.html | 2026-12-26
- R-20 | Fetching and original files | standard | "and a single enquiry cannot cover a period longer than 93 days." | https://api.nbp.pl/en.html | 2026-12-26
- R-21 | Fetching and original files | standard | "Bucket locks prevent the deletion and overwriting of objects in an R2 bucket for a specified period — or indefinitely." | https://developers.cloudflare.com/r2/buckets/bucket-locks/ | 2026-12-26
- R-22 | Fetching and original files | standard | "cafile, capath, cadata represent optional CA certificates to" | https://docs.python.org/3/library/ssl.html | 2026-12-26
- R-23 | Fetching and original files | standard | "The Eurostat database always contains the latest version of the datasets, meaning that there is no versioning or documentation of past versions of the data." | https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-introduction | 2026-12-26
- R-24 | Fetching and original files | standard | "If-None-Match is primarily used in conditional GET requests to enable" | https://www.rfc-editor.org/rfc/rfc9110.html | 2026-12-26
- R-25 | Fetching and original files | standard | "public bodies are mandated to make designated HVDs available free of charge, in machine-readable formats, and through APIs and bulk downloads where relevant" | https://data.europa.eu/en/news-events/news/high-value-datasets-what-has-changed-and-what-will-come-next | 2026-12-26
- none | Fetching and original files | layout | it has no screen of its own; run results are in Owner's portal and Operations

What it means here. Confirmed: keep the original first (R-9), take only what is new (R-10), remember how far the load got (R-11, feature 2.7). Checked against our code: the reader for Eurostat waits with a limit and random spread (R-12, R-13), stops after repeated refusals (R-15) and obeys Retry-After (R-18); the shared pattern used by most sources does not have the random spread, ignores Retry-After and remembers nothing between runs. The rule for robots.txt is kept (R-17). No fetcher uses the standard question "changed since?" (R-24) for feature 2.1. Eurostat keeps no past versions (R-23); DBnomics archives revisions of what it covers (R-4). Our Archive is a safe copy only while its retention does not delete, which has to be decided with 16.4 and 17.1. A lock on files is possible (R-21), but only for the Archive.

## Loading

- R-26 | Loading | product | "Bronze (Raw): Store everything exactly as it arrives." | https://learn.microsoft.com/en-us/fabric/onelake/onelake-medallion-lakehouse-architecture | 2026-12-26
- R-27 | Loading | product | "Enables reprocessing and auditing by retaining all historical data." | https://docs.databricks.com/aws/en/lakehouse/medallion | 2026-12-26
- R-28 | Loading | product | "freeze: This will raise an exception if data is encountered that does not fit the existing schema, so no data will be loaded to the destination." | https://dlthub.com/docs/general-usage/schema-contracts | 2026-12-26
- R-29 | Loading | practice | "To ensure against dropped data, Databricks recommends storing most fields as string, VARIANT, or binary to protect against unexpected schema changes." | https://docs.databricks.com/aws/en/lakehouse/medallion | 2026-12-26
- R-30 | Loading | practice | "Metadata columns might be added, such as the provenance or source of the data" | https://docs.databricks.com/aws/en/lakehouse/medallion | 2026-12-26
- R-31 | Loading | practice | "As demonstrated by this example, the secret to superior data integrity is proactive detection and rapid repair and recovery." | https://sre.google/sre-book/data-integrity/ | 2026-12-26
- R-32 | Loading | standard | "Iceberg guarantees that schema evolution changes are independent and free of side-effects, without rewriting files" | https://iceberg.apache.org/docs/latest/evolution/ | 2026-12-26
- R-33 | Loading | standard | "Provenance is information about entities, activities, and people involved in producing a piece of data or thing, which can be used" | https://www.w3.org/TR/prov-overview/ | 2026-12-26
- none | Loading | layout | it has no screen of its own; previews are in Owner's portal

What it means here. Confirmed: store as it arrives (R-26) and keep everything for a new load (R-27). There are two schools for changed columns: refuse (R-28) or store loosely and decide later (R-29). We refuse. That is safe only if the last good version stays (feature 3.3, not built): today the old rows go, and the older file has to be loaded again by hand. So 3.3 matters more than its size suggests.

## Cleaning

- R-34 | Cleaning | product | "Silver (Enriched): Fix errors, standardize formats, and remove duplicates." | https://learn.microsoft.com/en-us/fabric/onelake/onelake-medallion-lakehouse-architecture | 2026-12-26
- R-35 | Cleaning | product | "Data about customers and transactions is cleaned by dropping nulls and quarantining invalid records." | https://docs.databricks.com/aws/en/lakehouse/medallion | 2026-12-26
- R-36 | Cleaning | practice | "We highly recommend having a one-to-one relationship between sources and their corresponding staging model, and not having any other model reading from the source." | https://dbt-labs.github.io/dbt-project-evaluator/latest/rules/modeling/ | 2026-12-26
- R-37 | Cleaning | practice | "Databricks does not recommend writing to silver tables directly from ingestion." | https://docs.databricks.com/aws/en/lakehouse/medallion | 2026-12-26
- R-38 | Cleaning | practice | "Tidy datasets are easy to manipulate, model and visualize, and have a specific structure: each variable is a column, each observation is a row, and each type of observational unit is a table." | https://www.jstatsoft.org/article/view/v059i10 | 2026-12-26
- R-39 | Cleaning | standard | "National classifications are consistent with the" | https://ec.europa.eu/eurostat/documents/64157/4392716/ESS-QAF-V2.0-final.pdf | 2026-12-26
- R-40 | Cleaning | standard | "Use locale-neutral data representations" | https://www.w3.org/TR/dwbp/ | 2026-12-26
- R-41 | Cleaning | standard | "when no value is paired with an observation, the default code (“A” – Normal) can be assumed." | https://sdmx.org/news/version-2-3-of-cl_obs_status-released/ | 2026-12-26
- none | Cleaning | layout | it has no screen of its own; table pages are in Owner's portal

What it means here. Confirmed: one clean table per kind of data (R-38). An example that drops empty rows (R-35) must not be copied for statistics, where empty, secret and estimated carry meaning. The standard puts a status code beside the value, and no code means normal (R-41). For feature 4.3 this means: a missing, secret or estimated value must always carry a code.

## Shared dimensions

- R-42 | Shared dimensions | product | "Garden step: Harmonise the names of countries, genders and any other columns we may want to join on." | https://docs.owid.io/projects/etl/architecture/workflow/ | 2026-12-26
- R-43 | Shared dimensions | product | "Typically, harmonizing country names is done while developing the Garden step, and is consolidated into a JSON dictionary" | https://docs.owid.io/projects/etl/guides/harmonize-countries/ | 2026-12-26
- R-44 | Shared dimensions | product | "Dane i wskaźniki opisują miejscowości statystyczne, gminy, powiaty, województwa i Polskę" | https://bdl.stat.gov.pl/bdl/start | 2026-12-26
- R-45 | Shared dimensions | practice | "Dimension tables conform when attributes in separate dimension tables have the same column names and domain contents." | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/conformed-dimension/ | 2026-12-26
- R-46 | Shared dimensions | practice | "The rows of the matrix are business processes and the columns are dimensions." | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/enterprise-data-warehouse-bus-matrix/ | 2026-12-26
- R-47 | Shared dimensions | practice | "The date dimension is exempt from the surrogate key rule" | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/dimension-surrogate-key/ | 2026-12-26
- R-48 | Shared dimensions | practice | "therefore this technique destroys history." | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/type-1/ | 2026-12-26
- R-49 | Shared dimensions | practice | "create dedicated mapping tables rather than trying to force everything into a single structure" | https://docs.ataccama.com/ataccama-one-agentic/latest/reference-data/rdm-best-practices.html | 2026-12-26
- R-50 | Shared dimensions | practice | "Slowly changing dimension type 2 changes add a new row in the dimension with the updated attribute values." | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/type-2/ | 2026-12-26
- R-51 | Shared dimensions | practice | "When this dimensional context is eventually supplied, the placeholder dimension rows are updated with type 1 overwrites." | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/late-arriving-dimension/ | 2026-12-26
- R-52 | Shared dimensions | standard | "The statistical guidelines cover mainly two aspects: a) harmonisation of terminology, code lists" | https://sdmx.org/wp-content/uploads/SDMX_COG_2016_Introduction.pdf | 2026-12-26
- R-53 | Shared dimensions | standard | "The NUTS 2027 classification is valid from 1 January 2027." | https://ec.europa.eu/eurostat/web/nuts | 2026-12-26
- R-54 | Shared dimensions | standard | "When the classification is amended, the country concerned has to replace historical data by time series based on the new regional breakdown within 2 years." | https://ec.europa.eu/eurostat/web/nuts/history | 2026-12-26
- R-55 | Shared dimensions | standard | "Using common code lists enhances efficiency, simplifies maintenance, and reduces the need for complex mapping systems" | https://sdmx.org/guidelines/ | 2026-12-26
- R-56 | Shared dimensions | standard | "These LAUs are the building blocks of NUTS and comprise the EU’s municipalities and communes." | https://ec.europa.eu/eurostat/web/nuts/local-administrative-units | 2026-12-26
- R-57 | Shared dimensions | standard | "which is to be used for European statistics from 2025 onwards" | https://ec.europa.eu/eurostat/web/nace | 2026-12-26
- R-58 | Shared dimensions | standard | "This division has been slightly modified since its introduction." | https://stat.gov.pl/en/regional-statistics/classification-of-territorial-units/administrative-division-of-poland/ | 2026-12-26
- R-59 | Shared dimensions | standard | "three-digit numerical codes used for statistical processing purposes by the Statistics Division of the United Nations Secretariat" | https://unstats.un.org/unsd/methodology/m49/ | 2026-12-26
- R-60 | Shared dimensions | standard | "The decision on the statistics concerned and on the lengths of the time series for each domain is subject to a feasibility evaluation." | https://ec.europa.eu/eurostat/web/nuts/history | 2026-12-26
- none | Shared dimensions | layout | it has no screen of its own; lists of codes are shown on table pages in Owner's portal and in Data explorer

What it means here. Confirmed as the heart: the same names and contents across tables (R-45), planned in one grid of facts and dimensions (R-46), and separate mapping tables per publisher (R-49). Our World in Data harmonises countries by name (R-43); official codes for municipalities (R-56) and changes of borders go further. Coming soon: new NUTS regions are valid from 1 January 2027 (R-53). Countries have two years to replace old series (R-54), and not every series will be rebuilt (R-60), so versions of regions will exist side by side. The new list of economic activities applies from 2025 (R-57): it needs a version too. A member that arrives late gets a placeholder (R-51); a code we cannot match stays unmatched and is reported (5.10).

## Facts

- R-61 | Facts | product | "Gold (Curated): Organize for reports and dashboards." | https://learn.microsoft.com/en-us/fabric/onelake/onelake-medallion-lakehouse-architecture | 2026-12-26
- R-62 | Facts | practice | "Each proposed fact table grain results in a separate physical table; different grains must not be mixed in the same fact table." | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/grain/ | 2026-12-26
- R-63 | Facts | practice | "it is possible that the event merely records a set of dimensional entities coming together at a moment in time" | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/factless-fact-table/ | 2026-12-26
- R-64 | Facts | practice | "There is a date foreign key in the fact table for each critical milestone in the process." | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/accumulating-snapshot-fact-table/ | 2026-12-26
- R-65 | Facts | practice | "This degenerate dimension is placed in the fact table with the explicit acknowledgment that there is no associated dimension table." | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/degenerate-dimension/ | 2026-12-26
- R-66 | Facts | standard | "To locate an observation within the hypercube, one has at least to know the value of each" | https://www.w3.org/TR/vocab-data-cube/ | 2026-12-26
- R-67 | Facts | standard | "Having located an observation, we need certain metadata in order to be able to interpret it." | https://www.w3.org/TR/vocab-data-cube/ | 2026-12-26
- none | Facts | layout | it has no screen of its own; table and KPI pages are in Owner's portal

What it means here. Confirmed: one grain per table (R-62). Votes, laws and tenders are also standard shapes: a fact without a number (R-63) and a row with one date per step (R-64). A value needs every dimension that places it (R-66) and the description that explains it (R-67), which is feature 6.6.

## Data quality

- R-68 | Data quality | product | "Expectations provide greater insight into data quality metrics and allow you to fail updates or drop records when detecting invalid records." | https://docs.databricks.com/aws/en/ldp/expectations | 2026-12-26
- R-69 | Data quality | product | "Data Docs are human-readable documentation generated by GX that host your Expectation Suite definitions and Validation Results." | https://docs.greatexpectations.io/docs/core/introduction/gx_overview | 2026-12-26
- R-70 | Data quality | product | "A Data Contract is a formal agreement between data producers and data consumers" | https://docs.soda.io/data-testing | 2026-12-26
- R-71 | Data quality | product | "Related failures group into one incident and go to the right owner." | https://docs.elementary-data.com/features/data-tests | 2026-12-26
- R-72 | Data quality | practice | "Audit the data to make sure that it meets the data quality specifications." | https://lakefs.io/blog/data-engineering-patterns-write-audit-publish/ | 2026-12-26
- R-73 | Data quality | practice | "lists every model that does not meet the minimum testing requirement of testing primary keys." | https://dbt-labs.github.io/dbt-project-evaluator/latest/rules/testing/ | 2026-12-26
- R-74 | Data quality | practice | "Edge cases not yet seen in your actual data that you want to handle." | https://docs.getdbt.com/docs/build/unit-tests | 2026-12-26
- R-75 | Data quality | practice | "dbt strongly recommends only running unit tests in development or CI environments." | https://docs.getdbt.com/docs/build/unit-tests | 2026-12-26
- R-76 | Data quality | practice | "If severity: error, dbt will check the error_if condition first." | https://docs.getdbt.com/reference/resource-configs/severity | 2026-12-26
- R-77 | Data quality | practice | "A simple audit dimension row could contain one or more basic indicators of data quality" | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/audit-dimension/ | 2026-12-26
- R-78 | Data quality | standard | "Indicator 8.5: Revisions follow standard, well-established and transparent procedures." | https://ec.europa.eu/eurostat/documents/64157/4392716/ESS-QAF-V2.0-final.pdf | 2026-12-26
- R-79 | Data quality | standard | "differences between preliminary and revised estimates." | https://ec.europa.eu/eurostat/documents/64157/4392716/ESS-QAF-V2.0-final.pdf | 2026-12-26
- R-80 | Data quality | standard | "The ISO catalog abstract states that the model defines 15 data quality characteristics across these perspectives." | https://quality.arc42.org/standards/iso-iec-25012 | 2026-12-26
- R-81 | Data quality | standard | "Data should be sufficiently up to date for the intended decision/process." | https://quality.arc42.org/standards/iso-iec-25012 | 2026-12-26
- R-82 | Data quality | standard | "This sub-process is where statisticians validate the quality of the outputs produced, in" | https://www.istat.it/it/files//2021/09/GSBPM-v5_1.pdf | 2026-12-26
- R-83 | Data quality | layout | "All assets now have a single health status that combines the status of the most recent materialization, freshness, and asset checks." | https://docs.dagster.io/guides/observe/asset-health-status | 2026-12-26

What it means here. Confirmed: check before showing (R-72), split a warning from a stop (R-76), group failures of one cause (R-71). Statistical offices check a result before release (R-82), by comparing it with earlier results and with other data. For earlier results we have 7.1 and 7.4; against other sources only the view side by side (10.4) exists, and no feature checks it. **Gap.** Layout: one state per table, the worst of last run, freshness and checks (R-83). Revisions need a written procedure (R-78). The list of 15 data characteristics (R-80) is compared at the end of this file.

## Operations

- R-84 | Operations | product | "Freshness policies help you understand which of your assets have materialized recently and which ones are running behind" | https://docs.dagster.io/guides/observe/asset-freshness-policies | 2026-12-26
- R-85 | Operations | product | "The standard defines a generic model of dataset, job, and run entities uniquely identified using consistent naming strategies." | https://openlineage.io/docs/ | 2026-12-26
- R-86 | Operations | practice | "Use the freshness config to declare how fresh your source or model data should be." | https://docs.getdbt.com/reference/resource-properties/freshness | 2026-12-26
- R-87 | Operations | practice | "Effective alerting systems have good signal and very low noise." | https://sre.google/sre-book/monitoring-distributed-systems/ | 2026-12-26
- R-88 | Operations | practice | "Rules that generate alerts for humans should be simple to understand and represent a clear failure." | https://sre.google/sre-book/monitoring-distributed-systems/ | 2026-12-26
- R-89 | Operations | practice | "You could monitor each stage individually and offer an SLO on each one, but customers only care about the SLO for the sum of all stages." | https://sre.google/workbook/data-processing/ | 2026-12-26
- R-90 | Operations | practice | "However, the collective SRE experience has been that the periodic pipeline model is fragile." | https://sre.google/sre-book/data-processing-pipelines/ | 2026-12-26
- R-91 | Operations | practice | "It raises an alert as soon as a ping does not arrive on time." | https://healthchecks.io/docs/ | 2026-12-26
- R-92 | Operations | standard | "The schedule event can be delayed during periods of high loads of GitHub Actions workflow runs." | https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows | 2026-12-26
- R-93 | Operations | standard | "In a public repository, scheduled workflows are automatically disabled when no repository activity has occurred in 60 days." | https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows | 2026-12-26
- R-94 | Operations | standard | "When you limit concurrency, by default only one run can be pending in a concurrency group—any additional pending runs cancel the previous one." | https://docs.github.com/en/actions/concepts/workflows-and-actions/concurrency | 2026-12-26
- R-95 | Operations | standard | "Each job in a workflow can run for up to 6 hours of execution time." | https://docs.github.com/en/actions/reference/limits | 2026-12-26
- R-96 | Operations | layout | "They require an icon, a shape, a meaningful color, and a descriptive inline label." | https://carbondesignsystem.com/patterns/status-indicator-pattern/ | 2026-12-26
- R-97 | Operations | layout | "The Grid View is the primary interface for inspecting Dag runs and task states." | https://airflow.apache.org/docs/apache-airflow/stable/ui.html | 2026-12-26
- R-98 | Operations | layout | "Identify failed or retried tasks by color and tooltip" | https://airflow.apache.org/docs/apache-airflow/stable/ui.html | 2026-12-26
- R-99 | Operations | layout | "This page is useful for quickly assessing the health of your environment" | https://airflow.apache.org/docs/apache-airflow/stable/ui.html | 2026-12-26

What it means here. Confirmed: an alert must be rare and mean a real failure (R-87, R-88); the promise to the user counts, not each step (R-89). The free scheduler may start late (R-92), which is why an outside clock exists; runs on a clock also become fragile as volume grows (R-90). By default only one run can wait in a queue and later ones cancel it (R-94); builds already have their own queue. What is missing is an alarm for silence: a call when an expected run did not happen at all (R-91). Layout: a grid of runs by source and day with state shown by shape, colour and word (R-96, R-97), and one page of health (R-99).

## Access, terms and privacy

- R-100 | Access, terms and privacy | product | "Creative Commons BY license. You have the permission to use, distribute, and reproduce these in any medium, provided the source and authors are credited." | https://ourworldindata.org/redesigning-our-interactive-data-visualizations | 2026-12-26
- R-101 | Access, terms and privacy | product | "The data produced by third parties and made available by Our World in Data is subject to the license terms from the original third-party authors." | https://ourworldindata.org/redesigning-our-interactive-data-visualizations | 2026-12-26
- R-102 | Access, terms and privacy | practice | "Dependabot alerts help you find and fix vulnerable dependencies before they become security risks." | https://docs.github.com/en/code-security/dependabot/dependabot-alerts/about-dependabot-alerts | 2026-12-26
- R-103 | Access, terms and privacy | practice | "Actions let you grant or deny permission to a certain user or user group." | https://developers.cloudflare.com/cloudflare-one/access-controls/policies/ | 2026-12-26
- R-104 | Access, terms and privacy | standard | "Reuse of statistical data, metadata, publications, and other dissemination tools published on this website for commercial or non-commercial purposes is authorised provided the source is acknowledged." | https://ec.europa.eu/eurostat/help/copyright-notice | 2026-12-26
- R-105 | Access, terms and privacy | standard | "Data identified as belonging to sources other than Eurostat." | https://ec.europa.eu/eurostat/help/copyright-notice | 2026-12-26
- R-106 | Access, terms and privacy | standard | "adequate, relevant and limited to what is necessary in relation to the purposes for which they are processed (‘data minimisation’);" | https://gdpr-info.eu/art-5-gdpr/ | 2026-12-26
- R-107 | Access, terms and privacy | standard | "Provide data license information" | https://www.w3.org/TR/dwbp/ | 2026-12-26
- R-108 | Access, terms and privacy | standard | "When reuse involves translations of publications or modifications to the data or text, this must be stated clearly to the end user of the information." | https://ec.europa.eu/eurostat/help/copyright-notice | 2026-12-26
- R-109 | Access, terms and privacy | standard | "you must distribute your contributions under the same license as the original." | https://creativecommons.org/licenses/by-sa/4.0/deed.en | 2026-12-26
- R-110 | Access, terms and privacy | standard | "provide a link to the license, and indicate if changes were made" | https://creativecommons.org/licenses/by/4.0/deed.en | 2026-12-26
- R-111 | Access, terms and privacy | standard | "For JWTs used for API access control, require and validate iss, aud, and exp by default" | https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html | 2026-12-26
- R-112 | Access, terms and privacy | standard | "Pin references to actions to a commit SHA in your workflow files." | https://docs.github.com/en/actions/reference/security/secure-use | 2026-12-26
- R-113 | Access, terms and privacy | standard | "You should therefore make sure that the GITHUB_TOKEN is granted the minimum required permissions." | https://docs.github.com/en/actions/reference/security/secure-use | 2026-12-26
- R-114 | Access, terms and privacy | standard | "dotyczące obowiązku poinformowania o źródle, czasie wytworzenia i pozyskania informacji sektora publicznego" | https://api.sejm.gov.pl/eli/acts/DU/2023/1524/text/T/D20231524L.pdf | 2026-12-26
- R-115 | Access, terms and privacy | standard | "dotyczące obowiązku poinformowania o przetworzeniu informacji sektora publicznego ponownie wykorzystywanych" | https://api.sejm.gov.pl/eli/acts/DU/2023/1524/text/T/D20231524L.pdf | 2026-12-26
- R-116 | Access, terms and privacy | standard | "it introduces a new right for press publishers to be remunerated for the use of newspapers and magazines by online service providers" | https://digital-strategy.ec.europa.eu/en/faqs/copyright-reform-questions-and-answers | 2026-12-26
- R-117 | Access, terms and privacy | standard | "The degree to which a product or system protects information and data so that persons or other products or systems have the degree of data access appropriate to their types and levels of authorization." | https://quality.arc42.org/standards/iso-25010 | 2026-12-26
- R-118 | Access, terms and privacy | standard | "The following Eurostat data and documents may not be reused for commercial purposes, but non-commercial reuse is possible without restriction:" | https://ec.europa.eu/eurostat/help/copyright-notice | 2026-12-26
- R-119 | Access, terms and privacy | standard | "A disclaimer regarding the non-responsibility of Eurostat shall be included." | https://ec.europa.eu/eurostat/help/copyright-notice | 2026-12-26
- R-120 | Access, terms and privacy | standard | "Non-original databases can also be protected if the investment in obtaining, verifying and presenting the data was substantial." | https://digital-strategy.ec.europa.eu/en/policies/protection-databases | 2026-12-26
- R-121 | Access, terms and privacy | standard | "the provision of such information proves impossible or would involve a disproportionate effort, in particular for processing for archiving purposes in the public interest, scientific or historical research purposes or statistical purposes" | https://gdpr-info.eu/art-14-gdpr/ | 2026-12-26
- R-122 | Access, terms and privacy | standard | "The best measure is to lock your workflow dependencies with a lockfile." | https://docs.github.com/en/actions/reference/security/secure-use | 2026-12-26
- none | Access, terms and privacy | layout | the sign-in page is the provider's; the credit line under a number is in Published data and access

What it means here. Confirmed: credit, link to the terms, and a note that data was changed (R-108, R-110). For changed Eurostat data also a sentence that Eurostat is not responsible (R-119); our credit line does not have it. **To correct:** part of Eurostat's data, of other owners and of countries outside the EU, may not be used commercially (R-118, R-105), while we give all Eurostat data one "commercial: yes". Terms are needed per dataset and area. Polish law lets an office ask for the source, the time it was made and obtained, and a note on processing (R-114, R-115), so the time of download belongs to the credit line. Share-alike data passes its terms on (R-109). A whole database can be protected even when its facts are free (R-120). When data about persons comes from a register, they have a right to be told, with an exception for research and statistics (R-121); features 5.9 and 9.5 must state which one we use. The sign-in must check who issued the pass, for whom and until when (R-111); feature 9.1 will state all three. Workflow parts are pinned (R-112); a lockfile is now the better way (R-122).

## Measures and KPIs

- R-123 | Measures and KPIs | product | "An indicator (also commonly called 'variable') is a collection of data points (usually a time series) with metadata." | https://docs.owid.io/projects/etl/architecture/metadata/reference/ | 2026-12-26
- R-124 | Measures and KPIs | product | "After building semantic models, it's time to start adding metrics." | https://docs.getdbt.com/docs/build/metrics-overview | 2026-12-26
- R-125 | Measures and KPIs | product | "An indicator's presentation defines how the indicator's metadata will be shown on our website (e.g. in data pages)." | https://docs.owid.io/projects/etl/architecture/metadata/reference/ | 2026-12-26
- R-126 | Measures and KPIs | product | "Browse metrics by category, owner, or popularity, explore any metric over time in the Metrics Explorer" | https://docs.lightdash.com/guides/metrics-catalog/ | 2026-12-26
- R-127 | Measures and KPIs | product | "In MetricFlow, derived metrics are metrics created by defining an expression using other metrics." | https://docs.getdbt.com/docs/build/derived | 2026-12-26
- R-128 | Measures and KPIs | product | "Number of decimal places to show in charts (and in the table tab)." | https://docs.owid.io/projects/etl/architecture/metadata/reference/ | 2026-12-26
- R-129 | Measures and KPIs | practice | "Finally, some measures are completely non-additive, such as ratios." | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/ | 2026-12-26
- R-130 | Measures and KPIs | practice | "a convenient technique is to store the facts once in the table at an agreed standard unit of measure" | https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/multiple-units-of-measure/ | 2026-12-26
- R-131 | Measures and KPIs | practice | "Because of missing data, aggregates for groups of economies should be treated as approximations of unknown totals or average values." | https://datahelpdesk.worldbank.org/knowledgebase/articles/906531-methodologies | 2026-12-26
- R-132 | Measures and KPIs | standard | "The HICP is computed as a chain-linked Laspeyres-type index." | https://ec.europa.eu/eurostat/web/hicp/methodology | 2026-12-26
- R-133 | Measures and KPIs | layout | "A searchable, filterable table of all your project metrics." | https://docs.lightdash.com/guides/metrics-catalog/ | 2026-12-26

What it means here. Confirmed: an indicator is a series with its description (R-123), with calculated ones built from others (R-127) and decimals set per indicator (R-128). Ratios cannot be added (R-129). Totals of groups with missing members are approximations (R-131). We propose to say so, or to show nothing above a set share of missing members; our rule for adding up does not cover it yet. Layout: one searchable, filterable table of measures (R-133).

## Catalogue and origin

- R-134 | Catalogue and origin | product | "Exposures make it possible to define and describe a downstream use of your dbt project, such as in a dashboard, application, or data science pipeline." | https://docs.getdbt.com/docs/build/exposures | 2026-12-26
- R-135 | Catalogue and origin | product | "For example, you can use Catalog Explorer to view schema details, preview sample data, see table and model details, and explore entity relationships." | https://docs.databricks.com/aws/en/catalog-explorer/ | 2026-12-26
- R-136 | Catalogue and origin | product | "Discovering data among thousands of datasets is hard without rich metadata and faceted search." | https://docs.open-metadata.org/latest/how-to-guides/data-discovery | 2026-12-26
- R-137 | Catalogue and origin | product | "Data lineage shows where data in Databricks came from and where it goes: which queries and files populate a table, which jobs and notebooks transform it, and which dashboards consume the results." | https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-lineage | 2026-12-26
- R-138 | Catalogue and origin | product | "Promoted: When an item has the Promoted badge, it means that the item creators think the item is ready for sharing and reuse." | https://learn.microsoft.com/en-us/fabric/governance/endorsement-overview | 2026-12-26
- R-139 | Catalogue and origin | product | "You can view lineage under the Lineage tab, in an Explorer visualization or the Impact Analysis tool." | https://docs.datahub.com/docs/features/feature-guides/lineage | 2026-12-26
- R-140 | Catalogue and origin | practice | "Perform impact analysis: Before changing or deleting a table or column, identify the downstream tables, jobs, and dashboards that depend on it." | https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-lineage | 2026-12-26
- R-141 | Catalogue and origin | practice | "Participants expect a more advanced and user-friendly search system that includes familiar features like autocomplete, suggestions, and filtering options" | https://gov.scot/publications/statistics-gov-scot-improvement-project-report-discovery-user-research/pages/7 | 2026-12-26
- R-142 | Catalogue and origin | standard | "DCAT is an RDF vocabulary designed to facilitate interoperability between data catalogs published on the Web." | https://www.w3.org/TR/vocab-dcat-3/ | 2026-12-26
- R-143 | Catalogue and origin | layout | "The full-page search experience gives you more space to see results, more metadata for your objects, and more filters to narrow down your results." | https://docs.databricks.com/aws/en/search/ | 2026-12-26
- R-144 | Catalogue and origin | layout | "Always include the number of search results, including for searches with no results." | https://carbondesignsystem.com/patterns/search-pattern/ | 2026-12-26
- R-145 | Catalogue and origin | layout | "Search is at the front and center of OpenMetadata and is available in the top Menu bar across all the different pages." | https://docs.open-metadata.org/latest/how-to-guides/data-discovery/discover | 2026-12-26
- R-146 | Catalogue and origin | layout | "Advanced queries and the filter sidebar helps fine tuning queries." | https://docs.datahub.com/docs/how/search | 2026-12-26

What it means here. Confirmed: search with filters (R-136, R-146) that is always in reach (R-145) and shows the number of results (R-144); origin in both directions (R-137) used before a change (R-140); a mark for what is ready for use, by its maker (R-138) or, as with us, by a rule. Poor search keeps people from finding datasets (R-141). A standard way to describe datasets exists (R-142); it is worth following only once outsiders read the catalogue.

## Published data and access

- R-147 | Published data and access | product | "All data is standardized into a common format to simplify search, access, and analysis." | https://db.nomics.world/docs/ | 2026-12-26
- R-148 | Published data and access | product | "This is the citation of the original data obtained from the source, prior to any processing or adaptation by Our World in Data." | https://ourworldindata.org/grapher/life-expectancy | 2026-12-26
- R-149 | Published data and access | product | "Now we use Write-Audit-Publish to make the data available in a controlled way." | https://lakefs.io/blog/data-engineering-patterns-write-audit-publish/ | 2026-12-26
- R-150 | Published data and access | product | "search of the catalog, the metadata of a record, and the values of a series with their unit, period, status, release, and source" | https://worldbank.github.io/ai4data/docs/mcp/mcp-for-official-statistics | 2026-12-26
- R-151 | Published data and access | product | "gives AI agents access to the Data Commons knowledge graph and returns data related to statistical variables, topics, and observations" | https://docs.datacommons.org/mcp/ | 2026-12-26
- R-152 | Published data and access | product | "Returns the data used in the chart as a CSV file." | https://docs.owid.io/projects/etl/api/chart-api/ | 2026-12-26
- R-153 | Published data and access | practice | "When enforced, your contract must include every column's name and data_type" | https://docs.getdbt.com/docs/mesh/govern/model-contracts | 2026-12-26
- R-154 | Published data and access | practice | "When the producer of that model needs to make significant changes, how can they avoid breaking the queries of its users downstream?" | https://docs.getdbt.com/docs/mesh/govern/model-versions | 2026-12-26
- R-155 | Published data and access | practice | "This strong consistency ensures that operations against R2 see the latest (accurate) state" | https://developers.cloudflare.com/r2/reference/consistency/ | 2026-12-26
- R-156 | Published data and access | practice | "Parallel change, also known as expand and contract, is a pattern to" | https://martinfowler.com/bliki/ParallelChange.html | 2026-12-26
- R-157 | Published data and access | practice | "Incomplete records and unstable identifiers pass through to every client." | https://worldbank.github.io/ai4data/docs/mcp/mcp-for-official-statistics | 2026-12-26
- R-158 | Published data and access | practice | "The fields follow the SDMX cross-domain concepts so that a client built for one office works for another." | https://worldbank.github.io/ai4data/docs/mcp/mcp-for-official-statistics | 2026-12-26
- R-159 | Published data and access | standard | "MAJOR version when you make incompatible API changes" | https://semver.org/ | 2026-12-26
- R-160 | Published data and access | standard | "Indicator 6.3 – Errors discovered in published statistics are corrected at the earliest" | https://ec.europa.eu/eurostat/documents/64157/4392716/ESS-QAF-V2.0-final.pdf | 2026-12-26
- R-161 | Published data and access | standard | "A publicly available and easily accessible release calendar" | https://ec.europa.eu/eurostat/documents/64157/4392716/ESS-QAF-V2.0-final.pdf | 2026-12-26
- R-162 | Published data and access | standard | "A calendar of revisions is compiled and publicly available." | https://ec.europa.eu/eurostat/documents/64157/4392716/ESS-QAF-V2.0-final.pdf | 2026-12-26
- R-163 | Published data and access | standard | "This means that you can re-use the content provided you acknowledge the source and indicate any changes you have made." | https://ec.europa.eu/eurostat/help/copyright-notice | 2026-12-26
- R-164 | Published data and access | standard | "Use persistent URIs as identifiers of datasets" | https://www.w3.org/TR/dwbp/ | 2026-12-26
- R-165 | Published data and access | standard | "Provide data quality information" | https://www.w3.org/TR/dwbp/ | 2026-12-26
- R-166 | Published data and access | standard | "addition of spdx:checksum property and spdx:Checksum class to provide digest for DCAT distributions" | https://www.w3.org/TR/vocab-dcat-3/ | 2026-12-26
- R-167 | Published data and access | standard | "The Model Context Protocol (MCP) allows servers to expose tools that can be invoked by" | https://modelcontextprotocol.io/specification/2025-06-18/server/tools | 2026-12-26
- R-168 | Published data and access | standard | "There is no mechanism within CSV to indicate the type of data in a particular column, or whether values in a particular column must be unique." | https://www.w3.org/TR/tabular-data-primer/ | 2026-12-26
- R-169 | Published data and access | standard | "appropriate rules on confidentiality according to either organisation policies and rules, or to the" | https://www.istat.it/it/files//2021/09/GSBPM-v5_1.pdf | 2026-12-26
- R-170 | Published data and access | layout | "In each of our visualizations, the source of the data is always displayed prominently." | https://ourworldindata.org/redesigning-our-interactive-data-visualizations | 2026-12-26

What it means here. The strongest finding: the World Bank describes access for AI assistants with the same three steps the owner wished for: search, describe, get values (R-150), with unit, period, status, release date and source on each value, in fields that follow a common standard (R-158). Two warnings: poor descriptions and changing identifiers reach every client (R-157). We therefore propose descriptions (10.1), one list (11.5) and fixed identifiers before the access itself (12.5). Also: write, check, then show (R-149); say when a change breaks readers (R-159); a CSV cannot describe itself (R-168).

## Owner's portal

- R-171 | Owner's portal | product | "The page has two main areas: the explorer pane on the left for navigating tables and files, and the main view on the right for previewing and interacting with the selected item." | https://learn.microsoft.com/en-us/fabric/data-engineering/navigate-lakehouse-explorer | 2026-12-26
- R-172 | Owner's portal | product | "The UI shows the number of rows, the name and type of each column, and a profile of the data in each column." | https://duckdb.org/2025/03/12/duckdb-ui | 2026-12-26
- R-173 | Owner's portal | product | "Rich search experience which allows for quick ‘Google-style’ keyword search and filtering." | https://ckan.org/features | 2026-12-26
- R-174 | Owner's portal | practice | "Filters need to be discoverable, quick, and powerful." | https://www.nngroup.com/articles/data-tables/ | 2026-12-26
- R-175 | Owner's portal | practice | "As a rule of thumb, percent-done progress indicators should be used for operations taking more than about 10 seconds." | https://www.nngroup.com/articles/response-times-3-important-limits/ | 2026-12-26
- R-176 | Owner's portal | practice | "Hide or minimize the use of obscure error codes or abbreviations; show them for technical diagnostic purposes only." | https://www.nngroup.com/articles/error-message-guidelines/ | 2026-12-26
- R-177 | Owner's portal | practice | "Use filters for Dag status, schedule state, and tags" | https://airflow.apache.org/docs/apache-airflow/stable/ui.html | 2026-12-26
- R-178 | Owner's portal | practice | "because there is no system feedback provided, the user cannot know whether there truly are no details to display, whether an error has occurred, or whether the system is still processing the request." | https://www.nngroup.com/articles/empty-state-interface-design/ | 2026-12-26
- R-179 | Owner's portal | standard | "When using a keyboard to navigate a tree, a visual keyboard indicator informs the user which item is focused." | https://www.w3.org/WAI/ARIA/apg/patterns/treeview/ | 2026-12-26
- R-180 | Owner's portal | standard | "Only one of the focusable elements contained by the grid is included in the page tab sequence." | https://www.w3.org/WAI/ARIA/apg/patterns/grid/ | 2026-12-26
- R-181 | Owner's portal | standard | "A caption helps users find, navigate and understand tables." | https://design-system.service.gov.uk/components/table/ | 2026-12-26
- R-182 | Owner's portal | standard | "The size of the target for pointer inputs is at least 24 by 24 CSS pixels" | https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html | 2026-12-26
- R-183 | Owner's portal | standard | "status messages can be programmatically determined through role or properties such that they can be presented to the user by assistive technologies without receiving focus." | https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html | 2026-12-26
- R-184 | Owner's portal | standard | "a contrast ratio of at least 4.5:1, except for the following" | https://www.w3.org/TR/WCAG22/ | 2026-12-26
- R-185 | Owner's portal | layout | "When you select a table, the main view shows the table data in a preview datagrid." | https://learn.microsoft.com/en-us/fabric/data-engineering/navigate-lakehouse-explorer | 2026-12-26
- R-186 | Owner's portal | layout | "You can use the “Preview data” button near the top right to inspect the first 100 rows." | https://duckdb.org/2025/03/12/duckdb-ui | 2026-12-26
- R-187 | Owner's portal | layout | "The left sidebar holds navigation, your favorites, and your databases." | https://motherduck.com/docs/getting-started/interfaces/motherduck-quick-tour/ | 2026-12-26
- R-188 | Owner's portal | layout | "Column Explorer: statistics for each column in the results." | https://motherduck.com/docs/getting-started/interfaces/motherduck-quick-tour/ | 2026-12-26
- R-189 | Owner's portal | layout | "The status bar indicates the query status, duration of the run, and number of rows and columns returned in results." | https://learn.microsoft.com/en-us/fabric/data-warehouse/sql-query-editor | 2026-12-26
- R-190 | Owner's portal | layout | "If the query returns more than 10,000 rows, the preview shows only the first 10,000 rows." | https://learn.microsoft.com/en-us/fabric/data-warehouse/sql-query-editor | 2026-12-26
- R-191 | Owner's portal | layout | "Freeze header rows and header columns (if the table is larger than the screen)." | https://www.nngroup.com/articles/data-tables/ | 2026-12-26
- R-192 | Owner's portal | layout | "When comparing columns of numbers, align the numbers to the right in table cells." | https://design-system.service.gov.uk/components/table/ | 2026-12-26
- R-193 | Owner's portal | layout | "When we know the number of loading child nodes, show "skeleton" nodes until the nodes finish loading." | https://primer.style/product/components/tree-view/ | 2026-12-26
- R-194 | Owner's portal | layout | "If a table is sortable, one column must be sorted by default." | https://primer.style/product/components/data-table/ | 2026-12-26
- R-195 | Owner's portal | layout | "If there is an actionable next step, include a direct link in your message copy or a primary action button to make that action fast." | https://carbondesignsystem.com/patterns/empty-states-pattern/ | 2026-12-26
- R-196 | Owner's portal | layout | "The overall health status for an asset becomes the most elevated status from among each of the health components." | https://docs.dagster.io/guides/observe/asset-health-status | 2026-12-26

What it means here. Confirmed: tree on the left, content on the right (R-171, R-185); a limited preview (R-190), and we add that the screen says so; a line with state, time and rows after a query (R-189); empty, loading and failed look different (R-178); numbers to the right (R-192); headers stay in view (R-191). Read in our code, not seen on screen: headers stay, the three states differ, a query says when it was cut; numbers are not aligned right, and a table preview does not say that it shows only 50 rows. For the page per source and the list of what is late or broken (13.3, 13.5): one health state per table, the worst of its parts (R-196).

## Data explorer

- R-197 | Data explorer | product | "Users can select and change the view by clicking on the tabs presented in the data display section of each dataset" | https://ec.europa.eu/eurostat/en/web/user-guides/data-browser/data-selection-display/display-options | 2026-12-26
- R-198 | Data explorer | product | "Dane roczne i krótkookresowe z wybranej dziedziny tematycznej dla wielu jednostek terytorialnych (administracyjnych i statystycznych)." | https://bdl.stat.gov.pl/bdl/start | 2026-12-26
- R-199 | Data explorer | product | "contain statistical tables from which you can select the figures you need, save them, make simple calculations or form statistical graphs from them" | https://stat.fi/en/services/statistical-data-services/statistical-databases/user-instructions | 2026-12-26
- R-200 | Data explorer | product | "You can arrange rows and columns exactly as you want using drag and drop." | https://www.ssb.no/en/statbank/hvordan-bruke-statistikkbanken/pxweb2 | 2026-12-26
- R-201 | Data explorer | product | "The maximum number of data cells per download has now been increased from 150,000 to 400,000" | https://www.ssb.no/en/statbank/hvordan-bruke-statistikkbanken/pxweb2 | 2026-12-26
- R-202 | Data explorer | product | "For each selected series, choose your Aggregation Rule" | https://databank.worldbank.org/reports.aspx?source=world-development-indicators | 2026-12-26
- R-203 | Data explorer | product | "This page shows the series of a dataset and allows users to filter them by dimensions." | https://docs.db.nomics.world/website/ | 2026-12-26
- R-204 | Data explorer | product | "Due to technical limitations, it is not possible to download more than 1000 series at once from the website." | https://docs.db.nomics.world/website/ | 2026-12-26
- R-205 | Data explorer | practice | "a more streamlined user journey that starts with simple options and progressively reveals more complex features" | https://gov.scot/publications/statistics-gov-scot-improvement-project-report-discovery-user-research/pages/7 | 2026-12-26
- R-206 | Data explorer | practice | "Progressive disclosure defers advanced or rarely used features to a secondary screen, making applications easier to learn and less error-prone." | https://www.nngroup.com/articles/progressive-disclosure/ | 2026-12-26
- R-207 | Data explorer | practice | "Results pages that refresh too soon or shift the page position disrupt the filtering process." | https://www.nngroup.com/articles/applying-filters/ | 2026-12-26
- R-208 | Data explorer | practice | "The search on Statbank's start page now includes all variables and classifications" | https://www.ssb.no/en/statbank/hvordan-bruke-statistikkbanken/pxweb2 | 2026-12-26
- R-209 | Data explorer | practice | "Old usage for 130.000+ cells = 850MB+" | https://www.scb.se/globalassets/vara-tjanster/px-programmen/px-meeting2026/pxweb2-after-release_sjur_web.pdf | 2026-12-26
- R-210 | Data explorer | practice | "At least one value must be selected from the boxes marked as Mandatory." | https://stat.fi/en/services/statistical-data-services/statistical-databases/user-instructions | 2026-12-26
- R-211 | Data explorer | standard | "Only one of the focusable elements contained by the grid is included in the page tab sequence." | https://www.w3.org/WAI/ARIA/apg/patterns/grid/ | 2026-12-26
- R-212 | Data explorer | standard | "The degree to which a product or system can be operated by specified users to achieve specified goals with effectiveness, efficiency and satisfaction in a specified context of use." | https://quality.arc42.org/standards/iso-25010 | 2026-12-26
- R-213 | Data explorer | layout | "data selection and dataset layout to customise the dataset and its layout, located in the middle" | https://ec.europa.eu/eurostat/web/user-guides/data-browser/introduction-navigation-data/dataset-navigation | 2026-12-26
- R-214 | Data explorer | layout | "By default, each dataset shows a predefined view which consists of preselected positions in each dimension." | https://ec.europa.eu/eurostat/en/web/user-guides/data-browser/data-selection-display/customise-data-selection | 2026-12-26
- R-215 | Data explorer | layout | "Each box represents an available dimension of the dataset and has a title" | https://ec.europa.eu/eurostat/en/web/user-guides/data-browser/data-selection-display/customise-layout | 2026-12-26
- R-216 | Data explorer | layout | "Their rows can be re-sorted by clicking on the column headings, and include summary statistics when a range of years has been selected using the timeline slider." | https://ourworldindata.org/redesigning-our-interactive-data-visualizations | 2026-12-26
- R-217 | Data explorer | layout | "The user selects multiple filters and then takes an additional action to apply the filters." | https://carbondesignsystem.com/patterns/filtering/ | 2026-12-26
- R-218 | Data explorer | layout | "Users without an EU Login account can generate a bookmark link by clicking the Copy dataset URL button." | https://ec.europa.eu/eurostat/en/web/user-guides/data-browser/data-selection-display/save | 2026-12-26

What it means here. Eurostat puts title, selection and table on one screen (R-213, R-215) and opens with a sensible first view (R-214). Finland starts from an empty form with mandatory boxes (R-210) and shows the table second. We propose the Eurostat shape, with the finer choices hidden at first (R-205, R-206), rearranging of rows and columns (R-200), and a link that opens the same view without an account (R-218). Limits are stated openly: 400,000 cells in Norway (R-201), 1,000 series at DBnomics (R-204). A big table needs only its visible part drawn (R-209). DataBank lets the user pick a rule for adding up for groups he makes (R-202); ours should be fixed by the measure. The nearest product is DBnomics: many publishers in one search, filters by dimension (R-203). What we saw on none of the pages is data down to the Polish gmina beside other publishers, with one definition per measure.

## Topics

- R-219 | Topics | product | "The resulting numbers are then scaled on a range of 0 to 100 based on a topic’s proportion to all searches on all topics." | https://support.google.com/trends/answer/4365533?hl=en | 2026-12-26
- R-220 | Topics | product | "Thus, the timeline reports volume as a percentage of all global coverage monitored by GDELT." | https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/ | 2026-12-26
- R-221 | Topics | product | "Page view analytics provides data about page views for Wikimedia projects." | https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html | 2026-12-26
- R-222 | Topics | practice | "divides the number of matching articles by the total number of all articles monitored by GDELT in each time step" | https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/ | 2026-12-26
- R-223 | Topics | practice | "Otherwise, places with the most search volume would always be ranked highest." | https://support.google.com/trends/answer/4365533?hl=en | 2026-12-26
- R-224 | Topics | practice | "a dramatic increase in attention to an issue (above the norm) for a limited time period" | https://arxiv.org/html/2404.09299v2 | 2026-12-26
- R-225 | Topics | standard | "The directive explicitly excludes 'individual words and very short extracts' of press publications" | https://digital-strategy.ec.europa.eu/en/faqs/copyright-reform-questions-and-answers | 2026-12-26
- R-226 | Topics | standard | "Acts of hyperlinking are explicitly excluded from the scope of the new Directive" | https://digital-strategy.ec.europa.eu/en/faqs/copyright-reform-questions-and-answers | 2026-12-26
- R-227 | Topics | layout | "To the right of the map, you also see a list of regions or cities ranked according to the term’s popularity." | https://support.google.com/trends/answer/4355212?hl=en | 2026-12-26
- R-228 | Topics | layout | "produces a popup as you mouse over the timeline that shows you the top 10 most relevant articles at each timestep" | https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/ | 2026-12-26
- R-229 | Topics | layout | "Bucketed traffic for the trend within the selected timeframe, with % growth vs. predicted baseline." | https://support.google.com/trends/answer/3076011?hl=en | 2026-12-26

What it means here. GDELT and Google report shares of everything collected, never raw counts (R-220, R-222, R-223). With us the GDELT signal is a share; headlines and Wikipedia views are raw counts compared with the topic's own last 90 days. To decide: divide headlines by all headlines of the day. "Hot" as above the usual level for a limited time (R-224) is what our rule does already. The press right aims at online services such as news aggregators (R-116); links are free of it (R-226) and so are very short extracts (R-225), but whether a full headline is one is not settled. It matters only if topics become public. Layout: a ranked list with growth against the expected level, start, active or ended (R-229).

## Research kit

- R-230 | Research kit | product | "The real-time data set consists of vintages, or snapshots, of time series of major macroeconomic variables." | https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/real-time-data-set-for-macroeconomists | 2026-12-26
- R-231 | Research kit | product | "This descriptor is what makes a collection of data a Data Package." | https://specs.frictionlessdata.io/data-package/ | 2026-12-26
- R-232 | Research kit | product | "is an experimental dataset that consists of vintages, or snapshots, of time series of several variables" | https://data.ecb.europa.eu/data/datasets/rtd/data-information | 2026-12-26
- R-233 | Research kit | practice | "A codebook is a document containing information about each of the variables in your dataset, such as:" | https://libguides.library.kent.edu/SPSS/Codebooks | 2026-12-26
- R-234 | Research kit | practice | "ML forecasts of inflation are almost universally trained on fully revised data, even though real-time" | https://arxiv.org/pdf/2608.09033 | 2026-12-26
- R-235 | Research kit | practice | "units sharing a common edge or a common vertex" | https://geodacenter.github.io/workbook/4a_contig_weights/lab4a.html | 2026-12-26
- R-236 | Research kit | practice | "Each variable is a column; each column is a variable." | https://tidyr.tidyverse.org/articles/tidy-data.html | 2026-12-26
- R-237 | Research kit | standard | "Data citations should facilitate giving scholarly credit" | https://force11.org/info/joint-declaration-of-data-citation-principles-final/ | 2026-12-26
- R-238 | Research kit | standard | "CITATION.cff files are plain text files with human- and machine-readable citation information for software (and datasets)." | https://citation-file-format.github.io/ | 2026-12-26
- R-239 | Research kit | standard | "maintains technical standards for describing research data in the social, demographic, economic, and health sciences" | https://ddialliance.org/ | 2026-12-26
- R-240 | Research kit | layout | "It gives the names, labels, measurement levels, widths, formats, and any assigned missing values labels for every variable in the dataset." | https://libguides.library.kent.edu/SPSS/Codebooks | 2026-12-26
- R-241 | Research kit | layout | "The download menu offers graphics (SVG or PNG files) and tabular data (CSV file)." | https://ourworldindata.org/redesigning-our-interactive-data-visualizations | 2026-12-26

What it means here. Snapshots of first values are an established research tool (R-230) and exist for the euro area (R-232). In one study of inflation forecasts first and corrected values gave almost the same accuracy, but other variables looked important (R-234), so the benefit is real and limited. With us tables keep only the newest value; older files are still in the Archive for all but one source, so 16.4 must be decided before any deletion there is switched on. One variable per column (R-236), a codebook with label, unit and missing values per column (R-233, R-240), a citation file (R-238) and a description file beside the data (R-231). Two definitions of neighbour exist, shared edge or also shared corner (R-235); our table marks which, and the file must explain it.

## Storage and cost

- R-242 | Storage and cost | product | "You can also set up budget alerts to get notified by email when your account-wide spend crosses a dollar threshold you define." | https://developers.cloudflare.com/billing/understand/usage-based-billing/ | 2026-12-26
- R-243 | Storage and cost | practice | "It is dangerous to remove orphan files with a retention interval shorter than the time expected for any write to complete" | https://iceberg.apache.org/docs/latest/maintenance/ | 2026-12-26
- R-244 | Storage and cost | practice | "Tables with frequent commits, like those written by streaming jobs, may need to regularly clean metadata files." | https://iceberg.apache.org/docs/latest/maintenance/ | 2026-12-26
- R-245 | Storage and cost | practice | "Set mechanisms to alert appropriate parties timely using appropriate channels" | https://www.finops.org/framework/capabilities/anomaly-management/ | 2026-12-26
- R-246 | Storage and cost | practice | "Limits apply across your account and do not guarantee a maximum invoice amount." | https://developers.cloudflare.com/billing/understand/usage-based-billing/ | 2026-12-26
- R-247 | Storage and cost | standard | "Catalog operations are metadata requests made to the Iceberg REST catalog, such as creating a table, retrieving table metadata, updating table properties, and listing tables in a namespace." | https://developers.cloudflare.com/r2/data-catalog/platform/pricing/ | 2026-12-26
- R-248 | Storage and cost | standard | "Snapshot expiration: Removes old table snapshots and any unreferenced data files to reduce metadata overhead and storage costs" | https://developers.cloudflare.com/r2/data-catalog/table-maintenance/ | 2026-12-26
- R-249 | Storage and cost | layout | "stacked bar chart where each bar plots costs over time." | https://docs.cloud.google.com/billing/docs/how-to/reports | 2026-12-26
- R-250 | Storage and cost | layout | "What are my forecasted future costs based on historical trends?" | https://docs.cloud.google.com/billing/docs/how-to/reports | 2026-12-26

What it means here. Alerts by amount exist at the provider (R-242). Its spending limits cover other services, not the storage and the table catalogue, and guarantee no maximum bill (R-246), so our own stop is the only one. To settle: the price page names a free allowance per month that the provider's support denied in December. Layout: bars over time, grouped, with a forecast (R-249, R-250).

## Repository and documents

- R-251 | Repository and documents | product | "Diátaxis identifies four distinct needs, and four corresponding forms of documentation - tutorials, how-to guides, technical reference and explanation." | https://diataxis.fr/ | 2026-12-26
- R-252 | Repository and documents | product | "A README is often the first item a visitor will see when visiting your repository." | https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes | 2026-12-26
- R-253 | Repository and documents | practice | "Documentation as Code (Docs as Code) refers to a philosophy that you should be writing documentation with the same tools as code" | https://www.writethedocs.org/guide/docs-as-code/ | 2026-12-26
- R-254 | Repository and documents | practice | "You can block merging of new features if they don’t include documentation" | https://www.writethedocs.org/guide/docs-as-code/ | 2026-12-26
- R-255 | Repository and documents | practice | "Config varies substantially across deploys, code does not." | https://12factor.net/config | 2026-12-26
- R-256 | Repository and documents | standard | "The collection of ADRs created and maintained in a project constitute its decision log." | https://adr.github.io/ | 2026-12-26
- R-257 | Repository and documents | standard | "The degree of effectiveness and efficiency with which a product or system can be modified by the intended maintainers." | https://quality.arc42.org/standards/iso-25010 | 2026-12-26
- none | Repository and documents | layout | documents are Markdown files shown by GitHub

What it means here. Secrets and addresses belong outside the code (R-255); settings the owner can read (18.1) are our own decision. Confirmed: documents kept and checked with the code (R-253, R-254), a log of decisions (R-256), and a clear split between how-to, reference and explanation (R-251). Nothing here asks for more documents; it asks for fewer kinds.

## Completeness check against recognised lists

These lists show gaps to look at. An entry without a counterpart is not by itself a reason for a requirement.

| Eleven knowledge areas of [DAMA-DMBOK](https://atlan.com/dama-dmbok-framework/) | Here |
| :--- | :--- |
| Governance | Repository and documents; Access, terms and privacy |
| Architecture | the design step, not a part of the product |
| Modelling | Facts; Shared dimensions |
| Storage and operations | Storage and cost; Operations |
| Security | Access, terms and privacy |
| Integration | Fetching; Loading; Cleaning; Shared dimensions |
| Content management | Fetching and original files, for files; Topics, for titles |
| Reference and master data | Shared dimensions |
| Warehousing and analytics | Facts; Measures and KPIs; Data explorer; Research kit |
| Metadata | Catalogue and origin |
| Data quality | Data quality |

| Phase of a statistical office ([GSBPM 5.1](https://www.istat.it/it/files//2021/09/GSBPM-v5_1.pdf)) | Here |
| :--- | :--- |
| Specify needs | Source register; key figures in Measures and KPIs. **Gap:** questions are written per subject, not per KPI |
| Design, Build | the design order of the framework |
| Collect | Fetching; Loading |
| Process | Cleaning; Shared dimensions; Facts |
| Analyse, with validation and disclosure control | Data quality. Disclosure control: done by the publisher for statistics, ours for registers, notices and votes (9.5) |
| Disseminate, with release and user support | Published data and access; Owner's portal; Data explorer. User support matters only when there are outside users |
| Evaluate | **Gap:** nobody looks back at whether a source or KPI is used |

| Data characteristic of ISO/IEC 25012 ([list](https://www.dataversity.net/articles/mind-the-gap-did-you-know-about-the-iso-25000-series-data-quality-standards-me-neither/)) | Here |
| :--- | :--- |
| Accuracy, completeness, consistency, credibility, currentness | features 7.1; 2.8; 4.2; 7.2 with 10.4; 7.3 |
| Precision, traceability, understandability | features 10.3; 11.2 and 4.4; 10.3 and 11.5 |
| Accessibility, compliance, confidentiality, efficiency | WCAG 2.2 AA in portal and explorer; features 9.2 to 9.6; 9.5; 17.5 |
| Availability, portability, recoverability | feature 17.6; feature 8.6. **Gap:** no stated promise of availability |

| Product characteristic of [ISO/IEC 25010:2023](https://quality.arc42.org/standards/iso-25010) | Here |
| :--- | :--- |
| Functional suitability, compatibility | all features; 12.5 |
| Performance efficiency | **Gap:** no numbers for speed or size |
| Interaction capability | portal and explorer; the level is WCAG 2.2 AA, checked by script in the portal |
| Reliability, security | Operations; Access, terms and privacy |
| Maintainability, flexibility | Repository and documents; 2.6; 17.6 |
| Safety | does not apply: no person or thing depends on it at once |

## Gaps to settle in the specification

| Gap | Proposed handling |
| :--- | :--- |
| Which question a source or KPI answers | one line per KPI, from the questions per subject |
| Whether anything is used | count reads of tables and KPIs, without tracking persons |
| Speed, size, availability | numbers proposed by the architect, approved with the specification |
| Accessibility of the explorer | the same level as the portal, WCAG 2.2 AA (R-184, R-182, R-183) |
| Two versions of regions from 1 January 2027 | feature 5.1, with a date |
| First published values are lost if the Archive starts deleting | decide 16.4 and 17.1 together, before that |
| No check compares one source with another | a new feature under Data quality |
| No alarm when an expected run does not start | a new feature under Operations |
| Terms of Eurostat are too coarse, credit line incomplete | features 9.2 and 9.3, early |
