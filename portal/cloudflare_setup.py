#!/usr/bin/env python3
"""Cloudflare side of the data portal (data.zohelo.com), idempotent; run by deploy-portal.yml.

- Pages project `zohelo-data` with the API's bindings: R2 buckets LANDING and LAKEHOUSE, the
  allowed emails and a fresh download-link signing key (rotated on every deploy, as before).
- Cloudflare Access app `zohelo-data-portal` over data.zohelo.com, zohelo-data.pages.dev and every
  preview subdomain: one-time PIN to the allowed emails (the shared policy "zohelo portal sign-in").
  With PROGRAM_KEYS (Client IDs of service tokens, comma-separated) a second shared policy
  "zohelo programs" lets exactly those keys through.
- With --switch-dns (main only): attach data.zohelo.com to the project and point its DNS record at
  it, replacing the old GitHub Pages CNAME. The old value is printed for a rollback.

Env: CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID, PORTAL_SIGNIN_ALLOWED_EMAILS,
     STORAGE_LANDING_BUCKET_NAME, STORAGE_LAKEHOUSE_BUCKET_NAME,
     and optional PROGRAM_KEYS, TABLES_READ_TOKEN.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from typing import Any

import requests

from ops.access.sessions import end_sessions

PROJECT = "zohelo-data"
DOMAIN = "data.zohelo.com"
ZONE = "zohelo.com"
APP_NAME = "zohelo-data-portal"
POLICY_NAME = "zohelo portal sign-in"
PROGRAM_POLICY_NAME = "zohelo programs"
API = "https://api.cloudflare.com/client/v4"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"missing env {name}")
    return value


def optional_env(name: str) -> str | None:
    """The value of a setting, or None when it is not set."""
    return os.environ.get(name, "").strip() or None


def secret_text(value: str | None) -> dict[str, Any] | None:
    """A secret variable for the pages; None takes an earlier value away."""
    return {"type": "secret_text", "value": value} if value else None


TOKEN = env("CLOUDFLARE_API_TOKEN")
ACCOUNT = env("CLOUDFLARE_ACCOUNT_ID")
A = f"/accounts/{ACCOUNT}"


def cf(method: str, path: str, body: Any = None, allow_404: bool = False) -> Any:
    response = requests.request(method, API + path, json=body, timeout=60, headers={"Authorization": f"Bearer {TOKEN}"})
    if allow_404 and response.status_code == 404:
        return None
    payload = response.json()
    if not payload.get("success"):
        sys.exit(f"{method} {path}: {response.status_code} {payload.get('errors')}")
    return payload["result"]


def notice(title: str, message: str) -> None:
    print(f"::notice title={title}::{message}")


def pages_project(emails: list[str], keys: str | None, reader: str | None) -> None:
    team_domain = cf("GET", f"{A}/access/organizations")["auth_domain"]
    app = next((x for x in cf("GET", f"{A}/access/apps") or [] if x["name"] == APP_NAME), None)
    app_aud = app["aud"] if app and "aud" in app else ""
    runtime = {
        "compatibility_date": "2026-09-30",
        "r2_buckets": {
            "LANDING": {"name": env("STORAGE_LANDING_BUCKET_NAME")},
            "LAKEHOUSE": {"name": env("STORAGE_LAKEHOUSE_BUCKET_NAME")},
        },
        "env_vars": {
            "PORTAL_SIGNIN_ALLOWED_EMAILS": {"type": "secret_text", "value": ",".join(emails)},
            "DOWNLOAD_SIGNING_KEY": {"type": "secret_text", "value": secrets.token_hex(32)},
            "ACCESS_TEAM_DOMAIN": {"type": "plain_text", "value": team_domain},
            "ACCESS_APP_AUD": {"type": "plain_text", "value": app_aud},
            "PROGRAM_KEYS": secret_text(keys),
            "TABLES_READ_TOKEN": secret_text(reader),
            "TABLES_BUCKET": {"type": "plain_text", "value": env("STORAGE_LAKEHOUSE_BUCKET_NAME")},
            "PLATFORM_ACCOUNT_ID": {"type": "plain_text", "value": ACCOUNT},
        },
    }
    if cf("GET", f"{A}/pages/projects/{PROJECT}", allow_404=True) is None:
        cf("POST", f"{A}/pages/projects", {"name": PROJECT, "production_branch": "main"})
        notice("pages project", f"created {PROJECT}")
    cf("PATCH", f"{A}/pages/projects/{PROJECT}", {"deployment_configs": {"production": runtime, "preview": runtime}})
    notice("pages project", f"{PROJECT}: R2 bindings and variables set")


def policy_for(body: dict[str, Any]) -> dict[str, Any]:
    """The shared policy of this name, changed when it exists and made when it does not."""
    policy = next((p for p in cf("GET", f"{A}/access/policies") or [] if p["name"] == body["name"]), None)
    if policy:
        return cf("PUT", f"{A}/access/policies/{policy['id']}", body)
    return cf("POST", f"{A}/access/policies", body)


def persons_body(emails: list[str]) -> dict[str, Any]:
    """The shared rule for persons: an allow for each of these emails, signed in again every 24 hours."""
    return {
        "name": POLICY_NAME,
        "decision": "allow",
        "include": [{"email": {"email": e}} for e in emails],
        "session_duration": "24h",
    }


def shared_policies(emails: list[str], keys: str | None) -> list[dict[str, Any]]:
    """The policies the app names: the one for persons, and one for program keys when there are keys."""
    persons = policy_for(persons_body(emails))
    named = [{"id": persons["id"], "precedence": 1}]
    if keys:
        programs = policy_for(
            {
                "name": PROGRAM_POLICY_NAME,
                "decision": "non_identity",
                "include": [{"any_valid_service_token": {}}],
            }
        )
        named.append({"id": programs["id"], "precedence": 2})
    return named


def access(emails: list[str], keys: str | None) -> str:
    idps = cf("GET", f"{A}/access/identity_providers") or []
    otp = next((i for i in idps if i["type"] == "onetimepin"), None)
    if otp is None:
        otp = cf("POST", f"{A}/access/identity_providers", {"name": "One-time PIN", "type": "onetimepin", "config": {}})
    hostnames = [DOMAIN, f"{PROJECT}.pages.dev", f"*.{PROJECT}.pages.dev"]
    policies = shared_policies(emails, keys)
    app_body = {
        "name": APP_NAME,
        "type": "self_hosted",
        "domain": DOMAIN,
        "destinations": [{"type": "public", "uri": h} for h in hostnames],
        "session_duration": "24h",
        "allowed_idps": [otp["id"]],
        "auto_redirect_to_identity": True,
        "app_launcher_visible": False,
        "policies": policies,
    }
    app = next((x for x in cf("GET", f"{A}/access/apps") or [] if x["name"] == APP_NAME), None)
    if app:
        cf("PUT", f"{A}/access/apps/{app['id']}", app_body)
    else:
        cf("POST", f"{A}/access/apps", app_body)
    notice("access", f"{APP_NAME} protects {', '.join(hostnames)} for {len(emails)} email(s)")
    return policies[0]["id"]


def rule_accounts() -> list[str]:
    """The accounts the shared rule for persons holds now; none when it does not exist yet."""
    rule = next((p for p in cf("GET", f"{A}/access/policies") or [] if p["name"] == POLICY_NAME), None)
    return [who["email"]["email"] for who in rule["include"] if "email" in who] if rule else []


def sign_out(before: list[str], policy_id: str, now: list[str]) -> None:
    """Ends the sessions after an account was taken off; when Cloudflare refuses, puts the accounts back and ends with
    1."""
    try:
        end_sessions(cf, ACCOUNT, policy_id, before, now)
    except SystemExit:
        policy_for(persons_body(before))
        sys.exit(1)


def switch_dns() -> None:
    domains = cf("GET", f"{A}/pages/projects/{PROJECT}/domains") or []
    if not any(d["name"] == DOMAIN for d in domains):
        cf("POST", f"{A}/pages/projects/{PROJECT}/domains", {"name": DOMAIN})
        notice("domain", f"{DOMAIN} attached to {PROJECT}")
    zone = (cf("GET", f"/zones?name={ZONE}") or [{}])[0].get("id")
    if not zone:
        sys.exit(f"zone {ZONE} not visible to the token")
    target = f"{PROJECT}.pages.dev"
    records = cf("GET", f"/zones/{zone}/dns_records?name={DOMAIN}") or []
    cname = next((r for r in records if r["type"] == "CNAME"), None)
    others = [r for r in records if r["type"] != "CNAME"]
    if others:
        sys.exit(f"{DOMAIN} has other DNS records ({', '.join(r['type'] for r in others)}); not touching them")
    if cname is None:
        cf("POST", f"/zones/{zone}/dns_records", {"type": "CNAME", "name": DOMAIN, "content": target, "proxied": True})
        notice("dns", f"{DOMAIN} CNAME {target} created")
    elif cname["content"] != target or not cname.get("proxied"):
        notice("dns rollback value", f"{DOMAIN} was CNAME {cname['content']} (proxied={cname.get('proxied')})")
        cf("PATCH", f"/zones/{zone}/dns_records/{cname['id']}", {"content": target, "proxied": True})
        notice("dns", f"{DOMAIN} now CNAME {target} (proxied)")
    attached = cf("GET", f"{A}/pages/projects/{PROJECT}/domains") or []
    status = next((d["status"] for d in attached if d["name"] == DOMAIN), "unknown")
    notice("domain", f"{DOMAIN}: {status}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--switch-dns", action="store_true", help="attach the custom domain and point DNS at Pages")
    args = parser.parse_args()
    emails = [e.strip() for e in env("PORTAL_SIGNIN_ALLOWED_EMAILS").split(",") if e.strip()]
    keys = optional_env("PROGRAM_KEYS")
    before = rule_accounts()
    policy_id = access(emails, keys)
    sign_out(before, policy_id, emails)
    pages_project(emails, keys, optional_env("TABLES_READ_TOKEN"))
    if args.switch_dns:
        switch_dns()


if __name__ == "__main__":
    main()
