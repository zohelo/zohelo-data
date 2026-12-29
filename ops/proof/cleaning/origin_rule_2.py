"""Scenario check of CLEAN-013: every clean row names its original file, part 1.

Written by the architect before the code. The names and the words are agreed in
.assembly/agreed/warehouse/clean_rules/origin_rule.py and .assembly/agreed/warehouse/macros/rules/cleaning/origin.sql.
What it relies on:

    OPER-030   the build of a table by dbt asks every macro before_replace__<name> and ends with the reasons
    receipts   original(source, digest) asks r2.landing_objects(r2.storage_client(), bucket, source), with
               from ingestion.common import r2 and the bucket os.environ["STORAGE_LANDING_BUCKET_NAME"]. It gives
               a dict by SHA-256: "present" (true while the file is in 01_landing/), "key" (its key there) and
               "snapshot_paths", a list of dicts with "ingested" ("20261224T060000Z", when it was loaded). When it is
               not present, the key is r2.archived(client, bucket, source)[digest]["key"]
"""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
import importlib
from pathlib import Path
from typing import Any

import duckdb

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.models import Models, once
from ops.proof.store import BUCKETS, Store

PROVES = ["warehouse/clean_rules/origin_rule.py", "warehouse/macros/rules/cleaning/origin.sql"]
ROOT = Path(__file__).resolve().parents[3]
MACRO = "macros/rules/cleaning/origin.sql"
WITHOUT = "select '{0}' as version, {1} as value"
WITH = WITHOUT + ", 'ab' as raw_sha256"
SOURCE = "nbp_interest_rates"
BODY = b"<stopy_procentowe/>"


def rule() -> Any:
    """The rule for files and for the store."""
    return importlib.import_module("warehouse.clean_rules.origin_rule")


def build(store: Store) -> Callable[[str], str]:
    """Builds the tables twice, the second time with the rule; gives how each ended."""
    old = {"silver/eurostat_codes.sql": WITHOUT, "silver/nbp_policy_rates.sql": WITH, "silver/gains.sql": WITHOUT}
    old |= {"gold/y.sql": WITHOUT}
    new = {"silver/eurostat_codes.sql": WITHOUT, "silver/nbp_policy_rates.sql": WITHOUT, "silver/gains.sql": WITH}
    new |= {"silver/x.sql": WITHOUT, "silver/x_good.sql": WITH, "gold/y.sql": WITHOUT, "gold/y_new.sql": WITHOUT}
    with Models({k: v.format("old", 1) for k, v in old.items()}) as project:
        project.build()  # the tables of today were made without the rule
        project.write(MACRO, (ROOT / "warehouse" / MACRO).read_text(encoding="utf-8"))
        for name, text in new.items():
            project.write(f"models/{name}", text.format("new", 2))
        printed = project.build(fails=True)

    def end(name: str) -> str:
        table = f"{'gold' if name.startswith('y') else 'silver'}.{name}"
        kept = store.rows(table)[0]["version"] if store.exists(table) else "no"
        reason = Models.why(printed, name)
        return f"{kept} table" + (f", failed: {reason}" if reason else "")

    return end


def silver(*without: str) -> list[str]:
    """What is listed for a store with these tables without the column and three others."""
    with duckdb.connect() as db:
        db.execute("create schema silver; create schema gold; create table gold.y as select 1 as a")
        for name in ("gtfs_gdansk_stops", "nbp_policy_rates"):
            db.execute(f"create table silver.{name} as {WITH.format('new', 1)}")
        for name in without:
            db.execute(f"create table silver.{name} as {WITHOUT.format('new', 1)}")
        return list(rule().after_build(db))


def original(*, archived: bool = True, known: bool = True, again: bool = False) -> str:
    """The place that is found for the value of a row, with the value itself cut short."""
    digest = sha256(BODY).hexdigest()
    with Files() as files:
        key = files.land(SOURCE, "rates_archive", BODY, ingested="20261224T060000Z", extension="xml")
        if again:
            files.land(SOURCE, "rates", BODY, ingested="20261226T060000Z", extension="xml")
        if archived:
            place = f"05_archive/{SOURCE}/raw/{digest}.zst"
            files.files.copy_object(Bucket=BUCKETS[0], Key=place, CopySource=f"{BUCKETS[0]}/{key}")
            files.files.delete_object(Bucket=BUCKETS[0], Key=key)
        found = rule().original(SOURCE, digest if known else "0" * 64)
    return found.replace(f"raw/{digest}.zst", "...")


def listed_and_replaced(end: str) -> str:
    """One of the four is replaced as today, and the list still names it."""
    texts = silver("eurostat_codes")
    listed = "listed" if texts == ["1 tables without raw_sha256: eurostat_codes"] else f"list {texts}"
    return f"{'replaced' if end == 'new table' else end}, {listed}"


def main() -> int:
    """All scenarios of CLEAN-013."""
    cases = Cases()
    with Store() as store:
        built = once(lambda: build(store))
        cases.same(
            "S-CLEAN-013-4",
            "eurostat_codes",
            found=lambda: listed_and_replaced(built()("eurostat_codes")),
            expected="replaced, listed",
        )
        cases.same("S-CLEAN-013-4", "a table that gets it", found=lambda: built()("gains"), expected="new table")
    for words, more, expected in (
        ("raw_sha256 9f2c...", {}, "05_archive/nbp_interest_rates/... 2026-12-24"),
        ("loaded twice", {"again": True}, "05_archive/nbp_interest_rates/... 2026-12-26"),
        ("no receipt", {"known": False}, "not found"),
        (
            "not in the archive yet",
            {"archived": False},
            f"01_landing/{SOURCE}/snapshot/data/rates_archive/20260101T000000Z__20261224T060000Z.xml 2026-12-24",
        ),
    ):
        cases.same("S-CLEAN-013-3", words, found=lambda more=more: original(**more), expected=expected)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
