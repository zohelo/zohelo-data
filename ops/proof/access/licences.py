"""Scenario check of ACCESS-014: a script writes the list of licences.

Written by the architect before the code. The functions and the form of ops/access/licences.yaml are described in
.assembly/agreed/ops/access/licences.py.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.access_licences import found, others, today, walked

PROVES = ["ops/access/licences.py", "ops/access/licences.yaml"]


def main() -> int:
    """All scenarios of ACCESS-014."""
    cases = Cases()
    one = "S-ACCESS-014-1"
    two = "S-ACCESS-014-2"
    listed = ["deep 1.0.0 Apache-2.0", "loop 1.5.0 ISC", "loop 2.0.0 ISC", "react 19.3.1 MIT"]
    cases.same(one, "a small product", found=walked, expected=listed)
    names = ("react", "@duckdb/duckdb-wasm", "monaco-editor", "vite")
    words = "react MIT, @duckdb/duckdb-wasm MIT, monaco-editor MIT, vite not listed"
    cases.same(one, "the list of the portal", found=lambda: today(*names), expected=words)
    cases.same(one, "parts that are no packages", found=others, expected="named")
    for words, licence in (("one of two", "(MPL-2.0 OR Apache-2.0)"), ("both", "(MIT AND Zlib)")):
        cases.same(
            two, words, found=lambda licence=licence: found(name="mixed", version="1.0.0", license=licence), expected=[]
        )
    half = ["mixed 1.0.0: licence (MIT AND GPL-3.0-only) is not allowed"]
    cases.same(
        two,
        "only one of both",
        found=lambda: found(name="mixed", version="1.0.0", license="(MIT AND GPL-3.0-only)"),
        expected=half,
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
