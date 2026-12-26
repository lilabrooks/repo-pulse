---
type: ADR
title: Run CodeQL on pull requests from forks
description: Use GitHub's advanced CodeQL workflow to scan untrusted contributions with a read-only token.
tags: [ci, security, github-actions]
timestamp: 2026-12-26T22:33:33Z
status: proposed
---

# Status

Proposed for owner review. The owner authorized the switch from default to advanced
setup on 2026-12-26. This changes only the CodeQL setup in
[ADR 0008](0008-ci-and-repository-security.md).

# Context

GitHub's [default setup](https://docs.github.com/en/code-security/concepts/code-scanning/setup-types)
excludes pull requests from forks. Without a scan, a contributor could wait indefinitely
for the required CodeQL result. The branch must remain protected throughout the change.

# Decision

Use a locked GitHub Actions workflow for CodeQL. Scan Python, JavaScript/TypeScript
and Actions on every pull request targeting main, pushes to main and a weekly schedule.
Check out the proposed merge without persisting credentials. On pull requests, use
a read-only token, no repository secrets and no build or dependency installation.
GitHub [allows uploads for the pull request](https://docs.github.com/en/code-security/reference/code-scanning/workflow-configuration-options)
without granting the workflow write access. Grant security-events write permission
only for pushes to main and scheduled scans.

Retain first-time contributor approval. Keep both required checks on main, including
the CodeQL result published by GitHub Advanced Security.

# Alternatives considered

A privileged `pull_request_target` workflow that checked out a contributor's code
would expose a more powerful context to untrusted input. Skipping fork scans or replacing the required result with a
successful placeholder would leave contributions unchecked.

# Consequences

Maintainers review the workflow and lockfile together. Run `gh actions-lock --verify`
to check both workflows. A first-time contributor
may need approval to run workflows. A merge conflict must be resolved before a
`pull_request` workflow can scan the proposed merge.

# Rollback / revisit trigger

If uploads or the aggregate result fail, keep the merge blocked and repair the
workflow. To return to default setup, coordinate the workflow removal and settings
change, verify the required check on a same-repository PR and reassess fork coverage.
