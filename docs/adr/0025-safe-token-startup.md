---
type: ADR
title: Load the server token without executing shell code
description: Parse a single optional token assignment before starting Uvicorn and reject ambiguous files without echoing input.
tags: [adr, security, configuration]
timestamp: 2026-12-29T02:28:26Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-28. [PR #54](https://github.com/lilabrooks/repo-pulse/pull/54)
replaced only the shell sourcing step in [ADR 0002](0002-in-memory-ttl-cache.md).
Its cache and GitHub request policies are unchanged.

# Context

A space after the equals sign in a sourced assignment can turn the
credential into a shell command. A diagnostic can expose it and the
server can continue anonymously or with a stale inherited value.
The dashboard cannot explain a mistake that never reaches FastAPI.

# Decision

Replace only ADR 0002's shell sourcing step. Run a standard-library Python
launcher for `make run`. Interpret the optional project `.env` as UTF-8 data
before starting Uvicorn on localhost. Allow blank lines, full-line comments
and one `GITHUB_TOKEN=value` assignment. Support a literal `export ` prefix
and matching single or double quotes around the value. Allow ASCII letters,
digits and `_ . / + = -` in the value. Do not expand shell expressions.

An absent file or comment-only file leaves the inherited token alone.
An explicit blank clears it. Reject duplicate assignments, unsupported
lines, whitespace in the value, invalid encoding and unreadable files.
Validate the whole file before modifying the process environment.
Exit with fixed repair instructions and no input, token or traceback
on configuration errors. Never pass the value as a command argument.

FastAPI continues to read the environment only. Malformed inherited
values and tokens rejected by GitHub keep their existing recovery paths.
Startup makes no verification request.

# Alternatives considered

Shell error traps can miss commands that succeed. A general dotenv
parser would add a dependency and support more syntax than this single
setting needs. Removing file support would break the documented setup.

# Consequences

Users with other assignments, inline comments or shell expressions must
move them out of this file. Document the supported form in the README,
example and upgrade notes. Test startup with synthetic fixtures, including
the precedence rules and failure output.

# Rollback / revisit trigger

Revisit if more settings or token formats become necessary. If the parser
cannot safely handle new syntax, use an exported environment variable
while revising the grammar. Do not restore shell evaluation.
