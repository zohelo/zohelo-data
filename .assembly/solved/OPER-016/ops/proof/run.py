"""Runs the proofs that a change needs, in one temporary store (ops/proof/store.py).

    python -m ops.proof.run --base origin/main          the files changed since the branch left main
    python -m ops.proof.run --changed FILE [FILE ...]   these files
    python -m ops.proof.run --all                       every proof

A proof is a program in a folder under ops/proof/. It names the files it proves, as patterns:

    PROVES = ["warehouse/models/silver/nbp_interest_rates/*", "ingestion/to_bronze/nbp_interest_rates/*"]

It is needed when one of them changed, when the proof itself or a sample it names changed, and when the programs of the
proofs changed. A sample file above 1 MB and a proof without PROVES are refused. The store starts once, and only when a
needed proof uses it. A failed case is printed as `check red: <proof>, <case>`. The exit code is 1 on any fault.

A proof of a screen is a program in a folder under portal/app/proof/. It runs in Chromium, and with the line
`// engines: all` in Chromium, Firefox and WebKit. PROOF_ENGINE tells it the engine, PROOF_PICTURES the folder that
keeps a picture of a failed case.
"""

from __future__ import annotations

import argparse
from contextlib import nullcontext
from fnmatch import fnmatchcase
import os
from pathlib import Path
import re
import subprocess
import sys

from ops.proof.store import SAMPLE_LIMIT, Store, environment

ROOT = Path(__file__).resolve().parents[2]
FOLDER = "ops/proof"
SCREENS = "portal/app/proof"
SAMPLES = f"{FOLDER}/samples"
WORLDS = "worlds"  # the folder for what several proofs share; it holds no proof
ENGINES = ("chromium", "firefox", "webkit")
EVERY_ENGINE = re.compile(r"^// engines: all$", re.MULTILINE)
PATTERNS = re.compile(r"^(?:const )?PROVES = \[(.*?)\]", re.MULTILINE | re.DOTALL)
WORD = re.compile(r"""["']([^"']+)["']""")
SECONDS = 900  # one proof


def proofs(root: Path) -> dict[str, list[str] | None]:
    """Each proof with the patterns of the files it proves; None when it names none."""
    found: dict[str, list[str] | None] = {}
    for path in [file for folder in (FOLDER, SCREENS) for file in sorted((root / folder).glob("*/**/*"))]:
        name = path.relative_to(root).as_posix()
        shared = name.startswith(f"{SAMPLES}/") or path.parent.name == WORLDS or path.name == "__init__.py"
        if path.suffix in (".py", ".mjs") and not shared:
            named = PATTERNS.search(path.read_text(encoding="utf-8"))
            found[name] = (WORD.findall(named.group(1)) or None) if named else None
    return found


def large_samples(root: Path) -> list[str]:
    """Samples above the limit."""
    sizes = {path: path.stat().st_size for path in sorted((root / SAMPLES).rglob("*")) if path.is_file()}
    return [
        f"refused: {size / 1e6:.1f} MB, the limit is {SAMPLE_LIMIT / 1e6:.0f} MB ({path.relative_to(root).as_posix()})"
        for path, size in sizes.items()
        if size > SAMPLE_LIMIT
    ]


def needed(root: Path, name: str, patterns: list[str], changed: list[str]) -> bool:
    """Does this change touch what the proof proves, the proof, its samples or the programs of the proofs?"""
    text = (root / name).read_text(encoding="utf-8")
    for file in changed:
        parts = file.split("/")
        if file == name or any(fnmatchcase(file, pattern) for pattern in patterns):
            return True
        if file.startswith(f"{SAMPLES}/") and re.search(rf"\b{re.escape(parts[3])}\b", text):
            return True
        if WORLDS in parts and re.search(rf"\b{WORLDS}\W{re.escape(Path(file).stem)}\b", text):
            return True
        if file.startswith(f"{FOLDER}/") and len(parts) == 3:
            return True
        if name.startswith(f"{SCREENS}/") and Path(file).parent == Path(SCREENS):
            return True
    return False


def changed_files(base: str) -> list[str]:
    """The files this branch changed since it left `base`; a moved file counts with both names."""
    command = ["git", "diff", "--name-only", "--no-renames", f"{base}...HEAD"]
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()


def engines(root: Path, name: str) -> tuple[str, ...]:
    """The browsers a proof runs in; one empty name for a proof that needs none."""
    if not name.startswith(f"{SCREENS}/"):
        return ("",)
    return ENGINES if EVERY_ENGINE.search((root / name).read_text(encoding="utf-8")) else ENGINES[:1]


def run(root: Path, name: str, engine: str = "") -> list[str]:
    """Runs one proof, prints what it printed and gives its faults."""
    program = "node" if name.endswith(".mjs") else sys.executable
    proof = f"{Path(name).name} ({engine})" if len(engines(root, name)) > 1 else Path(name).name
    print(f"\n{name} {engine}".rstrip(), flush=True)
    given = environment()
    if engine:
        given |= {"PROOF_ENGINE": engine, "PROOF_PICTURES": os.environ.get("PROOF_PICTURES", "")}
    try:
        done = subprocess.run(
            [program, name], cwd=root, env=given, capture_output=True, text=True, timeout=SECONDS, check=False
        )
    except subprocess.TimeoutExpired:
        return [f"check red: {proof}, no result in {SECONDS} seconds"]
    print(done.stdout + done.stderr, end="", flush=True)
    failed = [line.split(" ", 2)[2] for line in done.stdout.splitlines() if re.match(r"FAILED \S+ ", line)]
    if done.returncode and not failed:
        failed = [f"ended with {done.returncode} without naming a case"]
    return [f"check red: {proof}, {words}" for words in failed]


def main(arguments: list[str] | None = None) -> int:
    """Chooses the proofs, runs them and prints the faults last."""
    parser = argparse.ArgumentParser(description="Runs the proofs that a change needs.")
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--base")
    choice.add_argument("--changed", nargs="*")
    choice.add_argument("--all", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT, help="another folder with ops/proof/, for the proof of this")
    given = parser.parse_args(arguments)

    root = given.root.resolve()
    known = proofs(root)
    faults = large_samples(root)
    faults += [
        f"refused: {name} does not name the files it proves (PROVES)" for name, named in known.items() if not named
    ]
    changed = changed_files(given.base) if given.base else given.changed or []
    chosen = [name for name, named in known.items() if named and (given.all or needed(root, name, named, changed))]
    print(f"proofs: {len(chosen)} of {len(known)} needed", flush=True)
    stored = [name for name in chosen if "ops.proof.store" in (root / name).read_text(encoding="utf-8")]
    if not stored:
        print("no store is started", flush=True)
    print(f"proofs of screens: {sum(name.startswith(f'{SCREENS}/') for name in chosen)} needed", flush=True)
    if not faults:
        with Store() if stored else nullcontext():
            for name in chosen:
                for engine in engines(root, name):
                    faults += run(root, name, engine)
    print("\n".join(["", *faults]) if faults else "\nproofs: all passed", flush=True)
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
