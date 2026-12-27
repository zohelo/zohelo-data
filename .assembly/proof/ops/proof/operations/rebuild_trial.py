"""Scenario check of OPER-020: a table is made again from its original files and compared with the live one.

Written by the architect before the code. The names of ops/runs/rebuild_trial.py are agreed in
.assembly/agreed/ops/runs/rebuild_trial.py. What the coder also has to know:

    The copy is made in the temporary store of the proofs (ops/proof/store.py), a store on the machine of the run. So
    the live tables cannot be touched, and the copy is gone when the store is closed. The store takes every key of
    production away while it is open; therefore originals() and live() are read before it.
    originals(source) -> dict[str, bytes]     every key under 01_landing/<source>/snapshot/ with its bytes. A receipt
                whose file has moved to the Archive gives the bytes of the Archive copy under the key of the file
                (ingestion.common.r2: archive_key, raw_chunks; ops/restore_from_archive.py shows how). A file whose
                bytes are not found is left out.
    live(table) -> list[dict]                 all rows, with ingestion.common.r2.catalog().
    trial()     the tables are the entries "silver" of ingestion/sources/<source>.yaml. In the store: put the files into
                the bucket "landing", step(source, "bronze.load"), build(<models>), rows(<table>). The key of a row is
                the column_name of the test "unique" of the model in warehouse/models/silver/<source>/_*.yml: the
                columns, joined by "|", or the whole row when there is no such test. missing: the keys as text, sorted.
                equal: the same rows, without the columns whose name ends with "_at". rows: the rows of the live
                tables. minutes: whole minutes, at least 1.
    main(today: str = "")  a trial only when none of the kept trials is of the present quarter. The candidates are the
                sources of ingestion.common.r2.sources() with "bronze" and "silver" in the YAML, sorted by name. FILE is
                kept in the bucket STORAGE_LAKEHOUSE_BUCKET_NAME, the new trial last. It prints "nbp_interest_rates:
                equal, 4 minutes, 390 rows", or "nbp_interest_rates: not equal, ..." and raises one alert with the
                cause "rebuild:<source>"; the first 20 missing keys stand in affected. After an equal one it closes
                that alert. moto, which the store needs, comes from ops/proof/requirements.txt: install it from there
                when it is missing.
    next_source()  a source without a trial first, by the order of the list.
    steps.yaml  runs.rebuild_trial: {run: "ops.runs.rebuild_trial:main", when: monthly}
"""

from __future__ import annotations

from contextlib import redirect_stdout
from datetime import date, timedelta
from hashlib import sha256
import importlib
import io
import json
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in
from ops.proof.step_line import step_line
from ops.proof.store import Store, sample

PROVES = ["ops/runs/rebuild_trial.py", "ops/runs/steps.yaml"]
FILE = "_control/rebuild_trials.json"
SOURCE = "nbp_interest_rates"
TABLE = "silver.nbp_policy_rates"
FOLDER = f"01_landing/{SOURCE}/snapshot/data"
DAYS = [str(date(2010, 1, 1) + timedelta(days=30 * n)) for n in range(390)]


def module() -> Any:
    """The module under proof."""
    return importlib.import_module("ops.runs.rebuild_trial")


def archive(days: list[str]) -> bytes:
    """The archive file of the bank with one rate on each of these days."""
    rows = [f'<pozycje obowiazuje_od="{day}"><pozycja id="ref" oprocentowanie="5,75"/></pozycje>' for day in days]
    return f"<stopy_procentowe_archiwum>{''.join(rows)}</stopy_procentowe_archiwum>".encode()


def files(days: list[str]) -> dict[str, bytes]:
    """The original files of the source with their receipts, as they lie in Landing."""
    with Store() as store:
        store.land(SOURCE, "rates_archive", archive(days), version="20231005T000000Z")
        store.land(SOURCE, "rates_current", sample(SOURCE, "rates_current.xml"), version="20231005T000000Z")
        return dict(module().originals(SOURCE))


def rows(days: list[str]) -> list[dict[str, Any]]:
    """The live table, made from the same files the way of every day."""
    with Store() as store:
        store.land(SOURCE, "rates_archive", archive(days), version="20231005T000000Z")
        store.land(SOURCE, "rates_current", sample(SOURCE, "rates_current.xml"), version="20231005T000000Z")
        store.step(SOURCE, "bronze.load")
        store.build("nbp_policy_rates")
        return list(module().live(TABLE))


def trial(days: list[str], live: list[dict[str, Any]]) -> dict[str, Any]:
    """A trial with these days in the original file."""
    held = files(days)
    with (
        mock.patch.object(module(), "originals", lambda source: held),
        mock.patch.object(module(), "live", lambda table: live),
    ):
        return dict(module().trial(SOURCE))


def moved() -> dict[str, int]:
    """The original files when one has moved to the Archive and one is nowhere; how many bytes each has."""
    here, there, lost = f"{FOLDER}/a/1__2.zip", f"{FOLDER}/b/1__2.zip", f"{FOLDER}/c/1__2.zip"

    def receipt(key: str, body: bytes) -> bytes:
        return json.dumps(
            {"sha256": sha256(body).hexdigest(), "size_bytes": len(body), "object": {"key": key}}
        ).encode()

    kept = {here: b"aa", f"05_archive/{SOURCE}/raw/{sha256(b'bbb').hexdigest()}.bin": b"bbb"}
    kept |= {
        key[:-4] + ".receipt.json": receipt(key, body) for key, body in ((here, b"aa"), (there, b"bbb"), (lost, b"c"))
    }
    with Memory(kept):
        found = module().originals(SOURCE)
    return {key.removeprefix(FOLDER): len(body) for key, body in found.items() if key.endswith(".zip")}


