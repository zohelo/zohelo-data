"""Scenario check of LOAD-018: refused files are kept in view.

Written by the architect before the code. It loads files in the temporary store and reads the state file they leave
behind. What it relies on:

    _control/state/refused/<source>.json   in the bucket of the lakehouse, one file for each source
        {"source": "...", "state": "late", "reason": "newest file refused",
         "files": [{"item": "...", "file": "<key in Landing>", "reason": "...", "date": "2026-12-27"}]}
        without an open file: state "good", reason "" and no entry in "files"
    One entry for each item, of its newest refused file. `date` is the day on which the file was refused (UTC),
    `reason` the text of the refusal, `item` the entity of the file.
    ingestion/common/bronze_files.py       record_rejections() adds the entry and commit() takes it away; the source is
                                           the one whose tables are named there (SOURCE_TABLES), the item of a loaded
                                           file is the folder in which it lies
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from typing import Any

from ops.proof.cases import Cases
from ops.proof.store import BUCKETS, Store

PROVES = ["ingestion/common/bronze_files.py", "ingestion/common/refused.py"]
BANK, HEALTH = "nbp_interest_rates", "who"
ITEM = "rates_archive"


def rates(rate: str, *, unknown: str = "") -> bytes:
    """An archive of rates with one row. `unknown`: an attribute for which the loader refuses it."""
    row = f'<pozycja id="ref" oprocentowanie="{rate}"{unknown}/>'
    group = f'<pozycje obowiazuje_od="2026-01-01">{row}</pozycje>'
    return f"<stopy_procentowe_archiwum>{group}</stopy_procentowe_archiwum>".encode()


class States:
    """The files that arrive and the state they leave."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.day = 0

    def land(self, source: str, item: str, body: bytes) -> str:
        """One more file arrives, each a day after the one before."""
        self.day += 1
        at = f"202612{self.day:02d}T100000Z"
        return self.store.land(source, item, body, version=at, ingested=at)

    def bank(self, item: str, body: bytes) -> str:
        """A file of the bank arrives and is loaded; gives its key."""
        key = self.land(BANK, item, body)
        self.store.step(BANK, "bronze.load")
        return key

    def of(self, source: str) -> dict[str, Any]:
        """The state file of a source."""
        name = f"_control/state/refused/{source}.json"
        return dict(json.loads(self.store.files.get_object(Bucket=BUCKETS[1], Key=name)["Body"].read()))

    def words(self, source: str) -> str:
        """The state in one line."""
        state = self.of(source)
        items = ", ".join(entry["item"] for entry in state["files"]) or "none"
        return f'{state["source"]}: state "{state["state"]}", reason "{state["reason"]}", items: {items}'


def after(states: States, body: bytes) -> str:
    """The state in one line after this file of the item was loaded."""
    states.bank(ITEM, body)
    return states.words(BANK)


def together(states: States) -> str:
    """Two sources load at the same time and each refuses a file."""
    from ingestion.to_landing.patterns import bulk_file

    states.land(BANK, ITEM, rates("5,00", unknown=' waluta="PLN"'))
    states.land(HEALTH, str(bulk_file.declaration(HEALTH)[0]["entity"]), b"IND_ID,comment\n1,2\n")
    with ThreadPoolExecutor(2) as both:
        for done in [both.submit(states.store.step, source, "bronze.load") for source in (BANK, HEALTH)]:
            done.result()
    pages = states.store.files.list_objects_v2(Bucket=BUCKETS[1], Prefix="_control/state/refused/")
    names = [item["Key"].rpartition("/")[2] for item in pages.get("Contents", [])]
    counts = {len(states.of(source)["files"]) for source in (BANK, HEALTH)}
    if sorted(names) != [f"{BANK}.json", f"{HEALTH}.json"] or counts != {1}:
        return f"{names}: {counts}"
    return f"{len(names)} files with 1 entry each"


def main() -> int:
    """All scenarios of LOAD-018, in the order in which the files arrive."""
    cases = Cases()
    with Store() as store:
        states = States(store)
        late = f'{BANK}: state "late", reason "newest file refused", items: {ITEM}'
        refused = rates("1,00", unknown=' waluta="PLN"')
        cases.same("S-LOAD-018-3", "1 entry", found=lambda: after(states, refused), expected=late)
        cases.same(
            "S-LOAD-018-3",
            "0 entries",
            found=lambda: after(states, rates("4,00")),
            expected=f'{BANK}: state "good", reason "", items: none',
        )
        cases.same(
            "S-LOAD-018-4",
            "the bank and who",
            found=lambda: together(states),
            expected="2 files with 1 entry each",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
