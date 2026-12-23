## Goal
The portal lock file holds no glob version named by the open security alert.

## Requirements
- OP-29

## Files to change
- portal/app/package-lock.json
- portal/app/package.json

## New files
- none

## Scenarios
- S-OP-29-1 | Given Dependabot alert 64 is open | When the lock file is updated | Then the alert closes and security_alerts closes the Bug

## Severity
annoyance

## Blocked by
- none

## Context
The lock file has glob 7.2.3, pulled by rimraf and by archiver-utils under zip-stream (used by exceljs), which asks for ^7.1.4. npm audit on 23 Dec did not list glob, so read the alert for the patched version first. The Dependabot API refused this session.

## Steps
- Read alert 64 for the affected range.
- Add an npm override or update the parent so the patched version resolves; if none exists for 7.x, say so on the issue and ask the owner to dismiss it.

## Verify
- npm ci, lint, typecheck and build pass.
- Alert 64 is closed or dismissed with a reason.

## Out of scope
- exceljs (questions.md).
