"""OpenAPI descriptions only. Runtime responses are built in github.py and main.py."""


def _object(title: str, fields: dict, *, optional: tuple[str, ...] = ()) -> dict:
    return {
        "title": title, "type": "object",
        "properties": fields,
        "required": [field for field in fields if field not in optional],
    }


_TEXT = {"type": "string"}
_NULLABLE_TEXT = {"type": ["string", "null"]}
_FLAG = {"type": "boolean"}
_COUNT = {"type": "integer", "minimum": 0}
_POSITIVE = {"type": "integer", "minimum": 1}
_NULLABLE_COUNT = {"type": ["integer", "null"], "minimum": 0}
_TIME = {"type": "string", "format": "date-time"}
_EVENT = {"type": ["string", "null"], "format": "date-time"}
_MEDIAN = {"type": ["number", "null"], "minimum": 0, "description": "Seconds, or null without enough observations."}
_CONNECT = {**_TEXT, "enum": ["connect"], "description": "Only when establishing the connection timed out."}
_RETRY = {"description": "Minimum wait in seconds, when known.", "schema": _POSITIVE}
_NO_STORE = {
    "description": "Always no-store.", "required": True,
    "schema": {**_TEXT, "enum": ["no-store"]},
}

_COUNTS = _object("Open items", {
    "enabled": {**_FLAG, "enum": [False], "description": "Present only when issues are disabled."},
    "open_issues": {**_NULLABLE_COUNT, "description": "Null when tracking is disabled or counts cannot be split."},
    "open_prs": {**_NULLABLE_COUNT, "description": "Null when PRs are disabled or the exact total is unknown."},
    "open_prs_min": {**_COUNT, "enum": [2], "description": "Only when pagination proves at least two open PRs."},
    "longest_inactivity_days": _NULLABLE_COUNT,
}, optional=("enabled", "open_prs_min"))
_COUNTS["dependentSchemas"] = {"enabled": {"properties": {"open_issues": {"type": "null"}}}}

_PR_COUNT = {**_COUNT, "maximum": 50}
_AUTHOR_BREAKDOWN = {
    **_object("Closed PRs by opening account", {
        "bot_prs": {**_PR_COUNT, "description": "PRs opened by accounts marked Bot."},
        "unknown_prs": {**_PR_COUNT, "description": "Missing, malformed or unrecognized account type."},
        "user_prs": {**_PR_COUNT, "description": "PRs opened by accounts marked User, which can run automation."},
        "user_merged": {**_PR_COUNT, "description": "How many of user_prs merged."},
        "user_median_merge_seconds": {
            **_MEDIAN, "description": "Median time from creation to merge for User PRs, null if none merged.",
        },
    }),
    "description": "bot_prs, unknown_prs and user_prs sum to sample_size, including PRs closed without merging.",
    "additionalProperties": False,
    "if": {"properties": {"user_merged": {"const": 0}}},
    "then": {"properties": {"user_median_merge_seconds": {"type": "null"}}},
    "else": {"properties": {"user_prs": {"minimum": 1}, "user_median_merge_seconds": {"type": "number"}}},
}
_MERGES = _object("Closed PR sample", {
    "sample_size": _PR_COUNT,
    "partial": {**_FLAG, "description": "More pages exist or some merge dates were excluded."},
    "excluded": _COUNT,
    "inverted": {**_POSITIVE, "description": "Subset of excluded PRs merged before creation."},
    "merged": _COUNT, "closed_unmerged": _COUNT, "median_merge_seconds": _MEDIAN,
    "first_merge_at": _EVENT, "last_merge_at": _EVENT,
    "author_breakdown": _AUTHOR_BREAKDOWN,
}, optional=("inverted",))


def _failure(title: str, code: str, **optional: dict) -> dict:
    return _object(title, {"error": {**_TEXT, "enum": [code]}, **optional}, optional=tuple(optional))


