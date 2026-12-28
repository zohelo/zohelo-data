"""The list of licences that the portal gives out at /licences.txt (ACCESS-014).

ops/access/licences.yaml, written by people:
    allowed: [MIT, ISC, ...]
    not_shipped: ["@tailwindcss/vite", ...]          packages of "dependencies" that only build
    stated: {json-bignum 0.0.3: {licence: MIT, address: "https://..."}}    by "<name> <version>"
    others: [{name: Duck-UI, from: "https://...", terms: MIT}, ...]        parts that are not packages
"""

from pathlib import Path

LIST = "portal/app/public/licences.txt"


def packages(root: Path) -> list[tuple[str, str, str]]:
    """Name, version and licence of every package that reaches the reader, each pair of name and version once, by name,
    then by version. The licence is the one of ops/access/licences.yaml ("stated") when it stands there, else the field
    "license" of the package in package-lock.json, else "".

    A package is looked for as Node.js does: "node_modules/<name>" inside the package that asks for it, then one folder
    further out, up to the one at the top. One that is in "optionalDependencies" or "peerDependencies" only is not
    followed."""


def faults(root: Path) -> list[str]:
    """The licences that do not pass, in the order of the list: "<name> <version>: no licence is named" or
    "<name> <version>: licence <licence> is not allowed"."""


def text(root: Path) -> str:
    """The whole list as licences.txt holds it: one line "<name> <version> <licence>" for each package, then a part for
    the others with name, place and terms."""


def main() -> int:
    """`python -m ops.access.licences`: writes the list. 1, and nothing written, when `faults` finds something."""


def check_pull_request(root: Path) -> list[str]:
    """The rule of the check (OPER-037): `faults`, and "licences.txt is not up to date: run python -m
    ops.access.licences" when the file differs from `text`."""


def allowed(licence: str, list_: list[str]) -> bool:
    """"A OR B" when one of them is allowed, "A AND B" when both are; brackets may stand around and inside."""
