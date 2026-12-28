"""Scenario check of ACCESS-026: a preview leaves the real portal alone.

Written by the architect before the code. Only main gives the setup the option --switch-dns. Without it the setup
writes deployment_configs.preview of the project and nothing else. It ends with code 1 and a text with "put main online
first" when the project, the rule or the application is missing. ops/proof/access/setup.py and sessions.py start the
setup with the option and stay as they are.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.access_preview import missing, online

PROVES = ["portal/cloudflare_setup.py"]


def main() -> int:
    """The scenarios of ACCESS-013 that ops/proof/access/setup.py and sessions.py do not hold already."""
    cases = Cases()
    three = "S-ACCESS-026-4"
    four = "S-ACCESS-026-4"
    cases.same(three, "main", found=online, expected="application, project, rule; preview, production; 0")
    stops = "code 1, put main online first, 0 calls that write"
    for words, what in (("application", "apps"), ("rule", "policies"), ("project", "project")):
        cases.same(four, f"no {words}", found=lambda what=what: missing(what), expected=stops)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
