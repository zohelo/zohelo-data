"""The alerts that come from the states of the sources (OPER-009), raised and closed through ops/alerts/cause.py."""

from typing import Any


def causes(health: dict[str, Any]) -> list[dict[str, Any]]:
    """The present problems of _control/health.json, each with the arguments of raise_alert and "sources".

    Sources whose reason names the same server that does not answer (no connection, a time limit, or an answer from 500
    to 599) are one cause, "publisher:<server>", who "nobody". Every other source that is not good is "source:<source>".
    A source that is "waiting" has who "the owner". One that is "ended" is no cause, nor is one "on hold": its publisher
    has the alert "hold:<publisher>" of FETCH-006."""


def sync(health: dict[str, Any]) -> None:
    """Makes the open alerts equal to `causes`: opens, adds the day of a new failure ("last_failed"), closes what is
    good again. Touches only the causes "publisher:" and "source:" and the alerts of the old kind, whose title begins
    with "Pipeline failed: "."""
