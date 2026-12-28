"""What the checks of QUAL-004 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
import tempfile
from typing import Any

from ops.proof.small_files import bucket

ROOT = Path(__file__).resolve().parents[3]
FAILED = """Failure in test fact_grain (tests/fact_grain.sql)
  Got 3 results, configured to fail if != 0
  compiled code at target/compiled/x/tests/fact_grain.sql
Failure in test not_null_fact_prices_monthly_value (models/gold/facts/_facts.yml)
  Got 1 result, configured to fail if != 0"""


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.quality.sentences")


def refused(files: dict[str, str]) -> str:
    """What the check of a pull request with these files in warehouse/tests refuses."""
    root = Path(tempfile.mkdtemp())
    for name, text in files.items():
        path = root / "warehouse" / "tests" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return f"refused: {', '.join(module().check_pull_request(root)) or 'nothing'}"


def said(table: str, error: str, files: dict[str, Any]) -> list[str]:
    """What the build prints about a failed table."""
    out = io.StringIO()
    with bucket(files), contextlib.redirect_stdout(out):
        module().failed(table, error)
    return out.getvalue().strip().splitlines()
