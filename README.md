# zohelo-data

Free data platform for zohelo.com: source files land in Cloudflare R2, are loaded
into Apache Iceberg Bronze / Silver / Gold in R2 Data Catalog, and are served
through the internal portal at https://data.zohelo.com/.

## Repository

In dataflow order:

```text
ingestion/           source → Landing → Bronze (Python)
  sources/           <source>.yaml: extraction strategy, authorized activities
  to_landing/        <source>/: extract to Landing; patterns/: shared code named by extraction.kind
  to_bronze/         <source>/: load Landing into Bronze
  common/            reporting, lineage, archive
warehouse/           Bronze → Silver → Gold, dimensional model, semantic layer; warehouse.yaml
portal/              serving: app/ (portal), worker/ (R2 read API), portal index; portal.yaml
.github/workflows/   Pipeline, Ops · ad-hoc, Dev · branch runs, Deploy portal, Branch cleanup, Batch labels
run.py               entry point for every Pipeline activity
ops/                 standing operational tasks (dev/ exists only on feature branches)
docs/                architecture, landing, operating, sources, decisions
```

## Storage

```text
zohelo-landing-prod     01_landing/  exact source files + receipts
                        05_archive/  verified raw history
zohelo-lakehouse-prod   Iceberg bronze / silver / gold (R2 Data Catalog)
                        _portal_index/  the portal's file index (current version only)
```

See the [source playbook](docs/playbook.md), [architecture](docs/architecture.md), [landing](docs/landing.md),
[operating](docs/operating.md), [sources](docs/sources.md) and [decisions](docs/decisions.md). How the work is organised:
[backlog](docs/backlog.md), [team](docs/team.md) and [domains](docs/domains/README.md).

## Copyright

Copyright © 2026 Radosław Utkała. All rights reserved. Source data remain under their providers' terms (see ingestion/register/).