_PULLS = {
    "description": "Check enabled and error before reading merge metrics. A failed sample omits those metrics.",
    "unevaluatedProperties": False,
    "oneOf": [
        _MERGES,
        _object("Pull requests disabled", {"enabled": {**_FLAG, "enum": [False]}}),
        _failure("Service unavailable", "github_unavailable", retry_after_seconds=_POSITIVE),
        _failure("Timeout", "github_timeout", phase=_CONNECT),
        _failure("Connection failed", "github_connection"),
        _failure("Certificate verification failed", "github_certificate"),
    ],
}

_ACTIVITY = _object("Default branch activity", {
    "commits_last_30d": _COUNT, "commits_excluded": _COUNT, "commits_undated": _COUNT,
    "commits_truncated": _FLAG, "last_push": _NULLABLE_TEXT,
    "daily_commits": {"type": ["array", "null"], "items": _COUNT, "minItems": 30, "maxItems": 30},
    "active_days": _NULLABLE_COUNT,
    "contributors": _object("Participation", {
        "linked_authors": _COUNT, "linked_commits": _COUNT, "top_author_commits": _COUNT,
        "bot_commits": _COUNT, "unlinked_commits": _COUNT,
    }),
})

_RELEASE = _object("Latest release", {
    "tag": _TEXT, "name": _NULLABLE_TEXT, "published_at": _EVENT, "age_days": _NULLABLE_COUNT,
})
_SUMMARY = _object("Repository summary", {
    "fetched_at": _TIME,
    "repo": _object("Public repository", {
        "full_name": _TEXT, "description": _NULLABLE_TEXT, "html_url": {**_TEXT, "format": "uri"},
        "stars": _COUNT, "forks": _COUNT, "watchers": _COUNT, "archived": _FLAG, "license": _NULLABLE_TEXT,
    }),
    "issues": _COUNTS, "pull_requests": _PULLS,
    "release": {"anyOf": [_RELEASE, {"type": "null"}]},
    "activity": _ACTIVITY,
    "pulse": _object("Pulse", {
        "verdict": {**_TEXT, "enum": ["active", "quiet", "dormant", "archived", "unknown"]},
        "reasons": {"type": "array", "items": _TEXT},
    }),
})

# Keep Swagger UI from combining mutually exclusive optional fields in its
# generated example. The same repository illustrates all three PR states.
_EXAMPLE = {
    "fetched_at": "2026-12-28T12:00:00+00:00",
    "repo": {
        "full_name": "octo/hello", "description": "Example project", "html_url": "https://github.com/octo/hello",
        "stars": 42, "forks": 3, "watchers": 2, "archived": False, "license": "MIT",
    },
    "issues": {"open_issues": 8, "open_prs": 1, "longest_inactivity_days": 2},
    "release": None,
    "activity": {
        "commits_last_30d": 1, "commits_excluded": 0, "commits_undated": 0, "commits_truncated": False,
        "daily_commits": [0] * 29 + [1], "active_days": 1, "last_push": "2026-12-28T10:00:00Z",
        "contributors": {
            "linked_authors": 1, "linked_commits": 1, "top_author_commits": 1,
            "bot_commits": 0, "unlinked_commits": 0,
        },
    },
    "pulse": {"verdict": "active", "reasons": ["last push less than a day ago", "1 commit in the last 30 days"]},
}
SUMMARY_EXAMPLES = {
    "available": {"summary": "Merge sample available", "value": {
        **_EXAMPLE,
        "pull_requests": {
            "sample_size": 2, "partial": False, "excluded": 0, "merged": 1, "closed_unmerged": 1,
            "median_merge_seconds": 5400, "first_merge_at": "2026-12-26T14:00:00+00:00",
            "last_merge_at": "2026-12-26T14:00:00+00:00",
            "author_breakdown": {
                "bot_prs": 1, "unknown_prs": 0, "user_prs": 1,
                "user_merged": 0, "user_median_merge_seconds": None,
            },
        },
    }},
    "disabled": {"summary": "Pull requests disabled", "value": {
        **_EXAMPLE,
        "issues": {"open_issues": None, "open_prs": None, "longest_inactivity_days": None},
        "pull_requests": {"enabled": False},
    }},
    "partial": {"summary": "Closed PR service failure with Retry-After: 35", "value": {
        **_EXAMPLE, "pull_requests": {"error": "github_unavailable", "retry_after_seconds": 35},
    }},
}

