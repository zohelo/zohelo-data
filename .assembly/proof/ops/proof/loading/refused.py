"""Scenario check of LOAD-002: refused files are kept in view.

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
from datetime import UTC, datetime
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


def recorded(states: States) -> str:
    """The function that writes down a refusal is given one of 27 December."""
    from ingestion.common import bronze_files, r2

    refusal = {
        "entity": ITEM,
        "raw_sha256": "a" * 64,
        "landing_key": f"01_landing/{BANK}/snapshot/data/{ITEM}/a.xml",
        "error": "column added: comment",
        "recorded_at": datetime(2026, 12, 27, 10, tzinfo=UTC),
        "code_sha": "",
    }
    tables = r2.catalog()
    tables.create_namespace_if_not_exists("bronze")
    bronze_files.record_rejections(tables, ("bronze", f"{BANK}_rejected_files"), [refusal])
    entries = states.of(BANK)["files"]
    expected = {"item": ITEM, "file": refusal["landing_key"], "reason": refusal["error"], "date": "2026-12-27"}
    if entries != [expected]:
        return str(entries)
    return f"{len(entries)} entry with date {entries[0]['date']}"


def loaded(states: States) -> str:
    """The load itself refuses a file."""
    before = datetime.now(UTC).date().isoformat()
    key = states.bank(ITEM, rates("1,00", unknown=' waluta="PLN"'))
    entries = states.of(BANK)["files"]
    days = {before, datetime.now(UTC).date().isoformat()}
    good = [e for e in entries if e["file"] == key and "waluta" in e["reason"] and e["date"] in days]
    return f"{len(entries)} entry, {len(good)} with its file, reason and the day of today"


def again(states: States) -> str:
    """The next file of the item is refused as well."""
    key = states.bank(ITEM, rates("2,00", unknown=' waluta="PLN"'))
    entries = states.of(BANK)["files"]
    return f"{len(entries)} entry, {'the newest file' if entries[-1]['file'] == key else entries[-1]['file']}"


def other_item(states: States) -> str:
    """A good file of another item changes nothing."""
    states.bank("rates_current", rates("3,00"))
    return states.words(BANK)


def repaired(states: States) -> str:
    """The item has a good file again."""
    states.bank(ITEM, rates("4,00"))
    return f"{len(states.of(BANK)['files'])} entries"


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
    """All scenarios of LOAD-002, in the order in which the files arrive."""
    cases = Cases()
    with Store() as store:
        states = States(store)
        late = f'{BANK}: state "late", reason "newest file refused", items: {ITEM}'
        cases.same(
            "S-LOAD-002-1",
            'rates_archive, "column added: comment"',
            found=lambda: recorded(states),
            expected="1 entry with date 2026-12-27",
        )
        cases.same(
            "S-LOAD-002-1",
            "a file that the load refuses",
            found=lambda: loaded(states),
            expected="1 entry, 1 with its file, reason and the day of today",
        )
        cases.same("S-LOAD-002-3", "1 entry", found=lambda: states.words(BANK), expected=late)
        cases.same(
            "S-LOAD-002-1",
            "a second refused file of the item",
            found=lambda: again(states),
            expected="1 entry, the newest file",
        )
        cases.same("S-LOAD-002-2", "a good file of another item", found=lambda: other_item(states), expected=late)
        cases.same("S-LOAD-002-2", "new file good", found=lambda: repaired(states), expected="0 entries")
        cases.same(
            "S-LOAD-002-3",
            "0 entries",
            found=lambda: states.words(BANK),
            expected=f'{BANK}: state "good", reason "", items: none',
        )
        cases.same(
            "S-LOAD-002-4",
            "the bank and who",
            found=lambda: together(states),
            expected="2 files with 1 entry each",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
