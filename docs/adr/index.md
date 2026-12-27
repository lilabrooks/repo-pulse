# ADRs

- [0001 Python web stack](0001-python-web-stack.md): FastAPI, Starlette and uvicorn with a static dashboard, HTTPX for GitHub and HTTPX2 for API tests. Status: accepted.
- [0002 In-memory TTL cache](0002-in-memory-ttl-cache.md): 5-minute per-repo summary cache plus optional GITHUB_TOKEN from env. Status: accepted.
- [0003 Homepage-to-repo resolution](0003-homepage-to-repo-resolution.md): proposed scope change to resolve non-GitHub URLs to a repo; needs a GOAL.md constraint change. Status: proposed, not implemented.
- [0004 GitHub Actions CI](0004-github-actions-ci.md): Run core and browser tests, compile Python and check documentation mappings in GitHub Actions. Status: accepted.
- [0005 GitHub API recovery guidance](0005-github-recovery-guidance.md): Distinguish rejected tokens, exhausted quotas and secondary throttling. Status: accepted.
- [0006 Require public repository metadata](0006-public-repository-visibility.md): Check visibility before fetching more data or caching a summary. Status: accepted.
- [0007 Guide users through failed repository lookups](0007-repository-error-recovery.md): Explain missing repositories, denied access and upstream failures. Status: accepted.
- [0008 Harden CI and enable private security reporting](0008-ci-and-repository-security.md): Lock action revisions, validate CI inputs and enable GitHub security features. Status: accepted.
- [0009 Run CodeQL on pull requests from forks](0009-codeql-fork-pull-requests.md): Scan fork contributions using a read-only pull request job. Status: accepted.
- [0010 Guide recovery with structured errors and credential checks](0010-guided-recovery.md): Use structured errors, local retry timing and server-side token verification. Status: accepted.
- [0011 Enforce GitHub cooldowns and validate recovery inputs](0011-recovery-policy.md): Enforce server-side waits, validate repository inputs and handle trusted GitHub responses. Status: accepted.
- [0012 Add bounded repository maintenance analytics](0012-maintenance-analytics.md): Reuse summary data and sample up to 50 recently updated closed PRs. Status: accepted.
- [0013 Load issue and release analytics on demand](0013-optional-maintenance-details.md): Load issue closure and release frequency independently with bounded public data. Status: accepted.
- [0014 Report analytics coverage and validate time windows](0014-analytics-evidence.md): Show sample coverage and flag uncertain counts and dates. Status: accepted.
- [0015 Share concurrent GitHub lookups and reclaim expired cache entries](0015-concurrent-lookups.md): Share concurrent requests per cache key and clear expired results in batches. Status: accepted.
- [0016 Use HTTPX2 for the FastAPI test client](0016-testclient-httpx2.md): Pin Starlette and HTTPX2 for API tests while retaining HTTPX for GitHub. Status: accepted.
- [0017 Keep summaries available when pull requests are disabled](0017-disabled-pull-requests.md): Skip both PR lists only when public metadata disables them. Status: proposed.
- [0018 Preserve summaries when closed pull request analytics fail](0018-partial-merge-samples.md): Keep other results on temporary failures and exclude inverted merge dates. Status: proposed.
