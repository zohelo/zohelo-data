"""The case of docs/repair.md that belongs to an alert (OPER-046).

ops/alerts/guide.yaml is one mapping from a kind, or a whole cause, to a heading of the second level in docs/repair.md:

    publisher: A publisher does not answer
    "sign-in:refused": Many refused sign-ins
"""

from pathlib import Path

START = "https://github.com/zohelo/zohelo-data/blob/main/docs/repair.md"


def link(cause: str) -> str:
    """The address of the case: the heading of the whole cause, else the one of its kind (the part before the first
    ":"), as GitHub makes it ("A source fails" -> START + "#a-source-fails"); START alone for a cause that is not in
    the list."""


def check_pull_request(root: Path) -> list[str]:
    """The faults of the list, read below root (the folder of the repository):

    'ops/alerts/guide.yaml: heading "A source fails" is missing in docs/repair.md'
    'ops/x/y.py, line 3: kind "other" is not in ops/alerts/guide.yaml'

    The second: a call of raise_alert (a name or an attribute) in a Python file of ops, ingestion, warehouse or portal
    whose cause (first argument or cause=...) begins with a text that holds ":", also in an f-string such as
    f"access:{path}". ops/proof and node_modules are left out. A cause made in another way is no fault."""
