"""What the checks of OPER-027 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
from pathlib import Path
import re
from typing import Any
from unittest import mock

from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in
from ops.proof.store import Store, sample

ROOT = Path(__file__).resolve().parents[3]
STATE = "_control/state/all_back.json"
SOURCE, TABLE = "nbp_interest_rates", "silver.nbp_policy_rates"
MB = 1_000_000
TRIALS = [{"source": name, "date": f"2026-0{n}-01", "minutes": 4} for n, name in enumerate("abcd", 1)]


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.runs.all_back")


def sizes(total: int) -> dict[str, int]:
    """Four sources of 100 MB that were tried, and three that make up the rest of `total` MB."""
    rest = total - 400
    big = {"eurostat": rest * 6 // 10 * MB, "gus_bdl": rest * 3 // 10 * MB, "gus_dbw": rest // 10 * MB}
    return dict.fromkeys("abcd", 100 * MB) | big


def back() -> str:
    """The tables of one source made the way of every day, against those that come back in an empty store."""

    def land(store: Store) -> None:
        for entity in ("rates_archive", "rates_current"):
            store.land(
                SOURCE, entity, sample(SOURCE, f"{entity}.xml"), version="20231005T000000Z", ingested="20231006T000000Z"
            )

    def rows(store: Store) -> list[dict[str, Any]]:
        return [{key: value for key, value in row.items() if not key.endswith("_at")} for row in store.rows(TABLE)]

    with Store() as store:
        land(store)
        store.step(SOURCE, "bronze.load")
        store.build("nbp_policy_rates")
        before = rows(store)
    with Store() as store:
        land(store)
        module().restore(SOURCE)
        after = rows(store)
    return f"{len([row for row in before if row not in after]) + abs(len(before) - len(after))} differences"


def run(count: int, done: int, fails: int = 0, given: tuple[str, ...] = ()) -> dict[str, Any]:
    """A restore of `count` sources of which `done` are back; the source number `fails` breaks off."""
    names = [f"source_{number:03}" for number in range(count)]
    calls: list[str] = []

    def restore(source: str) -> None:
        if fails and source == names[fails]:
            raise RuntimeError(f"{source}: bronze.load ended with 1")
        calls.append(source)

    listed = {name: {"bronze": ["bronze.a"]} for name in names} | {"not_loaded": {}}
    printed = io.StringIO()
    end: Any = ""
    with (
        Memory({STATE: {"done": names[:done]}} if done else {}) as memory,
        mock.patch("ingestion.common.r2.sources", lambda: listed),
        mock.patch.multiple(module(), restore=restore, shared=lambda: calls.append("shared")),
        redirect_stdout(printed),
    ):
        try:
            end = module().main(list(given))
        except RuntimeError as error:
            end = str(error)
        state = memory.json(STATE)
    left = [line for line in printed.getvalue().splitlines() if line.endswith(" left")]
    kept = len(state["done"]) if isinstance(state, dict) else state
    return {"left": left[:1], "calls": calls, "end": end, "state": kept}


def step(total: int, today: str = "2027-01-01") -> tuple[str, list[str], list[str]]:
    """The step with originals of `total` MB: what it printed, the alerts and the closed ones."""
    alerts: list[str] = []
    closed: list[str] = []

    def raise_alert(cause: str, what: str, since: str, affected: str, *_: Any, **__: Any) -> None:
        named = [name for name in sizes(total) if re.search(rf"\b{name}\b", affected) and len(name) > 1]
        alerts.append(f"{cause}: {len(named)} names")

    held = sizes(total)
    listed = {name: {"bronze": ["bronze.a"]} for name in held}

    def pages(*_: Any, **given: Any) -> list[dict[str, Any]]:
        folder, _, source = given["Prefix"].rstrip("/").partition("/")
        share = {"01_landing": 1, "05_archive": 3}[folder]
        return [{"Contents": [{"Key": f"{given['Prefix']}x", "Size": held[source.split("/")[0]] * share // 4}]}]

    client = mock.Mock()
    client.get_paginator.return_value.paginate = pages
    printed = io.StringIO()
    with (
        Memory(),
        stand_in("ops.runs.rebuild_trial", trials=lambda: TRIALS),
        stand_in("ops.alerts.cause", raise_alert=raise_alert, close_alert=lambda cause, run="": closed.append(cause)),
        mock.patch("ingestion.common.r2.sources", lambda: listed),
        mock.patch("ingestion.common.r2.s3", lambda: client),
        mock.patch("ingestion.common.r2.storage_client", lambda *_, **__: client),
        redirect_stdout(printed),
    ):
        module().quarter(today)
    return printed.getvalue().strip(), alerts, closed


def described() -> str:
    """The commands that docs/operating.md gives for this case, by the names of their programs."""
    text = (ROOT / "docs/operating.md").read_text(encoding="utf-8")
    part = text.partition("## If all tables are lost")[2].partition("\n## ")[0]
    named = [name for name in re.findall(r"python -m (ops\.[\w.]+)", part) if importlib.util.find_spec(name)]
    return ", ".join(dict.fromkeys(named))
