---
type: ADR
title: Harden CI and enable private security reporting
description: Lock action revisions, check verification inputs, and use GitHub's security features.
tags: [ci, security, github-actions]
timestamp: 2026-12-26T22:22:58Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26.

[ADR 0009](0009-codeql-fork-pull-requests.md) replaces only the default CodeQL
setup described here. The required checks and private reporting remain in force.

# Context

ADR 0004 fixes the CI platform and the two action versions. Major version tags can move.
The documentation check can also succeed when its base cannot be resolved, and a
manual run on a clean checkout can compare the checkout to itself. The local Makefile
touches the virtual environment's Python executable, which can point outside the project.
The public repository needs a private channel for vulnerability reports.

# Decision

- Keep the read-only Python tests job and its triggers. Lock both v7 actions with GitHub's
  generated workflow lockfile and disable credential persistence after checkout.
- Require a usable mapping file and a valid comparison commit before checking documentation.
  Use the PR base, the pre-push commit or the first parent for a manual run.
- Record successful installation with a stamp in the virtual environment. Check installed
  dependency compatibility with pip and verify that Git ignores the local environment file.
- Scan Python, JavaScript and Actions with CodeQL. The initial default setup
  was replaced by the [advanced workflow](0009-codeql-fork-pull-requests.md)
  to cover fork contributions. Enable private vulnerability reporting. Require both `Python tests` from GitHub Actions and
  `CodeQL` from GitHub Advanced Security on an up-to-date branch before merging
  into `main`. These requirements also apply to administrators.

# Alternatives considered

Inline full commit references would replace the major tags in ADR 0004. The original
default setup avoided maintaining a separate analysis workflow. Public issues
could expose sensitive reports before a fix is ready.

# Consequences

Review `.github/workflows/actions.lock` alongside action changes. With GitHub's
[actions-lock extension](https://github.com/github/gh-actions-lock), run
`gh actions-lock --no-narrow .github/workflows/ci.yml` to keep the v7 tags and
`gh actions-lock --verify` to check both CI and CodeQL.

The CI wrapper rejects missing or self comparisons and requires at least one source
and document pair in the map. It does not validate the full YAML schema. GitHub runs
additional security scans and maintainers need to monitor private reports. No new
Python dependency or deployment step is required.

# Rollback / revisit trigger

GitHub’s [default setup](https://docs.github.com/en/code-security/concepts/code-scanning/setup-types)
excludes fork pull requests. This triggered the switch recorded in [ADR 0009](0009-codeql-fork-pull-requests.md).
Revisit if an action update cannot be locked, comparisons fail for valid events or
security scans consistently fail. Revert the affected CI changes independently of
repository settings. If reporting moves, publish a replacement contact before turning
off private reporting.
