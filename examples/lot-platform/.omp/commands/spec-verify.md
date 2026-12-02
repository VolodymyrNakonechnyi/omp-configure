---
description: Check that every scenario of an OpenSpec change or capability is implemented and covered by a test
argument-hint: <change-or-capability>
---

Target: $ARGUMENTS (`openspec show $ARGUMENTS`).

For each scenario: find the implementing code (file:line) and the test that asserts it. Produce a table scenario → code → test → status (covered / implemented-untested / missing). Run the related tests. End with the list of scenarios to cover next.