SUMMARY_RESPONSE = {
    "description": (
        "Public summary. Counts can be null and the pulse can be unknown. "
        "When pull_requests.enabled is false, both PR lists are disabled. "
        "If only the closed PR request fails temporarily, the other results remain usable. "
        "Check pull_requests.error and wait for any Retry-After delay before manually repeating the lookup."
    ),
    "headers": {
        "Retry-After": {
            "description": "Only for a delayed closed PR service failure. Matches pull_requests.retry_after_seconds.",
            "schema": _POSITIVE,
        },
        "Cache-Control": {
            "description": "no-store for a failed PR request or a merge dated before creation.",
            "schema": {**_TEXT, "enum": ["no-store"]},
        },
    },
    "content": {"application/json": {"schema": _SUMMARY}},
}

_COVERAGE = {
    "full_name": _TEXT, "fetched_at": _TIME, "sample_size": _COUNT,
    "first_event_at": _EVENT, "last_event_at": _EVENT, "has_more": _FLAG,
    "skipped_dates": _COUNT, "partial": _FLAG,
}
_REASON_COUNTS = {
    **_object("GitHub closure reasons within seven days", {
        key: {**_COUNT, "maximum": 100}
        for key in ("completed", "not_planned", "duplicate", "unknown")
    }),
    "description": (
        "Counts sum to closed_within_7d. Missing or unrecognized reasons count as unknown. "
        "Completed does not guarantee a fix."
    ),
    "additionalProperties": False,
}
_ISSUES = _object("Issue closure", {
    **_COVERAGE,
    "enabled": {**_FLAG, "description": "False for a disabled tracker. Counts are zero and the median is null."},
    "items_scanned": _COUNT, "excluded_prs": _COUNT,
    "inverted": {**_POSITIVE, "description": "Already included in skipped_dates. Omitted when zero."},
    "closed_within_7d": _COUNT, "median_close_seconds": _MEDIAN,
    "closed_within_7d_reasons": _REASON_COUNTS,
}, optional=("inverted",))
_ISSUES.update({
    "allOf": [{
        "if": {"properties": {"closed_within_7d": {"const": 0}}},
        "then": {"properties": {
            "closed_within_7d_reasons": {"const": dict.fromkeys(_REASON_COUNTS["properties"], 0)},
        }},
    }],
    "if": {"properties": {"enabled": {"const": False}}},
    "then": {"properties": {
        "items_scanned": {"const": 0}, "excluded_prs": {"const": 0}, "sample_size": {"const": 0},
        "closed_within_7d": {"const": 0}, "skipped_dates": {"const": 0}, "inverted": False,
        "first_event_at": {"type": "null"}, "last_event_at": {"type": "null"},
        "median_close_seconds": {"type": "null"}, "partial": {"const": False}, "has_more": {"const": False},
    }},
})
_RELEASES = _object("Release frequency", {
    **_COVERAGE, "releases_last_year": _COUNT, "median_interval_seconds": _MEDIAN,
    "release_days_last_year": {
        **_COUNT, "maximum": 100,
        "description": "Distinct UTC dates among the observed stable releases in the past 365 days.",
    },
})
_RELEASES.update({
    "if": {"properties": {"releases_last_year": {"const": 0}}},
    "then": {"properties": {"release_days_last_year": {"const": 0}}},
    "else": {"properties": {"release_days_last_year": {"minimum": 1}}},
})
_SECTION_EXAMPLE = {
    "full_name": "octo/hello", "fetched_at": "2026-12-28T12:00:00+00:00",
    "first_event_at": "2026-11-01T10:00:00+00:00", "last_event_at": "2026-12-01T10:00:00+00:00",
    "sample_size": 2, "has_more": False,
}
_SECTION_EXAMPLES = {
    "issues": {"summary": "Issue closure with one inverted date", "value": {
        **_SECTION_EXAMPLE, "enabled": True, "items_scanned": 4, "excluded_prs": 1,
        "skipped_dates": 1, "inverted": 1, "partial": True, "closed_within_7d": 2,
        "closed_within_7d_reasons": {"completed": 1, "not_planned": 0, "duplicate": 1, "unknown": 0},
        "median_close_seconds": 86400,
    }},
    "releases": {"summary": "Release frequency", "value": {
        **_SECTION_EXAMPLE, "skipped_dates": 0, "partial": False,
        "releases_last_year": 2, "release_days_last_year": 2, "median_interval_seconds": 2592000,
    }},
}
MAINTENANCE_RESPONSE = {
    "description": "Issue closure (issues) or stable release frequency (releases). Check partial for incomplete coverage.",
    "content": {"application/json": {"schema": {"oneOf": [_ISSUES, _RELEASES]}, "examples": _SECTION_EXAMPLES}},
}


