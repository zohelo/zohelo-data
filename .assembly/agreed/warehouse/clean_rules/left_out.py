"""The rows that a clean table leaves out are counted by reason (CLEAN-002).

A clean table that leaves rows out says so in its description: under `config: meta:` of a model in
warehouse/models/silver/**/*.yml, under `meta:` of a table in warehouse/models/bronze/*.yml whose source has the schema
silver (the tables that are built file by file).

    left_out:
      input: bronze.x_items                 # the table the rows come from; for a file, the file itself is the input
      reasons: {no period: "period is null", a total: "area = 'T'"}      # conditions on the columns of the input
      left_out_limit: 5                     # percent; 1 when it is not given
      reason: totals of the publisher       # why the limit is another one

A row counts once, for the first condition it meets. Reasons without a row are not named. The share has at most two
decimals and no zeros at its end (0.6, 1.01, 3). A share equal to the limit is allowed.
    "left out 0.6 percent: no period 60"
    "left out 3 percent: a total 300 (the limit is 5: totals of the publisher)"
    "left out 1.01 percent, the limit is 1: no period 101"
A limit without a reason stops the table: "left_out_limit without a reason".
ROOT is read at every call; the descriptions of one folder are read once, because a load asks for thousands of parts.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes" when nothing is left out, "yes: <text>" or "no: <text>"; "yes" for a table outside silver and for one
    whose description names no reasons."""
