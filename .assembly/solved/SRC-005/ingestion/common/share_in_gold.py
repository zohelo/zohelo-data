"""How much of every approved source is in Gold (SRC-005)."""

from __future__ import annotations

from collections import Counter
import json
import os
from typing import Any

from ingestion.common import r2

FILE = "_control/share_in_gold.json"  # in the bucket of the lakehouse: the list that all_shares gives


def share(source: str, loaded: list[str], in_gold: list[str], left_out: dict[str, str]) -> dict[str, Any]:
    """The share in Gold of one source: its counts, the names without a reason and the text for the list."""
    gold = set(in_gold)
    absent = [name for name in loaded if name not in gold]
    reasons = Counter(left_out[name] for name in absent if name in left_out)
    without = [name for name in absent if name not in left_out]
    found = len(loaded) - len(absent)
    eligible = found + len(without)
    percent = None
    if loaded:
        percent = 100 if eligible == 0 else found * 100 // eligible
    return {
        "source": source,
        "loaded": len(loaded),
        "in_gold": found,
        "left_out": dict(reasons),
        "without_reason": without,
        "percent": percent,
        "complete": not without,
        "text": _text(percent, reasons, len(without)),
    }


def all_shares() -> list[dict[str, Any]]:
    """The share of every approved source of the register; written in SRC-023."""
    raise NotImplementedError("all_shares is written in SRC-023")


def main() -> int:
    """Keeps all_shares() in FILE and prints one line per source, "<source>: <text>"."""
    shares = all_shares()
    r2.s3().put_object(
        Bucket=os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"],
        Key=FILE,
        Body=json.dumps(shares, separators=(",", ":")),
    )
    for found in shares:
        print(f"{found['source']}: {found['text']}")
    return 0


def _text(percent: int | None, reasons: Counter[str], without: int) -> str:
    """The line that tells the share, its reasons (largest first) and the count without a reason."""
    if percent is None:
        return "nothing loaded"
    parts = [f"{percent} percent"]
    if reasons:
        listed = sorted(reasons.items(), key=lambda item: (-item[1], item[0]))
        parts.append("left out: " + ", ".join(f"{count} ({reason})" for reason, count in listed))
    if without:
        parts.append(f"{without} without a reason")
    return ", ".join(parts)
