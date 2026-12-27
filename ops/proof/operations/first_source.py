"""Proof of OPER-001: a temporary store proves a change before the merge.

Written by the architect. It uses the runner of the proofs only by its command, on folders of its own:

    python -m ops.proof.run --changed FILE [FILE ...] [--root FOLDER]

One stored sample, the interest rates of the National Bank of Poland, goes the whole way from the original file to the
clean table.
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock
from urllib.error import URLError
from urllib.request import urlopen

from ops import repo_check
from ops.proof.cases import Cases
from ops.proof.store import Store, sample

PROVES = [
    "ops/proof/cases.py",
    "ops/proof/run.py",
    "ops/proof/store.py",
    "ops/repo_check.py",
    "warehouse/profiles.yml",
    "warehouse/build.py",
    "warehouse/models/silver/nbp_interest_rates/*",
    "ingestion/common/r2.py",
    "ingestion/common/bulk_bronze.py",
    "ingestion/common/bronze_files.py",
    "ingestion/to_bronze/nbp_interest_rates/*",
    "ingestion/sources/nbp_interest_rates.yaml",
]
REPOSITORY = Path(__file__).resolve().parents[3]
SOURCE = "nbp_interest_rates"
NAMES = {"Reference rate": "reference"}
WRONG = """from ops.proof.cases import Cases

PROVES = ["warehouse/models/silver/nbp_interest_rates/*"]
cases = Cases()
cases.same("S-OPER-001-2", "reference 2023-10-05", found="5.57", expected="5.75")
raise SystemExit(cases.end())
"""


def runner(files: dict[str, bytes], *changed: str) -> tuple[int, list[str]]:
    """The exit code and the lines of the runner in a folder that holds only `files`."""
    with tempfile.TemporaryDirectory() as root:
        for name, body in files.items():
            path = Path(root) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        command = [sys.executable, "-m", "ops.proof.run", "--root", root, "--changed", *changed]
        done = subprocess.run(command, cwd=REPOSITORY, capture_output=True, text=True, timeout=120, check=False)
    return done.returncode, (done.stdout + done.stderr).splitlines()


def clean_table(store: Store) -> str:
    """The way of the sample: original file, raw table, clean table."""
    for entity in ("rates_archive", "rates_current"):
        store.land(SOURCE, entity, sample(SOURCE, f"{entity}.xml"), version="20231005T000000Z")
    store.step(SOURCE, "bronze.load")
    store.build("nbp_policy_rates")
    rows = store.rows("silver.nbp_policy_rates", "name_en", "effective_from", "rate_pct")
    told = "; ".join(f"{NAMES.get(r['name_en'], r['name_en'])}, {r['effective_from']}, {r['rate_pct']}" for r in rows)
    return f"silver.nbp_policy_rates holds {len(rows)} row: {told}"


def outside() -> str:
    """What a request to the production storage gives inside the store."""
    try:
        with urlopen("https://proof.r2.cloudflarestorage.com/", timeout=10) as answer:
            return f"answered {answer.status}"
    except URLError as fault:
        return "refused" if isinstance(fault.reason, ConnectionRefusedError) else f"{fault}"


def committed(*names: str) -> str:
    """How many problems the check of the repository has with a repository that holds the workflows and these files."""
    files = [*(f".github/workflows/{name}" for name in repo_check.WORKFLOWS), *names]
    with tempfile.TemporaryDirectory() as root:
        for name in files:
            path = Path(root) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("content\n", encoding="utf-8")
        with mock.patch.object(repo_check, "ROOT", Path(root)):
            problems = repo_check.repository([Path(name) for name in files])
    return f"{len(problems)} problems"


def main() -> int:
    """All scenarios of OPER-001."""
    cases = Cases()
    os.environ["STORAGE_WRITE_ACCESS_KEY"] = "a secret of the repository"
    with Store() as store:
        cases.same(
            "S-OPER-001-1",
            "the sample becomes one row of the clean table",
            found=lambda: clean_table(store),
            expected="silver.nbp_policy_rates holds 1 row: reference, 2023-10-05, 5.75",
        )
        key = "import os; print(os.environ['STORAGE_WRITE_ACCESS_KEY'])"
        cases.same(
            "S-OPER-001-3",
            "STORAGE_WRITE_ACCESS_KEY is a made-up word, not a secret of the repository",
            found=lambda: store.program([sys.executable, "-c", key]).strip(),
            expected="made-up-word",
        )
        cases.same("S-OPER-001-3", "a request to the production storage", found=outside, expected="refused")

    wrong = {"ops/proof/operations/first_source.py": WRONG.encode()}
    code, lines = runner(wrong, "warehouse/models/silver/nbp_interest_rates/nbp_policy_rates.sql")
    cases.same(
        "S-OPER-001-2",
        "the check names the proof, the row and both values",
        found=(code, lines[-1]),
        expected=(1, "check red: first_source.py, reference 2023-10-05, expected 5.75, found 5.57"),
    )
    code, lines = runner(wrong, "docs/quality.md")
    cases.same(
        "S-OPER-001-4",
        "a change of docs/quality.md alone starts no store",
        found=(code, lines[:2]),
        expected=(0, ["proofs: 0 of 1 needed", "no store is started"]),
    )
    code, lines = runner({"ops/proof/samples/x/sample.xml": b"x" * 1_400_000}, "docs/quality.md")
    cases.same(
        "S-OPER-001-5",
        "sample.xml of 1,400,000 bytes",
        found=(code, lines[-1]),
        expected=(1, "refused: 1.4 MB, the limit is 1 MB (ops/proof/samples/x/sample.xml)"),
    )
    cases.same(
        "S-OPER-001-6",
        "the repository accepts a sample and a list, 2 files",
        found=lambda: committed("ops/proof/samples/x/sample.zip", "ops/access/x.csv"),
        expected="0 problems",
    )
    cases.same(
        "S-OPER-001-6",
        "the same sample in another folder is still refused",
        found=lambda: committed("ops/sample.zip"),
        expected="1 problems",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