def status_doc(description: str, *states: str, no_store: bool = False) -> dict:
    schema = _object("Status", {"status": {**_TEXT, "enum": list(states)}})
    response = {"description": description, "content": {"application/json": {"schema": schema}}}
    if no_store:
        response["headers"] = {"Cache-Control": _NO_STORE}
    return response


def error_doc(
    description: str, *codes: str, examples: dict | None = None, variants: list[dict] | None = None,
    verifying: bool = False, **optional: dict,
) -> dict:
    fields = {"detail": _TEXT}
    if codes:  # The public-only 404 has just a detail string.
        fields["code"] = {**_TEXT, "enum": list(codes)}
    if "access_denied" in codes or "primary_rate_limit" in codes:
        fields["authenticated"] = {**_FLAG, "description": "A credential was configured, even on a local refusal."}
        if verifying:  # Anonymous verification always returns a local 200.
            fields["authenticated"]["const"] = True
    schema = _object("Error", {**fields, **optional}, optional=tuple(optional))
    schema["additionalProperties"] = False
    if variants:
        schema["oneOf"] = variants
    response = {"description": description, "content": {"application/json": {"schema": schema}}}
    if codes:
        response["headers"] = {"Cache-Control": _NO_STORE}
    if examples:
        response["content"]["application/json"]["examples"] = examples
    if "retry_after_seconds" in optional:
        response["headers"]["Retry-After"] = _RETRY
    return response


def _example(code: str, detail: str, **fields) -> dict:
    return {"summary": code, "value": {"code": code, "detail": detail, **fields}}


