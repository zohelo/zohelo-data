"""A temporary store for proofs: an object store and a table catalog on this machine, gone at the end.

A proof uses it like this

    from ops.proof.store import Store

    with Store() as store:
        store.land("nbp_interest_rates", "rates_archive", b"<xml .../>", version="20231005T000000Z")
        store.step("nbp_interest_rates", "bronze.load")
        store.build("nbp_policy_rates")
        rows = store.rows("silver.nbp_policy_rates")

Everything runs the product's own programs against addresses on this machine. No key of production is passed on, and a
request to any other address is refused. A second `with Store()` in the same run uses the same programs and gets an
empty store again.
"""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import AbstractContextManager
import csv
from datetime import UTC, datetime
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
from typing import Any
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "ops" / "proof" / "samples"
SAMPLE_LIMIT = 1_000_000  # bytes of one sample file
FILES_PORT = 9000
TABLES_PORT = 8181
IMAGE = "apache/iceberg-rest-fixture:1.10.0"
CONTAINER = "proof-catalog"
START_SECONDS = 120
EXTENSIONS = ("httpfs", "avro", "iceberg", "icu", "spatial", "excel")  # parts of DuckDB the product loads when it runs
BUCKETS = ("landing", "lake")
NOWHERE = "http://127.0.0.1:9"  # a port where nothing listens: a request to another machine ends here
KEPT = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "VIRTUAL_ENV", "DOCKER_HOST")
SETTINGS = {
    "STORAGE_ENDPOINT_URL": f"http://127.0.0.1:{FILES_PORT}",
    "STORAGE_WRITE_ACCESS_KEY": "made-up-word",
    "STORAGE_WRITE_SECRET_KEY": "made-up-word",
    "STORAGE_LANDING_BUCKET_NAME": BUCKETS[0],
    "STORAGE_LAKEHOUSE_BUCKET_NAME": BUCKETS[1],
    "STORAGE_LAKEHOUSE_CATALOG_NAME": "proof",
    "STORAGE_LAKEHOUSE_CATALOG_URL": f"http://127.0.0.1:{TABLES_PORT}",
    "STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN": "made-up-word",
    "PLATFORM_ACCOUNT_ID": "proof",
    "AWS_EC2_METADATA_DISABLED": "true",
    "DO_NOT_TRACK": "1",
    "DBT_PARTIAL_PARSE": "true",  # the first build of a run reads all models (25 s), the next ones only what changed
    "HTTP_PROXY": NOWHERE,
    "HTTPS_PROXY": NOWHERE,
    "http_proxy": NOWHERE,
    "https_proxy": NOWHERE,
    "NO_PROXY": "127.0.0.1,localhost",
    "no_proxy": "127.0.0.1,localhost",
    "PYTHONPATH": str(ROOT),
}


class ProofError(Exception):
    """The store or a program of the product did not do its part; the message holds the end of what it printed."""


def environment() -> dict[str, str]:
    """What a program under proof sees: made-up words for every key, and nothing of the job."""
    return {**{name: os.environ[name] for name in KEPT if name in os.environ}, **SETTINGS}


def sample(source: str, name: str) -> bytes:
    """A stored sample file of a source; one above the limit is refused."""
    body = (SAMPLES / source / name).read_bytes()
    if len(body) > SAMPLE_LIMIT:
        raise ProofError(f"refused: {len(body) / 1e6:.1f} MB, the limit is {SAMPLE_LIMIT / 1e6:.0f} MB")
    return body


def _answers(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _said(printed: str) -> str:
    """The end of what a program printed. The summary of a build names hundreds of tables in one line; whole, it would
    push the error out of sight."""
    lines = [line for line in printed.splitlines() if '"by_status":{}' in line or '"by_status":' not in line]
    return "\n".join(line[:900] for line in lines)[-3000:]


def _run(command: list[str], *, seconds: int = 900) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, cwd=ROOT, env=environment(), capture_output=True, text=True, timeout=seconds, check=False
    )


