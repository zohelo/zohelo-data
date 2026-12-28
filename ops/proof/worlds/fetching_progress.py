"""What the checks of FETCH-010 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime
import io
import json
import re
from typing import Any

from ops.proof import bdl_load
from ops.proof.files import Files
from ops.proof.publisher import Asked, Publisher, answer

WEB = "https://dbw.stat.gov.pl"


def parts(files: Files, source: str) -> str:
    """The numbers in the state file, as in the examples."""
    from ops.proof.store import BUCKETS

    found = json.loads(files.read(f"_control/state/parts_{source}.json", BUCKETS[1]))
    if found["source"] != source or len(found["missing"]) != found["parts"]["of"] - found["parts"]["stored"]:
        return str(found)[:300]
    return json.dumps({"parts": found["parts"]}, separators=(",", ":"))[1:-1]


def bdl() -> dict[str, str]:
    """2,423 groups: 399 stored and one comes, then nothing comes, then another job of the same run."""
    listed, found = bdl_load.groups(2423), {}
    with Files() as files:
        bdl_load.held(files, listed[:399])
        first = bdl_load.start(files, listed, new=["P0400"])
        said = "gus_bdl: 2,024 planned" in first.printed and "gus_bdl: 400 of 2,423 parts stored" in first.printed
        found["stored"] = (
            parts(files, "gus_bdl") if first.code == 0 and said else f"{first.code} {first.printed[-300:]}"
        )
        second = bdl_load.start(files, listed, new=[])
        planned = re.findall(r"gus_bdl: ([\d,]+ planned)", second.printed)
        found["planned"] = ", ".join(planned)
        failed = re.findall(r"^failed: .*", second.printed, re.MULTILINE)
        found["stopped"] = "\n".join(failed) if second.code == 1 else f"ended with {second.code}"
        other = bdl_load.start(files, listed, new=[], job=1, jobs=3)
        found["other job"] = f"ended with {other.code}, planned {'planned' in other.printed}"
        rest = bdl_load.start(files, listed[:401], new=["P0401"])
        done = bdl_load.start(files, listed[:401], new=[])
        found["done"] = f"{rest.code} {done.code} {parts(files, 'gus_bdl')}"
    return found


def file_of(number: int) -> dict[str, Any]:
    """The only file of one indicator, as the listing keeps it."""
    entity = f"{number}_1_1_4_pl"
    listed = {"entity": entity, "file": f"{entity}.zip", "indicator_id": number, "indicator_name": "x"}
    rest = dict.fromkeys(("section_id", "section_name", "periodicity", "unit", "years"))
    return {**listed, **rest, "updated": "2026-12-01", "version": "20261201T000000Z"}


def dbw(held: int, *, gives: int = 1, missing: int = 0, words: str = "", shard: str = "0/1") -> tuple[str, list[str]]:
    """120 indicators and one without files; `held` are stored, then `gives` files come and the time is over; the next
    `missing` files answer 404."""
    from ingestion.common import r2
    from ingestion.to_landing.gus_dbw import extract
    from ops.proof.store import BUCKETS

    numbers = list(range(1, 121))
    tree = [{"type": "INDICATOR", "indicator_id": n, "name": f"i{n}", "children": []} for n in [*numbers, 500]]
    now = datetime.now(UTC).isoformat()
    cache = {str(n): {"listed_at": now, "files": [file_of(n)]} for n in numbers}
    cache["500"] = {"listed_at": now, "files": []}
    given = 0

    def one(asked: Asked) -> Any:
        nonlocal given
        number = int(asked.url.rsplit("/", 1)[1].split("_")[0])
        if number > 120 - missing:
            return answer(404)
        given += 1
        if given > gives:
            return answer(400)
        if given == gives and not missing:
            Publisher.now += 10 * 60
        return answer(200, b"PK" + bytes([number]))

    answers: dict[str, Any] = {f"{WEB}/bulk_new/{file_of(n)['file']}": one for n in numbers}
    answers[f"{WEB}/api_app/wsk/getIndicatorsTree"] = [answer(200, json.dumps(tree))]
    printed = io.StringIO()
    with Files() as files, Publisher(answers) as publisher, contextlib.redirect_stdout(printed):
        files.put(extract.INVENTORY_KEY, json.dumps({"indicators": cache}).encode(), BUCKETS[1])
        for n in numbers[:held]:
            key = f"{extract.PREFIX}{file_of(n)['entity']}/20261201T000000Z__20261201T000000Z"
            receipt = {"entity": file_of(n)["entity"], "version_token": "20261201T000000Z", "sha256": "0" * 64}
            receipt |= {"ingested_at": "20261201T000000Z", "object": {"key": f"{key}.zip"}}
            files.put(f"{key}.receipt.json", json.dumps(receipt).encode())
        r2._receipts.clear()
        code = extract.main(["--mode", "load", "--budget-minutes", "10", "--filter", words, "--shard", shard])
        kept = files.keys("_control/state/", BUCKETS[1])
        numbers_kept = parts(files, "gus_dbw") if kept else "no state file"
    lines = re.findall(r"^failed: .*|gus_dbw: .* planned", printed.getvalue(), re.MULTILINE)
    return f"{numbers_kept}, code {code}", [*lines, f"asked for {len([u for u in publisher.urls() if 'bulk' in u])}"]


def words() -> str:
    """progress.py by itself: the order of the names, and the day of a complete load stays."""
    from ingestion.to_landing.patterns import progress
    from ops.proof.store import BUCKETS

    printed = io.StringIO()
    with Files() as files, contextlib.redirect_stdout(printed):
        nothing = progress.state("x")
        left = progress.begin("x", ["c", "a", "b"], {"a", "gone"})
        kept = {"source": "x", "parts": {"stored": 3, "of": 3}, "missing": [], "complete": "2027-01-10"}
        files.put("_control/state/parts_x.json", json.dumps(kept).encode(), BUCKETS[1])
        code = progress.end("x", ["c", "a", "b"], {"a", "gone"}, {"a", "b", "gone"})
        now = progress.state("x")
    return f"{nothing} {left} {code} {now['parts']} {now['missing']} {now['complete']}"
