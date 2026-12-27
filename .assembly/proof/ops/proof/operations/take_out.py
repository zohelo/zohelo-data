"""Scenario check of OPER-029: what to do when the product ends.

Written by the architect before the code. docs/end-of-product.md is written already; when a workflow with a schedule has
come or gone since then, change its list in part 2. What the coder has to know:

    ops/runs/take_out.py, started by hand: python -m ops.runs.take_out <folder> [<source> ...]
    take(source: str, folder: Path) -> None
        <folder>/<source>/tables/<group>.<name>.parquet     every table that stands under "bronze", "silver" and "gold"
            in ingestion/sources/<source>.yaml and exists; read in parts (to_arrow_batch_reader), one file per table.
        <folder>/<source>/originals/<rest>                  every file under 01_landing/<source>/snapshot/, <rest> being
            the key after "snapshot/", with its receipt. A file that has moved to the Archive is written with its first
            bytes under its first name (ingestion.common.r2: archive_key, raw_chunks), as in
            ops/restore_from_archive.py.
        <folder>/<source>/description.csv                   one row per column of the tables, with table, column, type,
            description; type is the one of the table, description the one in the .yml files of warehouse/models, ""
            when there is none.
        A file that is there already is not written again, so a run that stopped goes on.
    main(argv: list[str] | None = None) -> int
        take() for every source of ingestion.common.r2.sources(), or for the ones given; without sources also the tables
        that no source names, in <folder>/shared/. Prints "<source>: 3 tables, 2 files" for each.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import csv
import importlib
import io
from pathlib import Path
import re
import tempfile
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.store import Store, sample

PROVES = ["ops/runs/take_out.py", "docs/end-of-product.md", ".github/workflows/*", "ops/scheduler_worker/wrangler.toml"]
ROOT = Path(__file__).resolve().parents[3]
SOURCE = "nbp_interest_rates"
PARTS = ["1. Take everything out", "2. Stop every scheduled run", "3. End the paid service"]


def taken() -> dict[str, Any]:
    """What is in the folder after one source was taken out, twice."""
    import pyarrow.parquet as pq

    module = importlib.import_module("ops.runs.take_out")
    printed = io.StringIO()
    with Store() as store, tempfile.TemporaryDirectory() as root:
        for entity in ("rates_archive", "rates_current"):
            store.land(SOURCE, entity, sample(SOURCE, f"{entity}.xml"), version="20231005T000000Z", extension="xml")
        store.step(SOURCE, "bronze.load")
        store.build("nbp_policy_rates")
        rows = store.rows("silver.nbp_policy_rates")
        with redirect_stdout(printed):
            module.main([root, SOURCE])
            first = {path: path.stat().st_mtime_ns for path in Path(root).rglob("*") if path.is_file()}
            module.main([root, SOURCE])
        folder = Path(root) / SOURCE
        again = [path.name for path, time in first.items() if path.stat().st_mtime_ns != time]
        names = sorted(path.name for path in (folder / "tables").iterdir())
        originals = [path for path in (folder / "originals").rglob("*.xml")]
        with (folder / "description.csv").open(encoding="utf-8") as handle:
            described = {(row["table"], row["column"]): row for row in csv.DictReader(handle)}
        return {
            "parts": sorted({path.relative_to(folder).parts[0] for path in folder.rglob("*")}),
            "tables": names,
            "rows": pq.read_table(folder / "tables/silver.nbp_policy_rates.parquet").to_pylist() == rows,
            "originals": sorted(path.read_bytes() for path in originals)
            == sorted(sample(SOURCE, f"{entity}.xml") for entity in ("rates_archive", "rates_current")),
            "receipts": len(list((folder / "originals").rglob("*.receipt.json"))),
            "described": described["silver.nbp_policy_rates", "raw_sha256"]["description"][:15],
            "columns": len([key for key in described if key[0] == "silver.nbp_policy_rates"]) == len(rows[0]),
            "written again": again,
            "printed": printed.getvalue().splitlines()[0],
        }


def document() -> str:
    """The document."""
    return (ROOT / "docs/end-of-product.md").read_text(encoding="utf-8")


def parts() -> dict[str, str]:
    """The parts of the document in their order."""
    found = re.split(r"(?m)^## (.+)$", document())
    return dict(zip(found[1::2], found[2::2], strict=True))


def missing() -> str:
    """The scheduled runs that part 2 of the document does not name, and those it names that are gone."""
    real = set()
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        body = yaml.safe_load(path.read_text(encoding="utf-8"))
        started = body.get("on", body.get(True)) or {}
        if "schedule" in started:
            real.add(path.name)
    clock = re.search(r'(?m)^name = "([\w-]+)"', (ROOT / "ops/scheduler_worker/wrangler.toml").read_text())
    real |= {clock.group(1)} if clock else set()
    named = set(re.findall(r"(?m)^- `([\w.-]+)`", parts()[PARTS[1]]))
    return f"{len(real - named)} missing, {len(named - real)} gone"


def main() -> int:
    """All scenarios of OPER-029."""
    cases = Cases()
    whole: dict[str, Any] = {}

    def one_source() -> str:
        whole.update(taken())
        words = {"tables": "tables", "originals": "originals", "description.csv": "description"}
        return ", ".join(words[name] for name in words if name in whole["parts"])

    cases.same("S-OPER-029-1", "1 source", found=one_source, expected="tables, originals, description")
    cases.same(
        "S-OPER-029-1",
        "what is in them; a second run writes nothing again",
        found=lambda: {name: value for name, value in whole.items() if name != "parts"},
        expected={
            "tables": ["bronze.nbp_interest_rate_items.parquet", "silver.nbp_policy_rates.parquet"],
            "rows": True,
            "originals": True,
            "receipts": 2,
            "described": "Landing SHA-256",
            "columns": True,
            "written again": [],
            "printed": f"{SOURCE}: 2 tables, 2 files",
        },
    )
    cases.same("S-OPER-029-2", "all workflows and the clock", found=missing, expected="0 missing, 0 gone")
    cases.same(
        "S-OPER-029-3",
        "document",
        found=lambda: f"{len(parts())} parts" if list(parts()) == PARTS else str(list(parts())),
        expected="3 parts",
    )
    cases.same(
        "S-OPER-029-3",
        "each with its check, the first with the program",
        found=lambda: (
            [text.count("**Check.**") for text in parts().values()],
            "ops.runs.take_out" in parts()[PARTS[0]],
        ),
        expected=([1, 1, 1], True),
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
