"""Scenario check of ACCESS-013: a preview leaves the real portal alone.

Written by the architect before the code. Only main gives the setup the option --switch-dns. Without it the setup
writes deployment_configs.preview of the project and nothing else. It ends with code 1 and a text with "put main online
first" when the project, the rule or the application is missing. ops/proof/access/setup.py and sessions.py start the
setup with the option and stay as they are.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.access_preview import keys, preview, whole

PROVES = ["portal/cloudflare_setup.py"]


def main() -> int:
    """The scenarios of ACCESS-013 that ops/proof/access/setup.py and sessions.py do not hold already."""
    cases = Cases()
    one = "S-ACCESS-013-1"
    only = "PATCH /pages/projects/zohelo-data: preview; a@example.com; 0"
    cases.same(one, "calls that write", found=preview, expected=only)
    cases.same(one, "the preview is whole", found=whole, expected="2 buckets, lacks []")
    cases.same(one, "a key of its own", found=keys, expected="3 different, [0, 0, 0]")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
