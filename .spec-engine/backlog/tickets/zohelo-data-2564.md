## Goal
A pull request fails when the three copies of the accessibility runner differ.

## Requirements
- DP-26

## Files to change
- .github/workflows/dev.yml

## New files
- none

## Scenarios
- S-DP-26-1 | Given portal/app/a11y/a11y.mjs equals the copy on main of the other two repositories | When check-portal runs | Then it passes
- S-DP-26-2 | Given the copies differ | When check-portal runs | Then it fails and prints the difference

## Severity
annoyance

## Blocked by
- none

## Context
The files were identical on 23 Dec (portal/app/a11y/a11y.mjs here, scripts/a11y.mjs in zohelo, ops/a11y.mjs in zohelo-bi). This repository copy is the reference. The check here protects this repository; zohelo and zohelo-bi need the same step in their own repositories.

## Steps
- Add a step to check-portal that fetches the two public copies and compares them; a fetch error fails with its own message.
- Note on the issue that a runner change must merge here first.

## Verify
- A branch with a changed runner fails the step; main passes.

## Out of scope
- Changing the runner.
- The workflows of the other two repositories (area of their owners).
