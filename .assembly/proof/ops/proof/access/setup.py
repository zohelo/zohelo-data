"""Scenario check of ACCESS-010, the setup: Cloudflare lets keys of programs through to the door.

Written by the architect before the code. The door itself is checked in portal/worker/proof/access/keys.mjs. What
portal/cloudflare_setup.py does with the setting PROGRAM_KEYS (Client IDs of service tokens, a comma between):

- With at least one key there is a second shared policy "zohelo programs": decision "non_identity", include
  [{"any_valid_service_token": {}}]. The app of the portal names it after the policy for persons, precedence 2. An
  existing one is changed, never made twice, as with the policy for persons.
- The pages get the variables PROGRAM_KEYS, PLATFORM_ACCOUNT_ID (from CLOUDFLARE_ACCOUNT_ID), TABLES_BUCKET (from
  STORAGE_LAKEHOUSE_BUCKET_NAME) and TABLES_READ_TOKEN; PROGRAM_KEYS and TABLES_READ_TOKEN as "secret_text".
- Without PROGRAM_KEYS the app names only the policy for persons, and PROGRAM_KEYS and TABLES_READ_TOKEN are None,
  which takes an earlier value away. A missing TABLES_READ_TOKEN alone is None too. Neither stops the setup.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
import sys
from typing import Any
from unittest import mock

from ops.proof.cases import Cases

PROVES = ["portal/cloudflare_setup.py"]
SETTINGS = {
    "CLOUDFLARE_API_TOKEN": "t",
    "CLOUDFLARE_ACCOUNT_ID": "account-1",
    "PORTAL_SIGNIN_ALLOWED_EMAILS": "owner@example.com",
    "STORAGE_LANDING_BUCKET_NAME": "landing",
    "STORAGE_LAKEHOUSE_BUCKET_NAME": "lake",
}
KEYS = {"PROGRAM_KEYS": "one.access, two.access", "TABLES_READ_TOKEN": "read"}


class Cloudflare:
    """What Cloudflare holds: lists of things with an id, and the settings of the pages."""

    def __init__(self) -> None:
        self.held: dict[str, list[dict[str, Any]]] = {"policies": [], "apps": [], "identity_providers": []}
        self.pages: dict[str, Any] = {}

    def __call__(self, method: str, path: str, body: Any = None, allow_404: bool = False) -> Any:
        if path.endswith("/access/organizations"):
            return {"auth_domain": "team.example.cloudflareaccess.com"}
        if "/pages/projects" in path:
            self.pages = body["deployment_configs"]["production"]["env_vars"] if method == "PATCH" else self.pages
            return {}
        parts = path.split("/access/")[1].split("/")
        things = self.held[parts[0]]
        if method == "GET":
            return [dict(thing) for thing in things]
        if method == "POST":
            things.append({"id": f"{parts[0]}-{len(things) + 1}", "aud": "application-a", **body})
            return things[-1]
        found = next(thing for thing in things if thing["id"] == parts[1])
        found.update(body)
        return found


def setup(*runs: dict[str, str]) -> Cloudflare:
    """The setup, once for each of these additional settings."""
    here = Cloudflare()
    for more in runs:
        sys.modules.pop("portal.cloudflare_setup", None)
        with (
            mock.patch.dict("os.environ", {**dict.fromkeys(KEYS, ""), **SETTINGS, **more}),
            mock.patch.object(sys, "argv", ["cloudflare_setup.py"]),
            redirect_stdout(io.StringIO()),
        ):
            program = importlib.import_module("portal.cloudflare_setup")
            with mock.patch.object(program, "cf", here):
                program.main()
    return here


def rules(here: Cloudflare) -> list[list[Any]]:
    """The policies that the app of the portal names: decision and who."""
    known = {policy["id"]: policy for policy in here.held["policies"]}
    named = sorted(here.held["apps"][0]["policies"], key=lambda one: one["precedence"])
    return [[known[one["id"]]["decision"], *(next(iter(who)) for who in known[one["id"]]["include"])] for one in named]


def twice() -> str:
    """Two runs with a key: how many policies there are, and whether the portal knows the key."""
    here = setup({**KEYS, "PROGRAM_KEYS": "one.access"}, {**KEYS, "PROGRAM_KEYS": "one.access"})
    value = here.pages.get("PROGRAM_KEYS") or {}
    known = "set" if value.get("value") == "one.access" else f"{value}"
    return f"{len(here.held['policies'])} rules, PROGRAM_KEYS {known}"


def variables(*runs: dict[str, str]) -> dict[str, Any]:
    """The variables for programs after these runs."""
    names = ("PROGRAM_KEYS", "TABLES_READ_TOKEN", "TABLES_BUCKET", "PLATFORM_ACCOUNT_ID")
    given = setup(*runs).pages
    return {name: (given[name] or {}).get("value") if name in given else "not named" for name in names}


def main() -> int:
    """The last scenario of ACCESS-010."""
    cases = Cases()
    four = "S-ACCESS-010-4"
    persons, programs = ["allow", "email"], ["non_identity", "any_valid_service_token"]
    cases.same(four, "1 key, 2 runs", found=twice, expected="2 rules, PROGRAM_KEYS set")
    cases.same(four, "the app names both", found=lambda: rules(setup(KEYS)), expected=[persons, programs])
    cases.same(four, "no key any more", found=lambda: rules(setup(KEYS, {})), expected=[persons])
    fixed = {"TABLES_BUCKET": "lake", "PLATFORM_ACCOUNT_ID": "account-1"}
    cases.same(four, "the variables", found=lambda: variables(KEYS), expected={**KEYS, **fixed})
    nothing = {"PROGRAM_KEYS": None, "TABLES_READ_TOKEN": None}
    cases.same(four, "taken away", found=lambda: variables(KEYS, {}), expected={**nothing, **fixed})
    kinds = [setup(KEYS).pages.get(name, {}).get("type") for name in KEYS]
    cases.same(four, "kept secret", found=kinds, expected=["secret_text", "secret_text"])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
