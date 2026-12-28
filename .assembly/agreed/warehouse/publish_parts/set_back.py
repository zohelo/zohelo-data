"""Puts the set of published files before back (PUBL-019), so that readers follow it again:

    python -m warehouse.publish_parts.set_back

BEFORE is a copy of set.json, which warehouse/publish_parts/set.py makes just before it writes a new one. The time comes
from now() of that module, asked there: `from warehouse.publish_parts import set as published`, `published.now()`."""

BEFORE = "06_published/v3/set-before.json"


def main() -> int:
    """Changes the two lists: set.json becomes the content of BEFORE with "put_back": "YYYY-MM-DDTHH:MM:SSZ", and BEFORE
    becomes the list that was in use. Prints what readers follow now and
    "The next publishing run makes a new set. Repair the cause before it." and answers 0.

    Changes nothing and answers 1, after it printed one of these texts:
    "there is no set before"
    "the set before is older than 24 hours"      more than published.HOURS since "put_back" of set.json, else its "made"
    "missing: kpi/births.2c26b46b68ffc68f.json"  files of the set before that are gone or have another size, with ", "
    """
