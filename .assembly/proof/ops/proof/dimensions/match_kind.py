"""Scenario check of DIM-013: a table says which code of an old list equals which code of the new one, and how.

Written by the architect before the code. The list warehouse/dimension_lists/classification_match.csv is finished and
comes with this check: list (activity or spending_purpose), from_version, from_code, to_version, to_code, match_kind.
Its sources, read on 27 December 2026, are the correspondence tables of the EU Publications Office (reuse with the
source named, Commission Decision 2011/833/EU): http://data.europa.eu/ux2/nace2/NACE2_NACE2.1 and
http://data.europa.eu/ed1/ecoicop/ECOICOP1_ECOICOP2. The kind follows from the links alone:

    the same   the code has one link, and the code there has only this one
    wider      the old code is split: each of its new codes comes from it alone
    narrower   old codes are merged: each of the old codes of the new one leads to it alone
    partly     all other links

bridge_classification_match.sql reads the file with list_file(), as dim_activity does (.assembly/agreed/warehouse/
models/gold/dimensions/dim_activity.sql), and makes one row per line, with the columns

    list, from_version, from_code, to_version, to_code, match_kind,
    from_key, to_key       '<version>:<code>', the keys of dim_activity and dim_spending_purpose
    for_calculation        boolean, true for "the same" alone

The description file has table_type bridge and rows_at_most.

warehouse/dimension_rules/match_kind.py has check_pull_request(root), root being the folder of the product. It returns,
in this order,

    refused: unknown kind equal, for activity 2007:01.11
    refused: not the same, activity 2007:01.11 has 2 links         a line says "the same", and its old or its new code
                                                                   stands in another line of this list too (one text per
                                                                   line, with the old code and the larger number)
    refused: warehouse/models/gold/x.sql joins codes that are only similar

each of the first two in the order of the lines. The last one is for every .sql and .py file under warehouse, in the
order of the paths, that reads the bridge (ref('bridge_classification_match') or gold.bridge_classification_match) and
does not name for_calculation; for .sql, comments do not count. A file that only shows the links has the words "shown as
similar" in a comment and is not refused. The file of the bridge and the folder of the rule do not count."""

from __future__ import annotations

from collections.abc import Callable
import csv
import importlib.util
import io
from typing import Any

from ops.proof.cases import Cases
from ops.proof.product import Product, described, tables
from ops.proof.store import ProofError, Store

FOLDER = "warehouse/models/gold/dimensions"
RULE = "warehouse/dimension_rules/match_kind.py"
LINKS = "warehouse/dimension_lists/classification_match.csv"
PROVES = [f"{FOLDER}/bridge_classification_match.sql", f"{FOLDER}/_bridge_classification_match.yml", RULE, LINKS]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
TABLE = "gold.bridge_classification_match"
COLUMNS = [
    "list", "from_version", "from_code", "to_version", "to_code", "match_kind", "from_key", "to_key", "for_calculation",
]  # fmt: skip
HEAD = "list,from_version,from_code,to_version,to_code,match_kind\n"
READS = "select * from {{ ref('bridge_classification_match') }}"


def checked(product: Product) -> list[str]:
    if not (product.root / RULE).exists():
        raise ProofError(f"no file {RULE}")
    spec = importlib.util.spec_from_file_location("match_kind_under_proof", product.root / RULE)
    if spec is None or spec.loader is None:
        raise ProofError(f"{RULE} cannot be read")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    check: Callable[[Any], list[str]] = module.check_pull_request
    return check(product.root)


def with_links(product: Product, *lines: str) -> list[str]:
    """What the check says about a list with these lines."""
    kept = product.read(LINKS)
    product.write(LINKS, HEAD + "".join(f"{line}\n" for line in lines))
    try:
        return checked(product)
    finally:
        product.write(LINKS, kept)


def with_program(product: Product, path: str, text: str) -> list[str]:
    """What the check says when the product has this program too."""
    product.write(path, text)
    try:
        return checked(product)
    finally:
        (product.root / path).unlink()


class Links:
    def __init__(self, store: Store) -> None:
        self.rows = store.rows(TABLE) if store.exists(TABLE) else []

    def of(self, code: str, name: str = "activity") -> list[dict[str, Any]]:
        if not self.rows:
            raise ProofError(f"no table {TABLE}")
        rows = [row for row in self.rows if (row["list"], row["from_code"]) == (name, code)]
        return sorted(rows, key=lambda row: row["to_code"])

    def use(self, code: str, name: str = "activity") -> str:
        """What happens with the series of a code: joined with the new one, or only shown beside it."""
        rows = self.of(code, name)
        if [(row["match_kind"], row["for_calculation"]) for row in rows] == [("the same", True)]:
            return "joined"
        similar = all(row["match_kind"] != "the same" and row["for_calculation"] is False for row in rows)
        return "shown, not calculated" if rows and similar else "neither"

    def told(self, code: str, name: str = "activity") -> list[tuple[str, str, str]]:
        return [(row["match_kind"], row["from_key"], row["to_key"]) for row in self.of(code, name)]


