"""The group in which a table stands (OPER-034)."""

from pathlib import Path


class UnknownTable(LookupError):
    """The text is "no table <name>"."""


def group(name: str, project: Path | None = None) -> str:
    """The group ("gold", "gold_stage", "meta", "silver", or the group of a trial) of the model or list `name`, from the
    settings of the dbt project in the folder `project` (warehouse/ when left out). Needs no store."""


def table(name: str, project: Path | None = None) -> str:
    """The full name, "<group>.<name>"."""
