---
type: ADR
title: Keep dependency documentation current across routine version updates
description: Keep exact pins in the requirements files and verify package roles and version changes in local and CI documentation checks.
tags: [adr, dependencies, ci]
timestamp: 2026-12-29T03:16:18Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-28. The implementation shipped in
[PR #60](https://github.com/lilabrooks/repo-pulse/pull/60). This extends
[ADR 0001](0001-python-web-stack.md) and the documentation check in
[ADR 0008](0008-ci-and-repository-security.md).

# Context

[PR #50](https://github.com/lilabrooks/repo-pulse/pull/50) passed its Python
tests but failed the documentation check. The package versions also appeared
in several decisions. A change to any one mapped file or the project log
could satisfy the old check while leaving another decision out of date.

# Decision

Use [core pins](../../requirements.txt) and [browser pins](../../requirements-browser.txt)
as the only sources for current versions. Document each package and its
role in a linked bullet in ADR 0001 or [ADR 0010](0010-guided-recovery.md).
Link the client and schema decisions to the same manifest. Keep numeric
three-part versions out of these four decisions. Preserve past versions
in the dated log and Git history.

Run the same read-only validation locally and in CI, regardless of author.
Check package coverage, links and mappings even when the log changes.
Only an increase in a three-part numeric version within the same major
version qualifies as routine. This includes minor updates before 1.0.
Require unchanged names, order, file placement, file mode and surrounding
text. Validate each manifest separately. A routine update satisfies only
its own documentation check. Keep checking every other changed file.

For major upgrades, downgrades and other nonroutine changes, update the
decision for each affected requirements file.

- For `requirements.txt`, update [ADR 0001](0001-python-web-stack.md).
- For `requirements-browser.txt`, update [ADR 0010](0010-guided-recovery.md).

Editing ADR 0016, ADR 0023 or the log alone cannot satisfy this check.
Added or removed packages must also match the documented inventory.
Reject unsupported syntax, duplicates and unreadable inputs.

Keep Actions workflows and their lockfile under
the existing review policy. Keep both required checks and read-only PR
permissions. Never push generated changes from CI.

# Alternatives considered

Exempting a bot or an entire diff could hide unrelated changes. A bot
that rewrites ADRs needs write access and cannot explain a new design
choice. Maintaining a second list of exact versions duplicates the files
used by the installer.

# Consequences

Reviewers still assess release risk and the meaning of each role.
Same-major updates can break compatibility. Tests and human review
remain necessary. The validator uses the Python standard library.
Preserve the local OKF integration and its tests when updating the kit.

# Rollback / revisit trigger

Revisit before introducing extras, markers, new manifest formats or
additional dependency groups. If a nonroutine change passes without
review, restore mandatory document updates for every manifest change
until the validator covers that case.