def lines_of(product: Product, path: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(product.read(path))))


def strangers(product: Product) -> int:
    """The codes of the links that the shared lists do not have."""
    known = {
        (name, row["version"], row["code"])
        for name in ("activity", "spending_purpose")
        for row in lines_of(product, f"warehouse/dimension_lists/{name}.csv")
    }
    links = lines_of(product, LINKS)
    ends = {(row["list"], row[f"{end}_version"], row[f"{end}_code"]) for row in links for end in ("from", "to")}
    return len(ends - known)


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        cases.same(
            "S-DIM-013-1",
            "the table is built",
            found=lambda: (
                "built"
                if tables(store, "bridge_classification_match") is not None and store.exists(TABLE)
                else "no table"
            ),
            expected="built",
        )
        links = Links(store)
        cases.same("S-DIM-013-1", "same content", found=lambda: links.use("01.11"), expected="joined")
        cases.same("S-DIM-013-1", "the keys", found=lambda: links.told("01.11"),
                   expected=[("the same", "2007:01.11", "2025:01.11")])  # fmt: skip
        cases.same("S-DIM-013-2", "split code", found=lambda: links.use("16.10"), expected="shown, not calculated")
        cases.same(
            "S-DIM-013-2",
            "the kind of a split code",
            found=lambda: links.told("16.10"),
            expected=[("wider", "2007:16.10", "2025:16.11"), ("wider", "2007:16.10", "2025:16.12")],
        )
        cases.same(
            "S-DIM-013-2",
            "merged codes, and codes that share a part",
            found=lambda: [links.told(code)[0][0] for code in ("01.63", "01.64", "47.11")],
            expected=["narrower", "narrower", "partly"],
        )
        cases.same("S-DIM-013-2", "one of two merged codes", found=lambda: links.use("01.63"),
                   expected="shown, not calculated")  # fmt: skip
        cases.same(
            "S-DIM-013-1",
            "both lists, one row per line, the columns",
            found=lambda: (
                {name: sum(row["list"] == name for row in links.rows) for name in ("activity", "spending_purpose")},
                sum(row["for_calculation"] for row in links.rows),
                list(links.rows[0]),
            ),
            expected=({"activity": 1597, "spending_purpose": 789}, 533 + 179, COLUMNS),
        )
        cases.same(
            "S-DIM-013-1",
            "the description file",
            found=lambda: described(product, "bridge_classification_match", "bridge", COLUMNS, [], 2386),
            expected="complete",
        )
        cases.same(
            "S-DIM-013-1",
            "codes of the finished list that the shared lists do not have",
            found=lambda: strangers(product),
            expected=0,
        )
        path = "warehouse/models/gold/x.sql"
        only = f"refused: {path} joins codes that are only similar"
        cases.same(
            "S-DIM-013-3",
            'join on "wider"',
            found=lambda: with_program(product, path, f"{READS} where match_kind = 'wider'\n")[0].split(":")[0],
            expected="refused",
        )
        for words, file, text, result in [
            ("a join without a kind", path, f"{READS}\n", [only]),
            ("for_calculation in a comment alone", path, f"{READS} -- for_calculation\n", [only]),
            ("a join on the same", path, f"{READS} where for_calculation\n", []),
            ("links that are only shown", path, f"{{# shown as similar #}}\n{READS}\n", []),
            ("the name in a comment", path, f"{{# {READS} #}}\nselect 1\n", []),
            ("a program in Python", "warehouse/y.py", 'READ = "from gold.bridge_classification_match"\n',
             ["refused: warehouse/y.py joins codes that are only similar"]),
        ]:  # fmt: skip
            cases.same("S-DIM-013-3", words, found=lambda f=file, t=text: with_program(product, f, t), expected=result)
        cases.same("S-DIM-013-3", "the product as it is", found=lambda: checked(product), expected=[])
        cases.same(
            "S-DIM-013-3",
            "lines that are wrong",
            found=lambda: with_links(
                product,
                "activity,2007,01.11,2025,01.11,the same",
                "activity,2007,01.11,2025,01.12,partly",
                "activity,2007,01.13,2025,01.13,equal",
                "activity,2007,01.14,2025,01.15,the same",
                "activity,2007,01.16,2025,01.15,narrower",
                "spending_purpose,1999,01.14,2018,01.15,the same",
            ),
            expected=[
                "refused: unknown kind equal, for activity 2007:01.13",
                "refused: not the same, activity 2007:01.11 has 2 links",
                "refused: not the same, activity 2007:01.14 has 2 links",
            ],
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
