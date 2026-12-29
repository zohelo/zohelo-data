"""Ends the sessions of the readers taken off the sign-in rule of the portal (ACCESS-011)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def same_account(account: str) -> str:
    """An account as it is compared: without capital letters and spaces."""
    return account.replace(" ", "").lower()


def gone(before: list[str], now: list[str]) -> list[str]:
    """The accounts of before that are not in now."""
    kept = {same_account(account) for account in now}
    return [account for account in before if same_account(account) not in kept]


def end_sessions(call: Callable[..., Any], account: str, policy_id: str, before: list[str], now: list[str]) -> None:
    """Signs the readers out of every application with the rule, once an account has been taken off it."""
    removed = len(gone(before, now))
    if removed == 0:
        return
    apps = call("GET", f"/accounts/{account}/access/apps") or []
    with_rule = [app for app in apps if any(p["id"] == policy_id for p in app.get("policies") or [])]
    for app in with_rule:
        call("POST", f"/accounts/{account}/access/apps/{app['id']}/revoke_tokens")
    accounts_word = "account" if removed == 1 else "accounts"
    apps_word = "application" if len(with_rule) == 1 else "applications"
    print(f"{removed} {accounts_word} removed, sessions of {len(with_rule)} {apps_word} ended")
