"""Compares the declared columns of a file with the columns the file has."""

from __future__ import annotations


def difference(declared: list[str], found: list[str]) -> str:
    """The words that tell how the found columns differ from the declared ones; empty when they are the same."""
    missing = [name for name in declared if name not in found]
    new = [name for name in found if name not in declared]
    if not missing and not new:
        return "same columns, other order" if declared != found else ""
    if not missing:
        return f"only new columns: {', '.join(new)}"
    parts = [f"missing: {', '.join(missing)}"]
    if new:
        parts.append(f"new: {', '.join(new)}")
    return "; ".join(parts)
