"""Asks the portal whether it answers, and puts the version before back when it does not (OPER-048).

`python -m ops.runs.undo_portal check` is the last step before the release in deploy-portal.yml,
`python -m ops.runs.undo_portal now` runs when the workflow is started with undo = yes. Settings: PLATFORM_DEPLOY_TOKEN,
PLATFORM_ACCOUNT_ID, PORTAL_CHECK_KEY_ID, PORTAL_CHECK_KEY. All requests go through the package requests; the questions
to the portal follow no redirect (allow_redirects=False).

Alerts through ops/alerts/cause.py: "portal:undone" when a version was put back or there is none to put back,
"portal:key" who "the owner" when the key for programs is refused. A good answer of the portal closes "portal:undone";
status 200 to the question with the key closes "portal:key".
"""


def check() -> int:
    """0 when every question was answered well or the key is refused; 1 after a version was put back, or when there is
    no good version before."""


def now() -> int:
    """Puts the version before back at once: 0 when it was done, 1 when there is none."""


def main(arguments: list[str] | None = None) -> int:
    """The way that the command names: "check" or "now"."""
