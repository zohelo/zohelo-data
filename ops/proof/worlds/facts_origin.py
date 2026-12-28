"""What the checks of FACTS-009 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from hashlib import sha256
import json
import re
import sys
from typing import Any

from ops.proof.store import BUCKETS, ProofError, Store

STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
MODULE = "warehouse.observations_parts.origin"
COLUMNS = (
    "series_key, measure_key, geography_key, date_key date, frequency, value number, source_system, block_id, "
    "gold_block, source_version, raw_sha256"
)
KPIS = "warehouse/seed_rows/kpi_measure/_shared.csv"
MEASURES = [
    "unemployment_rate,gus_dbw,gus_dbw:9_1_1_%:5,proof,0,",
    "unemployment_rate,gus_bdl,gus_bdl:P9:%,proof,-1,",
]


NOVEMBER = 106972  # its made-up file has a SHA-256 that begins with 9f2c


def file(number: int) -> bytes:
    """The made-up original file with this number."""
    return f"original {number}".encode()


def digest(number: int) -> str:
    """Its SHA-256."""
    return sha256(file(number)).hexdigest()


def row(number: int, measure: str, day: str, frequency: str = "M", area: str = "PL") -> dict[str, Any]:
    """A value that came from the file with this number."""
    source = measure.split(":")[0]
    return {
        "series_key": f"{measure}|{area}|{{}}", "measure_key": measure, "geography_key": area, "date_key": day,
        "frequency": frequency, "value": float(number), "source_system": source, "block_id": "b", "gold_block": "g",
        "source_version": "v", "raw_sha256": digest(number),
    }  # fmt: skip


def put(store: Store, number: int, source: str = "gus_dbw", place: str = "archive", day: str = "20261223") -> str:
    """One original file with its receipt: archived, still in the first folder, or gone; gives its address."""
    entity, body = f"file_{number}", file(number)
    key = store.land(source, entity, body, version=day, ingested=f"{day}T060000Z", extension="zip")
    if place == "landing":
        return key
    archived = f"05_archive/{source}/raw/{digest(number)}.bin"
    if place == "archive":
        store.files.put_object(Bucket=BUCKETS[0], Key=archived, Body=body)
    store.files.delete_object(Bucket=BUCKETS[0], Key=key)
    return archived


def ask(store: Store, *words: str, fails: bool = False) -> str:
    """What the program prints, line by line."""
    try:
        printed = store.program([sys.executable, "-m", MODULE, *words], fails=fails)
    except ProofError as fault:
        return str(fault)[-400:]
    return "\n".join(line for line in printed.splitlines() if not line.startswith("["))


def function(store: Store, *words: str) -> Any:
    """What the agreed function gives."""
    code = (
        f"import json\nfrom {MODULE} import origin\ntry:\n    found = origin(*{words!r})\n"
        "except LookupError as fault:\n    found = type(fault).__name__\nprint('answer ' + json.dumps(found))"
    )
    printed = store.program([sys.executable, "-c", code])
    return json.loads(printed.split("answer ")[-1].splitlines()[0])


def short(printed: str) -> str:
    """The answer as in the issue, without the long middle of address and SHA-256."""
    address, day, digits = printed.split(", ")
    return f"{'/'.join(address.split('/')[:2])}/... , {day}, {digits[:4]}..."


def lines(printed: str) -> str:
    """The first line of the answer about many values, and how many files it names as missing."""
    missing = sorted(set(re.findall(r"original file missing: ([0-9a-f]{64})", printed)))
    return f"{printed.splitlines()[0]}; missing: {len(missing)}{' ' + ' '.join(missing) if missing else ''}"
