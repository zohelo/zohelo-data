"""What the checks of ACCESS-013 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import io
from typing import Any

from ops.proof.cloudflare import Cloudflare, code, setup, with_rule


def settings(here: Cloudflare) -> dict[str, Any]:
    """The settings that the setup wrote, by "production" and "preview"."""
    found = [body["deployment_configs"] for method, path, body in here.asked if method == "PATCH" and "/pages/" in path]
    return dict(found[-1]) if found else {}


def key(here: Cloudflare, kind: str = "preview") -> str:
    """The key for download links."""
    return str(settings(here)[kind]["env_vars"]["DOWNLOAD_SIGNING_KEY"]["value"])


def preview() -> str:
    """What the setup of a branch writes; the list of accounts has one more, and nobody is let in by a branch."""
    here = with_rule("a@example.com")
    end = setup(here, accounts="a@example.com, c@example.com", online=False)
    return f"{', '.join(here.writes())}: {', '.join(settings(here))}; {', '.join(here.accounts())}; {end}"


def whole() -> str:
    """The preview has all that it needs."""
    here = with_rule("a@example.com")
    setup(here, online=False)
    given = settings(here)["preview"]
    names = {"PORTAL_SIGNIN_ALLOWED_EMAILS", "DOWNLOAD_SIGNING_KEY", "ACCESS_TEAM_DOMAIN", "ACCESS_APP_AUD"}
    return f"{len(given['r2_buckets'])} buckets, lacks {sorted(names - set(given['env_vars']))}"


def keys() -> str:
    """The keys for download links of main and of two previews."""
    main, one, two = with_rule("a@example.com"), with_rule("a@example.com"), with_rule("a@example.com")
    ends = [setup(main), setup(one, online=False), setup(two, online=False)]
    return f"{len({key(main, 'production'), key(one), key(two)})} different, {ends}"


def online() -> str:
    """What the setup of main writes."""
    here = with_rule("a@example.com")
    end = setup(here, accounts="a@example.com")
    places = {
        "/pages/projects/zohelo-data": "project",
        "/access/policies/rule-1": "rule",
        "/access/apps/app-1": "application",
    }
    written = {name for call in here.writes() for path, name in places.items() if call.endswith(path)}
    return f"{', '.join(sorted(written))}; {', '.join(sorted(settings(here)))}; {end}"


def missing(what: str) -> str:
    """The setup of a branch before main was online."""
    here, printed = with_rule("a@example.com"), io.StringIO()
    if what == "project":
        here.project = None
    else:
        here.held[what] = here.held[what][:1]
    end = setup(here, online=False, printed=printed)
    said = "put main online first" if "put main online first" in f"{end}{printed.getvalue()}" else f"{end}"
    return f"code {code(end)}, {said}, {len(here.writes())} calls that write"