def github_errors(*, verifying: bool) -> dict:
    gateway_codes = [
        "invalid_token", "github_unavailable", "github_connection", "github_response",
        "github_certificate", "github_restricted",
    ]
    denial = {"sso_required": {**_FLAG, "enum": [True], "description": "Authorize the token for the organization."}}
    if not verifying:
        gateway_codes.append("authentication_required")
        denial["permission"] = {
            **_TEXT, "enum": ["Metadata", "Pull requests", "Issues", "Contents"],
            "description": "Read permission to check for a credentialed repository request.",
        }
    # Keep common fields discoverable at the top level. Within a variant,
    # a false schema prohibits that property even when its type would fit.
    access = [
        {
            "properties": {"authenticated": {"const": True}},
            "oneOf": [{"required": ["permission"]}, {"required": ["sso_required"]}],
        },
        {"properties": {"authenticated": {"const": False}, "permission": False, "sso_required": False}},
    ]
    return {
        403: error_doc(
            "Check account access and any required SSO authorization.", "access_denied",
            examples={"sso": _example(
                "access_denied", "Sign in to the organization and check the token's SSO authorization.",
                authenticated=True, sso_required=True,
            )},
            verifying=verifying, variants=None if verifying else access, **denial,
        ),
        502: error_doc(
            "For invalid_token, replace or remove the server token and restart. "
            "For github_certificate, check the clock and trusted certificates. "
            "For github_restricted, check access policy with your administrator.",
            *gateway_codes,
            variants=[
                {
                    "properties": {"code": {"const": "invalid_token"}, "retry_after_seconds": False},
                    "required": ["malformed"],
                },
                {"properties": {"code": {"const": "github_unavailable"}, "malformed": False}},
                {"properties": {
                    "code": {"not": {"enum": ["invalid_token", "github_unavailable"]}},
                    "malformed": False, "retry_after_seconds": False,
                }},
            ],
            examples={
                "rejected": _example("invalid_token", "Replace or remove GITHUB_TOKEN and restart Repo Pulse.",
                                     malformed=False),
                "certificate": _example("github_certificate", "Check the system clock and trusted certificates."),
                "restricted": _example("github_restricted", "Check the legal restriction with your administrator."),
                "outage": _example("github_unavailable", "Check GitHub Status and wait at least 35 seconds.",
                                   retry_after_seconds=35),
            },
            malformed={**_FLAG, "description": "For invalid_token, true for a local format error and false for rejection."},
            retry_after_seconds={**_POSITIVE, "description": "Only for github_unavailable with a known wait."},
        ),
        503: error_doc(
            "Wait before retrying. If stop is true, investigate other GitHub traffic first.",
            "primary_rate_limit", "secondary_rate_limit", verifying=verifying,
            variants=[
                {
                    "properties": {"code": {"const": "primary_rate_limit"}, "attempts": False, "stop": False},
                    "required": ["reset_elapsed"],
                },
                {
                    "properties": {"code": {"const": "secondary_rate_limit"}, "reset_elapsed": False},
                    "required": ["attempts", "stop", "retry_after_seconds"],
                    "if": {"properties": {"attempts": {"minimum": 4}}},
                    "then": {"properties": {"stop": {"const": True}}},
                    "else": {"properties": {"stop": {"const": False}}},
                },
            ],
            examples={
                "quota": _example("primary_rate_limit", "GitHub API rate limit exceeded. Wait at least 120 seconds.",
                                  authenticated=True, reset_elapsed=False, retry_after_seconds=120),
                "throttle": _example("secondary_rate_limit", "Pause other requests and wait at least 75 seconds.",
                                     authenticated=True, attempts=1, stop=False, retry_after_seconds=75),
            },
            reset_elapsed={**_FLAG, "description": "Primary only. True if the reported reset time has passed."},
            attempts={**_POSITIVE, "description": "Secondary only. Includes the first throttled request."},
            stop={**_FLAG, "description": "Secondary only. True after three unsuccessful retries."},
            retry_after_seconds={**_POSITIVE, "description": "Wait at least this many seconds before retrying."},
        ),
        504: error_doc(
            "Check connectivity and GitHub Status before retrying.", "github_timeout",
            examples={"connect": _example("github_timeout", "Check your network, VPN or firewall.", phase="connect")},
            phase=_CONNECT,
        ),
    }


REPOSITORY_ERRORS = {
    **github_errors(verifying=False),
    400: error_doc("Check the owner and repository name.", "invalid_repository"),
    404: error_doc("Check that the repository address is correct and public."),
    # Path segments are validated by the app (400). A fallback prevents FastAPI
    # from advertising the automatic 422 used for typed request validation.
    "4XX": {"description": "Other HTTP client errors outside the repository lookup."},
}