class Store(AbstractContextManager["Store"]):
    """The two programs of the store, and short ways to fill and read it."""

    def __init__(self) -> None:
        self._mine: subprocess.Popen[bytes] | None = None
        self._before: dict[str, str] = {}

    def __enter__(self) -> Store:
        self._before = dict(os.environ)
        kept = environment()
        os.environ.clear()
        os.environ.update(kept)
        try:
            self._start()
            self._empty()
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_: object) -> None:
        if self._mine:
            subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True, check=False)
            self._mine.terminate()
            self._mine.wait(timeout=30)
            self._mine = None
        os.environ.clear()
        os.environ.update(self._before)

    def _start(self) -> None:
        if _answers(FILES_PORT) and _answers(TABLES_PORT):
            return  # another proof of this run started it and stops it
        (ROOT / "warehouse" / "target" / "partial_parse.msgpack").unlink(missing_ok=True)
        self._install()
        server = shutil.which("moto_server") or str(Path(sys.executable).with_name("moto_server"))
        self._mine = subprocess.Popen(
            [server, "-H", "127.0.0.1", "-p", str(FILES_PORT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True, check=False)
        settings = {
            "AWS_ACCESS_KEY_ID": "made-up-word",
            "AWS_SECRET_ACCESS_KEY": "made-up-word",
            "AWS_REGION": "us-east-1",
            "CATALOG_WAREHOUSE": f"s3://{BUCKETS[1]}/warehouse/",
            "CATALOG_IO__IMPL": "org.apache.iceberg.aws.s3.S3FileIO",
            "CATALOG_S3_ENDPOINT": SETTINGS["STORAGE_ENDPOINT_URL"],
            "CATALOG_S3_PATH__STYLE__ACCESS": "true",
        }
        options = [part for name, value in settings.items() for part in ("-e", f"{name}={value}")]
        started = subprocess.run(
            ["docker", "run", "-d", "--name", CONTAINER, "--network", "host", *options, IMAGE],
            capture_output=True,
            text=True,
            check=False,
        )
        if started.returncode:
            raise ProofError(f"the catalog did not start: {started.stderr[-600:]}")
        self._wait()

    def _install(self) -> None:
        """The parts of DuckDB come from its own server, so they are fetched before the way out is closed."""
        code = f"import duckdb\nfor name in {EXTENSIONS}: duckdb.execute('INSTALL ' + name)"
        done = subprocess.run(
            [sys.executable, "-c", code], env=self._before, capture_output=True, text=True, check=False
        )
        if done.returncode:
            raise ProofError(f"DuckDB could not be prepared: {done.stderr[-600:]}")

    def _wait(self) -> None:
        end = time.monotonic() + START_SECONDS
        while time.monotonic() < end:
            try:
                with urlopen(f"{SETTINGS['STORAGE_LAKEHOUSE_CATALOG_URL']}/v1/config", timeout=2) as answer:
                    if answer.status == 200 and _answers(FILES_PORT):
                        return
            except OSError:
                time.sleep(0.5)
        raise ProofError(f"the store did not start in {START_SECONDS} seconds")

    def _empty(self) -> None:
        from ingestion.common.r2 import catalog

        existing = {bucket["Name"] for bucket in self.files.list_buckets()["Buckets"]}
        for bucket in BUCKETS:
            if bucket not in existing:
                request = urlopen(Request(f"{SETTINGS['STORAGE_ENDPOINT_URL']}/{bucket}", method="PUT"), timeout=10)
                request.close()
        tables = catalog()
        for (namespace,) in tables.list_namespaces():
            for name in tables.list_tables(namespace):
                tables.drop_table(name)
        for bucket in BUCKETS:
            for page in self.files.get_paginator("list_objects_v2").paginate(Bucket=bucket):
                for item in page.get("Contents", []):
                    self.files.delete_object(Bucket=bucket, Key=item["Key"])

    @property
    def files(self) -> Any:
        """The client of the object store, made the way the product makes it."""
        from ingestion.common.r2 import storage_client

        return storage_client()

    def land(
        self,
        source: str,
        entity: str,
        body: bytes,
        *,
        version: str = "20260101T000000Z",
        ingested: str | None = None,
        extension: str = "bin",
        area: str = "data",
        detail: dict[str, Any] | None = None,
        receipt: dict[str, Any] | None = None,
    ) -> str:
        """Puts one original file with its receipt where the fetching step puts it (docs/landing.md); gives its key.
        `receipt` adds or replaces fields of the receipt, for a source that writes more of them."""
        ingested = ingested or datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        stem = f"01_landing/{source}/snapshot/{area}/{entity}/{version}__{ingested}"
        key, digest = f"{stem}.{extension}", sha256(body).hexdigest()
        fields = {
            "schema_version": 3,
            "kind": f"{source}_landing",
            "source_id": source,
            "entity": entity,
            "content": "snapshot",
            "area": area,
            "version_token": version,
            "version_basis": "ingested",
            "ingested_at": ingested,
            "source_url": f"https://example.org/{source}/{entity}",
            "final_url": f"https://example.org/{source}/{entity}",
            "sha256": digest,
            "size_bytes": len(body),
            "object": {"bucket": BUCKETS[0], "key": key},
            "replaces_sha256": None,
            "code_sha": "",
            "detail": detail or {},
            **(receipt or {}),
        }
        self.files.put_object(Bucket=BUCKETS[0], Key=key, Body=body, Metadata={"sha256": digest})
        self.files.put_object(Bucket=BUCKETS[0], Key=f"{stem}.receipt.json", Body=json.dumps(fields).encode())
        return key

    def step(self, source: str, activity: str, *more: str, fails: bool = False) -> str:
        """Runs one step of a source as the pipeline does and gives what it printed. `fails` expects a failure."""
        command = [sys.executable, "run.py", "activity", "--source", source, "--activity", activity, *more]
        return self.program(command, fails=fails)

    def build(self, *models: str, fails: bool = False) -> str:
        """Builds these models with their data tests, as the pipeline does. `fails`: one of them has to fail.

        A table of Gold that fails keeps its old rows and is named as late, and the build itself ends well (OPER-031).
        """
        code = f"import sys; from warehouse import build; sys.exit(build.main({' '.join(models)!r}))"
        done = _run([sys.executable, "-c", code])
        printed = done.stdout + done.stderr
        failed = done.returncode != 0 or re.search(r'"late_tables": ?\[ ?"', printed) is not None
        if failed != fails:
            raise ProofError(f"the build of {' '.join(models)} ended with {done.returncode}\n{_said(printed)}")
        return printed

    def program(self, command: list[str], *, fails: bool = False) -> str:
        """Runs a program of the product against the store."""
        done = _run(command)
        printed = done.stdout + done.stderr
        if (done.returncode != 0) != fails:
            raise ProofError(f"{' '.join(command[1:])[:200]} ended with {done.returncode}\n{_said(printed)}")
        return printed

    def put(self, table: str, rows: Iterable[dict[str, Any]], schema: Any = None) -> None:
        """Makes a table a proof needs and does not build itself. `schema`: an Arrow schema, for an empty table."""
        import pyarrow as pa

        from ingestion.common.r2 import catalog

        data = pa.Table.from_pylist(list(rows), schema=schema)
        namespace, name = table.split(".")
        tables = catalog()
        tables.create_namespace_if_not_exists(namespace)
        if tables.table_exists((namespace, name)):
            tables.drop_table((namespace, name))
        tables.create_table((namespace, name), schema=data.schema).append(data)

    def put_sample(self, table: str, source: str, name: str) -> str:
        """Makes a table of another part from a stored CSV file; all columns are text. Gives what it did, in words."""
        rows = list(csv.DictReader(io.StringIO(sample(source, name).decode("utf-8"))))
        self.put(table, rows)
        return f"{table} loaded from the sample folder, {len(rows)} rows"

    def facts(self, source: str, blocks: str = "*") -> dict[str, Any]:
        """Loads the blocks of a source into Gold as the pipeline does; gives the summary the loader prints."""
        printed = self.step(source, "gold.observations", "--filter", blocks)
        found = [line for line in printed.splitlines() if line.startswith("{") and "-gold-observations" in line]
        if not found:
            raise ProofError(f"the loader printed no summary\n{printed[-3000:]}")
        return dict(json.loads(found[-1]))

    def rows(self, table: str, *columns: str) -> list[dict[str, Any]]:
        """All rows of a table, with these columns only when some are named, sorted by them from left to right."""
        from ingestion.common.r2 import catalog

        found = catalog().load_table(tuple(table.split("."))).scan(selected_fields=columns or ("*",)).to_arrow()
        found = found.select(columns or found.column_names)
        return sorted(found.to_pylist(), key=lambda row: [str(value) for value in row.values()])

    def exists(self, table: str) -> bool:
        """Is there such a table?"""
        from ingestion.common.r2 import catalog

        return bool(catalog().table_exists(tuple(table.split("."))))


def main() -> int:
    """`python -m ops.proof.store` starts the store and keeps it until it is stopped, for a run with many proofs."""
    with Store():
        print("the store is ready", flush=True)
        sys.stdin.read()
    return 0


if __name__ == "__main__":
    sys.exit(main())
