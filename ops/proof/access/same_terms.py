"""Scenario check of ACCESS-009: data that asks for the same terms stands in files of its own.

Written by the architect before the code. The list of terms comes from ops/access/terms.py (ACCESS-005); a stand-in
gives it here in its agreed form: "share_alike" is "true" for terms that ask for the same terms on everything made
from the data. Such terms are named in the refusal by a short name when their name has one in brackets or is well known
("ODbL" for odbl_1_0), else by their key.
"""

from __future__ import annotations

import importlib

from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in

PROVES = ["ops/access/same_terms.py"]
SHARED = {"cc_by_4_0_gus": "false", "eurostat_reuse": "false", "odbl_1_0": "true", "cc_by_sa_4_0_uis": "true"}
NAMES = {
    "cc_by_4_0_gus": "CC BY 4.0 (GUS)",
    "eurostat_reuse": "Eurostat reuse policy",
    "odbl_1_0": "Open Database License 1.0 (OpenStreetMap)",
    "cc_by_sa_4_0_uis": "CC BY-SA 4.0 (UIS)",
}


def terms(root: object = None) -> dict[str, dict[str, str]]:
    """Four keys of terms; two of them ask for the same terms."""
    return {key: {"licence_key": key, "name": NAMES[key], "share_alike": shared} for key, shared in SHARED.items()}


def ask(*keys: str, calculated: bool = False) -> str:
    """The terms of a file with values under these keys, or the refusal."""
    with stand_in("ops.access.terms", terms=terms):
        module = importlib.import_module("ops.access.same_terms")
        try:
            return f"terms: {module.file_terms(list(keys), calculated=calculated)}"
        except module.MixedTerms as refusal:
            return str(refusal)


def refused(*keys: str) -> str:
    """The beginning of the refusal, when both terms are named after it."""
    text, start = ask(*keys), "refused: ODbL needs a file of its own"
    named = all(key in text.removeprefix(start) or NAMES[key] in text.removeprefix(start) for key in keys)
    return start if text.startswith(start) and named else text


def ours(text: str) -> str:
    """The key of the open database licence, in the words of the issue."""
    return text.replace("odbl_1_0", "ODbL")


def main() -> int:
    """All scenarios of ACCESS-009."""
    cases = Cases()
    cases.same(
        "S-ACCESS-009-1",
        "GUS and ODbL",
        found=lambda: refused("cc_by_4_0_gus", "odbl_1_0"),
        expected="refused: ODbL needs a file of its own",
    )
    cases.same(
        "S-ACCESS-009-1",
        "the order of the values does not matter",
        found=lambda: refused("odbl_1_0", "cc_by_4_0_gus"),
        expected="refused: ODbL needs a file of its own",
    )
    cases.same(
        "S-ACCESS-009-1",
        "two terms that both ask for the same terms cannot be met in one file, even for a calculated value",
        found=lambda: ask("odbl_1_0", "cc_by_sa_4_0_uis", calculated=True).split(":")[0],
        expected="refused",
    )
    cases.same("S-ACCESS-009-2", "ODbL only", found=lambda: ours(ask("odbl_1_0")), expected="terms: ODbL")
    cases.same(
        "S-ACCESS-009-2",
        "one key named twice is one key",
        found=lambda: ours(ask("odbl_1_0", "odbl_1_0")),
        expected="terms: ODbL",
    )
    cases.same(
        "S-ACCESS-009-3",
        "calculated from both",
        found=lambda: ours(ask("cc_by_4_0_gus", "odbl_1_0", calculated=True)).replace("terms:", "file under"),
        expected="file under ODbL",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
