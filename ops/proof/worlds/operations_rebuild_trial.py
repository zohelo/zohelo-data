"""What the checks of OPER-020 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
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

from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in
from ops.proof.store import Store, sample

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
