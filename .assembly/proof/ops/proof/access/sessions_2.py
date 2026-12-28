"""Scenario check of ACCESS-024: who is taken off the list is signed out everywhere at once.

Written by the architect before the code. end_sessions(call, account, policy_id, before, now) of
ops/access/sessions.py gets the function `cf` of the setup, the number of the account at Cloudflare, the id of the rule
and the two lists of accounts. It prints "1 account removed, sessions of 2 applications ended". The setup calls it after
the rule and the application are written. cf ends a refused call with SystemExit.
"""

from __future__ import annotations

import io

from ops.proof.cases import Cases
from ops.proof.cloudflare import Cloudflare, code, setup, with_rule

PROVES = ["portal/cloudflare_setup.py", "ops/access/sessions.py"]


def ended(here: Cloudflare) -> list[str]:
    """The applications whose sessions were ended, in the order of the calls."""
    return [call.split("/")[-2] for call in here.writes() if call.endswith("/revoke_tokens")]


def changed(*before: str, now: str) -> str:
    """The calls that end sessions after a change of the list."""
    here = with_rule(*before, others=1)
    end = setup(here, accounts=now)
    return f"{len(ended(here))} calls" if end == 0 else f"ends with {end}"


def refused() -> str:
    """Cloudflare does not let the sessions end."""
    here, printed = with_rule("a@example.com", "b@example.com"), io.StringIO()
    here.refuse = ("/revoke_tokens",)
    end = setup(here, accounts="a@example.com", printed=printed)
    named = "an account" if "@" in f"{end}{printed.getvalue()}" else "no account"
    return f"{', '.join(sorted(here.accounts()))}, code {code(end)}, {named}"


def main() -> int:
    """All scenarios of ACCESS-024."""
    cases = Cases()
    three = "S-ACCESS-024-3"
    two = ("a@example.com", "b@example.com")
    cases.same(
        three,
        "other order, capital letters",
        found=lambda: changed(*two, now="B@example.com , a@example.com"),
        expected="0 calls",
    )
    cases.same(
        three, "both are taken off for another", found=lambda: changed(*two, now="c@example.com"), expected="2 calls"
    )
    cases.same(
        "S-ACCESS-024-3",
        "an account is added",
        found=lambda: changed("a@example.com", now="a@example.com, c@example.com"),
        expected="0 calls",
    )
    cases.same(
        "S-ACCESS-024-5",
        "the call is refused",
        found=refused,
        expected="a@example.com, b@example.com, code 1, no account",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
