## Goal
robots.txt is fetched with the same certificate settings as the source own requests.

## Requirements
- OP-36

## Files to change
- ingestion/common/robots.py

## New files
- none

## Scenarios
- S-OP-36-1 | Given a source that sets REQUESTS_CA_BUNDLE to a pinned intermediate certificate | When robots.txt is read | Then the bundle is used and the file is read
- S-OP-36-2 | Given a host with an untrusted certificate and no bundle | When robots.txt is read | Then the request still fails; verification is never switched off

## Severity
blocked-task

## Blocked by
- none

## Context
sw_statistics pins an intermediate certificate through REQUESTS_CA_BUNDLE (site_tls). host_rules sends a prepared request with Session.send, which ignores that variable, so landing.inspect fails with CERTIFICATE_VERIFY_FAILED.

## Steps
- In host_rules get session.merge_environment_settings(url, {}, None, None, None) for each hop and pass verify and proxies to _send.

## Verify
- sw_statistics full dataflow passes landing.inspect.
- Another reads_pages source still passes inspect.

## Out of scope
- Certificate pins of other sources.
