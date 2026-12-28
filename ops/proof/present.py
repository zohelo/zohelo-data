"""Which of these models the repository has: an issue in several parts is checked before its later parts are written."""

from __future__ import annotations

from pathlib import Path

MODELS = Path(__file__).resolve().parents[2] / "warehouse/models"


def present(*names: str) -> list[str]:
    """The names with a file."""
    return [name for name in names if any(MODELS.glob(f"**/{name}.sql"))]
