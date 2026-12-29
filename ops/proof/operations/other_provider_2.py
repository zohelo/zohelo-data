"""Scenario check of OPER-074: one source copied to another provider and read there.

Written by the architect before the code. What the coder has to know:

    ops/runs/other_provider.py
    SETTINGS    the 4 names that change with the provider: STORAGE_ENDPOINT_URL, STORAGE_WRITE_ACCESS_KEY,
                STORAGE_WRITE_SECRET_KEY, STORAGE_LAKEHOUSE_CATALOG_URL.
    knowers(root: Path | None = None) -> list[str]
                the Python files outside ops/proof, .assembly and .venv that open the storage or the catalogue
                themselves, as paths from root (the repository when left out), sorted: a call of boto3.client,
                boto3.resource, load_catalog or RestCatalog in the code, not in a comment or a text.
    KNOWN       {file: reason}: the files of today beside the two parts that may do it
                (ingestion/common/r2.py and ingestion/common/r2_parts/files.py): ops/check_credentials.py, which
                tests other keys, and warehouse/models/gold_stage/poc_src_dbw.py, poc_src_dbw_dictionary.py and
                poc_src_eurostat.py, which run inside dbt and take the address from the settings.
    addresses(root: Path | None = None) -> list[str]
                the Python files, without ops/proof, .assembly, .venv and the two parts, with "cloudflarestorage.com"
                in their text.
    copy(source: str) -> dict[str, int]
                {"rows", "equal"}: copies the tables under "silver" in ingestion/sources/<source>.yaml. The other
                provider is given by OTHER_<name> for each of SETTINGS; while it writes and reads there, these take the
                place of the 4 settings in os.environ, and afterwards the old ones are back, also after an error.
                Only ingestion.common.r2.catalog() is used for the tables: it opens a new client when the settings have
                changed. There the tables stand in the group copy_<group>, so that nothing is replaced when both are the
                same store. A table left there by an earlier copy is replaced. "equal" counts the rows read there that
                are the same.
    main(argv: list[str] | None = None) -> int
                python -m ops.runs.other_provider <source>; prints "<source>: 390 rows, 390 equal" and ends with 1 when
                a row differs. Without one of the OTHER_ settings it stops with "missing: <names>".
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path
import tempfile
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.store import Store

PROVES = ["ops/runs/other_provider.py", "ingestion/common/r2.py", "ingestion/common/r2_parts/*"]
PARTS = ["ingestion/common/r2.py", "ingestion/common/r2_parts/files.py"]
SOURCE, TABLE = "nbp_interest_rates", "nbp_policy_rates"
ROWS = [{"rate_code": "ref", "day": str(number), "rate_pct": number / 4} for number in range(390)]
SAMPLE = {
    PARTS[1]: "import boto3\n\n\ndef client():\n    return boto3.client('s3')\n",
    PARTS[0]: "def opened():\n    from pyiceberg.catalog.rest import RestCatalog\n\n    return RestCatalog(name='a')\n",
    "ingestion/common/reader.py": '"""Uses boto3.client( through r2."""\nfrom ingestion.common import r2\n',
    "ops/proof/sample.py": "import boto3\n\nboto3.client('s3')\n",
}


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.runs.other_provider")


def made_up(look: str, more: dict[str, str] | None = None) -> list[str]:
    """What `look` finds in a small repository."""
    with tempfile.TemporaryDirectory() as folder:
        for name, text in {**SAMPLE, **(more or {})}.items():
            path = Path(folder) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return list(getattr(module(), look)(Path(folder)))


def other(store: Store) -> dict[str, str]:
    """The settings of the other provider: the same store, under another name of this machine."""
    settings = {f"OTHER_{name}": os.environ[name] for name in module().SETTINGS}
    changed = {name: value.replace("127.0.0.1", "localhost") for name, value in settings.items()}
    store.put(f"silver.{TABLE}", ROWS)
    return changed


def used(store: Store) -> list[str]:
    """The addresses of the catalogue that are opened during a copy."""
    from pyiceberg.catalog.rest import RestCatalog

    opened: list[str] = []
    real = RestCatalog.__init__

    def note(self: Any, name: str, **settings: Any) -> None:
        opened.append(str(settings.get("uri", "")).split("//")[-1].split(":")[0])
        real(self, name, **settings)

    with mock.patch.dict(os.environ, other(store)), mock.patch.object(RestCatalog, "__init__", note):
        module().copy(SOURCE)
    return sorted(set(opened) - {"127.0.0.1"})


def missing(store: Store) -> str:
    """The end when a setting is not given."""
    settings = other(store)
    settings.pop("OTHER_STORAGE_ENDPOINT_URL")
    try:
        with mock.patch.dict(os.environ, settings):
            return f"ended with {module().main([SOURCE])}"
    except SystemExit as error:
        return str(error.code)


def main() -> int:
    """All scenarios of OPER-074."""
    cases = Cases()
    third = "S-OPER-074-3"
    with Store() as store:
        cases.same(
            third, "4 settings", found=lambda: (len(module().SETTINGS), used(store)), expected=(4, ["localhost"])
        )
        cases.same(
            third, "one is missing", found=lambda: missing(store), expected="missing: OTHER_STORAGE_ENDPOINT_URL"
        )
    cases.same(
        third,
        "files with an address of the provider",
        found=lambda: f"{len(module().addresses())} program files",
        expected="0 program files",
    )
    cases.same(
        third,
        "such a file is found",
        found=lambda: made_up("addresses", {"ops/new.py": "A = 'https://x.r2.cloudflarestorage.com'\n"}),
        expected=["ops/new.py"],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
