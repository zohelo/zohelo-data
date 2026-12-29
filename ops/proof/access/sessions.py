"""Scenario check of ACCESS-011: who is taken off the list is signed out everywhere at once.

Written by the architect before the code. end_sessions(call, account, policy_id, before, now) of
ops/access/sessions.py gets the function `cf` of the setup, the number of the account at Cloudflare, the id of the rule
and the two lists of accounts. It prints "1 account removed, sessions of 2 applications ended". The setup calls it after
the rule and the application are written. cf ends a refused call with SystemExit.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys

from ops.proof.cases import ROOT, Cases
from ops.proof.cloudflare import SETTINGS, Cloudflare, setup, with_rule

PROVES = ["portal/cloudflare_setup.py", "ops/access/sessions.py"]
ALONE = """
import sys
from ops.proof.cloudflare import with_rule
import requests
here = with_rule("a@example.com", "b@example.com")
class Answer:
    status_code = 200
    def __init__(self, result): self.result = result
    def json(self): return {"success": True, "result": self.result}
def request(method, url, json=None, **_):
    return Answer(here(method, url.split("/client/v4")[1], json, allow_404=True))
requests.request = requests.api.request = request
for name in [name for name in sys.modules if name.split(".")[0] == "ops"]:
    del sys.modules[name]
sys.path[0] = "portal"
sys.argv = ["portal/cloudflare_setup.py", "--switch-dns"]
exec(compile(open(sys.argv[0]).read(), sys.argv[0], "exec"), {"__name__": "__main__", "__file__": sys.argv[0]})
"""


def ended(here: Cloudflare) -> list[str]:
    """The applications whose sessions were ended, in the order of the calls."""
    return [call.split("/")[-2] for call in here.writes() if call.endswith("/revoke_tokens")]


def removed() -> str:
    """One of two accounts is taken off; two of three applications have the rule."""
    here, printed = with_rule("a@example.com", "b@example.com", others=1), io.StringIO()
    end = setup(here, accounts="a@example.com", printed=printed)
    line = "1 account removed, sessions of 2 applications ended"
    said = line if line in printed.getvalue() else printed.getvalue()
    shown = "an account" if "@" in printed.getvalue() else "no account"
    return f"{', '.join(sorted(ended(here)))}; {said}; {shown}; {end}"


def after_the_rule() -> str:
    """The sessions end after the shorter list is in the rule, or the person signs in again at once."""
    here = with_rule("a@example.com", "b@example.com")
    setup(here, accounts="a@example.com")
    writes = here.writes()
    first = next((n for n, call in enumerate(writes) if call.endswith("/revoke_tokens")), -1)
    return "after it" if first > writes.index("PUT /access/policies/rule-1") else "before it, or never"


def as_in_the_workflow() -> str:
    """The setup as deploy-portal.yml starts it: Python looks for modules in portal/ only."""
    known = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    done = subprocess.run(
        [sys.executable, "-c", ALONE],
        cwd=ROOT,
        env={**known, **SETTINGS, "PORTAL_SIGNIN_ALLOWED_EMAILS": "a@example.com"},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    said = "sessions ended" if "1 account removed, sessions of 1 application" in done.stdout else done.stdout[-300:]
    return f"{said}, code {done.returncode}" if done.returncode == 0 else done.stderr[-400:]


def main() -> int:
    """All scenarios of ACCESS-011."""
    cases = Cases()
    one = "S-ACCESS-011-1"
    words = "app-1, app-2; 1 account removed, sessions of 2 applications ended; no account; 0"
    cases.same(one, "one of two accounts is taken off", found=removed, expected=words)
    cases.same(one, "when the sessions end", found=after_the_rule, expected="after it")
    cases.same("S-ACCESS-011-2", "no PYTHONPATH", found=as_in_the_workflow, expected="sessions ended, code 0")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
