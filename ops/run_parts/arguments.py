"""What can be asked of run.py: steps, their order and the inputs of a step.

Moved here from run.py by OPER-021.
Holds, unchanged: ORDER, WRITES, SOURCE_DATAFLOW, MODELS_RUN, MODELS_AND_OBSERVATIONS_RUN, RUNS, Params.
"""

from __future__ import annotations

from dataclasses import dataclass

# Activity order is the dataflow order; the workflow has one job per activity.
ORDER = (
    "landing.inspect",
    "landing.extract",
    "landing.verify",
    "bronze.load",
    "bronze.verify",
    "landing.archive",
    "archive.prune",
    "silver_gold.build",
    "gold.facts",
    "gold.publish",
    "serving.refresh_index",
    "gold.observations",
)

WRITES = {
    "landing.extract",
    "bronze.load",
    "landing.archive",
    "archive.prune",
    "silver_gold.build",
    "gold.facts",
    "gold.publish",
    "gold.observations",
}

# The full dataflow of a source ends with Silver (orchestrator order of 25 Nov, #3133: R2 Data Catalog operations):
# the model build, the published files, the per-block Gold load and the portal index are platform runs, scheduled
# once a week in warehouse/warehouse.yaml (O46). Its name is kept so the declared schedules and run history still match.
SOURCE_DATAFLOW = "full dataflow: landing → bronze → silver → gold → portal"

MODELS_RUN = "silver/gold: build models"

MODELS_AND_OBSERVATIONS_RUN = "silver/gold: build models, then gold observations"

RUNS = {
    "landing: inspect": ["landing.inspect"],
    "landing: extract": ["landing.extract"],
    "landing: verify": ["landing.verify"],
    "bronze: load": ["bronze.load"],
    "bronze: verify": ["bronze.verify"],
    "archive: move Bronze-loaded Landing": ["landing.archive"],
    "archive: apply retention": ["archive.prune"],
    SOURCE_DATAFLOW: [
        "landing.inspect",
        "landing.extract",
        "landing.verify",
        "bronze.load",
        "bronze.verify",
        "landing.archive",
        "archive.prune",
    ],
    # Platform: the changed-only model build of every source whose inputs changed since the last build, the curated
    # feed of the subject facts (gold.facts, P4 #3665), the published files, then the portal index; the weekly run
    # (O46) also continues every source's per-block Gold load.
    MODELS_RUN: ["silver_gold.build", "gold.facts", "gold.publish", "serving.refresh_index"],
    MODELS_AND_OBSERVATIONS_RUN: [
        "silver_gold.build",
        "gold.facts",
        "gold.publish",
        "serving.refresh_index",
        "gold.observations",
    ],
    "gold: facts": ["gold.facts"],
    "gold: publish": ["gold.publish"],
    "gold: observations": ["gold.observations"],
    "serving: refresh portal index": ["serving.refresh_index"],
}


@dataclass
class Params:
    filter: str = ""
    max_items: int = 0
    parallel_jobs: int = 1
    job_index: int = 0
    parallel_downloads: int = 4
    budget_minutes: float = 300.0
