"""How long each layer is kept, and what a rule would free (STORE-006)."""

from pathlib import Path
from typing import Any


def rule(root: Path | None = None) -> dict[str, Any]:
    """ops/cost/keep.yaml as it stands."""


def yes(root: Path | None = None) -> dict[str, dict[str, Any]]:
    """ingestion/common/retention_yes.yaml: source to {"yes_on", "keep_last"}; {} when there is no such file."""


def frees(source: str, keep_last: int) -> dict[str, Any]:
    """What "keep the last <n>" would free of the original files of a source: {"versions": 28, "gb": 1.4}."""


def main() -> int:
    """The step storage.keep, weekly."""
