"""Starts the steps with "when: a pull request" of all steps.yaml files (OPER-017), in the check of a pull request.

dev.yml runs `python -m ops.runs.pull_request` in its job "check", without any key of production. The function of such a
step takes no input and answers
    a text         it stands under the name of the step in the summary of the check (GITHUB_STEP_SUMMARY)
    a number       other than 0 makes the check red, None and 0 do not
To give a text and make the check red, a function calls ingestion.common.report.step_summary itself and answers 1.
"""


def main() -> int:
    """Runs every step, in their order; one that breaks off or answers a number makes the answer 1, the others go on."""