def step(result: dict[str, Any], before: list[dict[str, Any]], today: str = "2026-12-01") -> tuple[Any, ...]:
    """The step with this result of the trial: the printed line, the alerts, and the kept file."""
    alerts: list[tuple[str, str]] = []
    closed: list[str] = []

    def raise_alert(cause: str, what: str, since: str, affected: str, *_: Any, **__: Any) -> None:
        alerts.append((cause, affected))

    listed = {SOURCE: {"bronze": ["b"], "silver": [TABLE]}, "plain": {"bronze": []}, "ajar": {"silver": ["a"]}}
    printed = io.StringIO()
    with (
        Memory({FILE: before}) as memory,
        stand_in("ops.alerts.cause", raise_alert=raise_alert, close_alert=lambda cause, run="": closed.append(cause)),
        mock.patch("ingestion.common.r2.sources", lambda: listed),
        redirect_stdout(printed),
    ):
        with mock.patch.object(module(), "trial", lambda source: {**result, "source": source}):
            module().main(today)
        kept = [(entry["source"], entry["date"]) for entry in memory.json(FILE)]
    return printed.getvalue().strip(), alerts, closed, kept


def quarters() -> list[str]:
    """Which source is taken in four quarters after each other, and in the fifth."""
    done: list[dict[str, Any]] = []
    for day in ("2027-01-01", "2027-04-01", "2027-07-01", "2027-10-01", "2028-01-01"):
        done.append({"source": module().next_source(["a", "b", "c", "d"], done), "date": day})
    return [entry["source"] for entry in done]


def main() -> int:
    """All scenarios of OPER-020."""
    cases = Cases()
    good = {"date": "2026-12-01", "equal": True, "rows": 390, "minutes": 4, "missing": []}
    keys = [f"ref|{day}" for day in DAYS[7:10]]
    bad = good | {"equal": False, "missing": keys}
    old = {"source": "x", "date": "2026-09-30", "equal": True, "rows": 1, "minutes": 1, "missing": []}
    live: list[dict[str, Any]] = []

    def equal() -> str:
        live.extend(rows(DAYS))
        found = trial(DAYS, live)
        timed = found["minutes"] in range(1, 9)
        return f"equal {found['equal']}, {found['rows']} rows, {found['missing']}, minutes {timed}"

    def less() -> str:
        found = trial([day for day in DAYS if f"ref|{day}" not in keys], live)
        return f"equal {found['equal']}, {found['rows']} rows, {found['missing']}"

    def other() -> str:
        found = trial(DAYS, [*live[:-1], live[-1] | {"rate_pct": 1}] if live else [])
        return f"equal {found['equal']}, {found['missing']}"

    first, second, third = "S-OPER-020-1", "S-OPER-020-2", "S-OPER-020-3"
    cases.same(
        first, "the table is made again and compared", found=equal, expected="equal True, 390 rows, [], minutes True"
    )
    cases.same(
        first, "files that moved to the Archive are found", found=moved, expected={"/a/1__2.zip": 2, "/b/1__2.zip": 3}
    )
    cases.same(
        first,
        "nbp_interest_rates, 390 rows",
        found=lambda: step(good, [old]),
        expected=(
            f"{SOURCE}: equal, 4 minutes, 390 rows",
            [],
            [f"rebuild:{SOURCE}"],
            [("x", "2026-09-30"), (SOURCE, "2026-12-01")],
        ),
    )
    cases.same(second, "387 of 390", found=less, expected=f"equal False, 390 rows, {keys}")
    cases.same(second, "a changed value is not equal", found=other, expected="equal False, []")

    def alert() -> str:
        printed, alerts, closed, _ = step(bad, [])
        shown = [cause for cause, affected in alerts if all(key in affected for key in keys)]
        right = printed.startswith(f"{SOURCE}: not equal, ") and shown == [f"rebuild:{SOURCE}"] and not closed
        return f"{len(alerts)} alert, live table {'unchanged' if right else f'? {printed} {alerts} {closed}'}"

    cases.same(second, "one alert with the 3 keys", found=alert, expected="1 alert, live table unchanged")
    cases.same(
        third,
        "4 quarters",
        found=lambda: f"{len(set(quarters()[:4]))} different sources",
        expected="4 different sources",
    )
    cases.same(third, "then the first again", found=quarters, expected=["a", "b", "c", "d", "a"])
    cases.same(
        third,
        "a source of this quarter is enough",
        found=lambda: step(good, [old | {"date": "2026-10-01"}])[3],
        expected=[("x", "2026-10-01")],
    )
    cases.same(
        third,
        "it is asked every month",
        found=lambda: step_line("ops/runs/steps.yaml", "runs.rebuild_trial"),
        expected="ops.runs.rebuild_trial:main, when: monthly",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
