"""Compare the published OpenAPI document with offline HTTP responses."""

import httpx
import pytest
from jsonschema import Draft202012Validator

from tests.test_repo_api import REPO_INFO, client, fake_github, use_fake_github

SUMMARY = "/api/repo/{owner}/{repo}"
MAINTENANCE = "/api/maintenance/{owner}/{repo}/{section}"
VERIFY = "/api/auth/verify"


def responses(path):
    operation = "post" if path == "/api/auth/verify" else "get"
    return client.get("/openapi.json").json()["paths"][path][operation]["responses"]


def schema(response):
    return response["content"]["application/json"]["schema"]


def test_published_response_schemas_and_examples():
    paths = client.get("/openapi.json").json()["paths"]
    for operations in paths.values():
        for operation in operations.values():
            for response in operation["responses"].values():
                for media in response.get("content", {}).values():
                    Draft202012Validator.check_schema(media["schema"])
                    validator = Draft202012Validator(media["schema"])
                    for example in media.get("examples", {}).values():
                        validator.validate(example["value"])
                for header in response.get("headers", {}).values():
                    Draft202012Validator.check_schema(header["schema"])


def assert_wire(path, result):
    response = responses(path)[str(result.status_code)]
    body = result.json()
    Draft202012Validator(schema(response)).validate(body)
    headers = response.get("headers", {})
    sample = body.get("pull_requests", {})
    if sample:
        no_store = bool(sample.get("error") or sample.get("inverted"))
        assert not headers["Cache-Control"].get("required")
    else:
        no_store = path.startswith("/api/auth/") or result.status_code not in (200, 404)
        assert ("Cache-Control" in headers) == no_store
        assert headers.get("Cache-Control", {}).get("required", False) == no_store
    if no_store:
        assert result.headers["Cache-Control"] == "no-store"
        Draft202012Validator(headers["Cache-Control"]["schema"]).validate(result.headers["Cache-Control"])
    else:
        assert "Cache-Control" not in result.headers
    wait = (sample or body).get("retry_after_seconds")
    if wait is None:
        assert "Retry-After" not in result.headers
    else:
        assert result.headers["Retry-After"] == str(wait)
        Draft202012Validator(headers["Retry-After"]["schema"]).validate(wait)


@pytest.mark.parametrize("case", [
    "sample", "authors", "zero", "disabled", "service", "connect", "disconnect", "inverted",
])
def test_documented_summary_variants_match_the_wire(monkeypatch, case):
    def upstream(request):
        if request.url.path == "/repos/octo/hello" and case == "disabled":
            return httpx.Response(200, json={**REPO_INFO, "has_issues": False, "has_pull_requests": False})
        if request.url.params.get("state") == "closed":
            if case == "zero":
                return httpx.Response(200, json=[{
                    "created_at": REPO_INFO["pushed_at"], "merged_at": REPO_INFO["pushed_at"],
                    "user": {"type": "User"},
                }])
            if case == "authors":
                created = "2024-01-01T00:00:00Z"
                return httpx.Response(200, json=[
                    {"created_at": created, "merged_at": created, "user": {"type": "User"}},
                    {"created_at": created, "merged_at": None, "user": {"type": "User"}},
                    {"created_at": created, "merged_at": "2024-01-02T00:00:00Z", "user": {"type": "Bot"}},
                    {"created_at": created, "merged_at": None, "user": None},
                ])
            if case == "service":
                return httpx.Response(503, headers={"Retry-After": "35"})
            if case == "connect":
                raise httpx.ConnectTimeout("offline")
            if case == "disconnect":
                raise httpx.RemoteProtocolError("offline")
            if case == "inverted":
                return httpx.Response(200, json=[{
                    "created_at": "2024-01-02T00:00:00Z", "merged_at": "2024-01-01T00:00:00Z",
                }])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    result = client.get("/api/repo/octo/hello")
    assert result.status_code == 200
    assert_wire(SUMMARY, result)
    data = result.json()
    success = responses(SUMMARY)["200"]
    summary = schema(success)
    assert set(summary["required"]) == data.keys()
    fields = summary["properties"]
    counts = fields["issues"]["properties"]
    assert counts["enabled"]["enum"] == [False]
    assert counts["open_prs_min"]["enum"] == [2]
    for name in ("open_issues", "open_prs"):
        assert "null" in counts[name]["type"]
    branches = fields["pull_requests"]["oneOf"]
    sample = data["pull_requests"]
    if case == "zero":
        assert sample["median_merge_seconds"] == sample["author_breakdown"]["user_median_merge_seconds"] == 0
    if case == "authors":
        assert sample["author_breakdown"] == {
            "bot_prs": 1, "unknown_prs": 1, "user_prs": 2,
            "user_merged": 1, "user_median_merge_seconds": 0,
        }
    if "sample_size" in sample:
        counts = sample["author_breakdown"]
        assert sample["merged"] + sample["closed_unmerged"] == sample["sample_size"]
        assert counts["bot_prs"] + counts["unknown_prs"] + counts["user_prs"] == sample["sample_size"]
        assert counts["user_merged"] <= min(counts["user_prs"], sample["merged"])
        assert counts["user_prs"] - counts["user_merged"] <= sample["closed_unmerged"]
        assert (sample["median_merge_seconds"] is None) == (sample["merged"] == 0)
        assert (counts["user_median_merge_seconds"] is None) == (counts["user_merged"] == 0)
    else:
        assert "author_breakdown" not in sample
    matches = [
        branch for branch in branches
        if set(branch["required"]) <= sample.keys() <= branch["properties"].keys()
        and all(value in branch["properties"][key].get("enum", [value]) for key, value in sample.items())
    ]
    assert len(matches) == 1
    assert success["headers"]["Retry-After"]["schema"]["minimum"] == 1
    assert "Cache-Control" in success["headers"]
    if case == "service":
        assert int(result.headers["retry-after"]) == sample["retry_after_seconds"] == 35
    else:
        assert "retry-after" not in result.headers


@pytest.mark.parametrize("section", ["issues", "releases"])
def test_documented_maintenance_shapes(monkeypatch, section):
    def upstream(request):
        if request.url.path.endswith("/" + section):
            return httpx.Response(200, json=[])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    result = client.get("/api/maintenance/octo/hello/" + section)
    assert_wire(MAINTENANCE, result)
    data = result.json()
    media = responses(MAINTENANCE)["200"]["content"]["application/json"]
    example = media["examples"][section]["value"]
    branches = media["schema"]["oneOf"]
    branch, = [item for item in branches if set(item["required"]) == data.keys()]
    assert data.keys() <= example.keys() <= branch["properties"].keys()
    validator = Draft202012Validator(media["schema"])
    if section == "issues":
        assert example["sample_size"] == example["items_scanned"] - example["skipped_dates"] - example["excluded_prs"]
        assert branch["properties"]["inverted"]["minimum"] == 1
        assert "enabled" in branch["required"]
        assert sum(example["closed_within_7d_reasons"].values()) == example["closed_within_7d"]
        assert data["closed_within_7d_reasons"] == {
            "completed": 0, "not_planned": 0, "duplicate": 0, "unknown": 0,
        }
        for key in data["closed_within_7d_reasons"]:
            invalid = {**data["closed_within_7d_reasons"], key: 1}
            assert not validator.is_valid({**data, "closed_within_7d_reasons": invalid})
    else:
        assert data["release_days_last_year"] == 0
        assert not validator.is_valid({**data, "release_days_last_year": 1})
        assert example["release_days_last_year"] == example["releases_last_year"] == 2
        assert validator.is_valid({
            **example, "release_days_last_year": 1, "median_interval_seconds": 600,
            "last_event_at": "2026-11-01T10:10:00+00:00",
        })
        for invalid in (0, 101, 1.5):
            assert not validator.is_valid({**example, "release_days_last_year": invalid})


def test_published_quick_closure_reasons_require_only_known_count_fields():
    media = responses(MAINTENANCE)["200"]["content"]["application/json"]
    validator = Draft202012Validator(media["schema"])
    sample = media["examples"]["issues"]["value"].copy()
    counts = sample.pop("closed_within_7d_reasons")
    assert not validator.is_valid(sample)
    for field in counts:
        incomplete = counts.copy()
        del incomplete[field]
        assert not validator.is_valid({**sample, "closed_within_7d_reasons": incomplete})
    for changes in [{"completed": -1}, {"unknown": 101}, {"duplicate": 0.5}, {"login": "octo"}]:
        assert not validator.is_valid({**sample, "closed_within_7d_reasons": {**counts, **changes}})


def test_disabled_tracker_schema_preserves_pr_counts_but_rejects_issue_data(monkeypatch):
    def upstream(request):
        if request.url.path == "/repos/octo/hello":
            return httpx.Response(200, json={**REPO_INFO, "has_issues": False})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    summary = client.get("/api/repo/octo/hello")
    assert summary.status_code == 200
    assert_wire(SUMMARY, summary)
    counts = summary.json()["issues"]
    assert counts["enabled"] is False and counts["open_prs"] == 4 and counts["open_issues"] is None
    validator = Draft202012Validator(schema(responses(SUMMARY)["200"])["properties"]["issues"])
    for total in (0, 8):
        assert not validator.is_valid({**counts, "open_issues": total})

    details = client.get("/api/maintenance/octo/hello/issues")
    disabled = details.json()
    assert details.status_code == 200 and disabled["enabled"] is False
    assert_wire(MAINTENANCE, details)
    validator = Draft202012Validator(schema(responses(MAINTENANCE)["200"]))
    for key, value in {
        "sample_size": 1, "items_scanned": 1, "excluded_prs": 1, "closed_within_7d": 1,
        "closed_within_7d_reasons": {**disabled["closed_within_7d_reasons"], "not_planned": 1},
        "skipped_dates": 1, "inverted": 1, "median_close_seconds": 0,
        "first_event_at": REPO_INFO["pushed_at"], "last_event_at": REPO_INFO["pushed_at"],
        "has_more": True, "partial": True,
    }.items():
        assert not validator.is_valid({**disabled, key: value}), key


@pytest.mark.parametrize("path", [SUMMARY, MAINTENANCE, "/api/auth/verify"])
def test_guidance_fields_are_discoverable_on_each_operation(path):
    docs = responses(path)
    denied = schema(docs["403"])
    assert "authenticated" in denied["required"]
    assert denied["properties"]["sso_required"]["enum"] == [True]
    assert ("permission" in denied["properties"]) == (path != "/api/auth/verify")
    assert {"malformed", "retry_after_seconds"} <= schema(docs["502"])["properties"].keys()
    assert {"attempts", "stop", "reset_elapsed", "authenticated", "retry_after_seconds"} <= (
        schema(docs["503"])["properties"].keys()
    )
    assert schema(docs["504"])["properties"]["phase"]["enum"] == ["connect"]


def test_published_summary_examples_preserve_required_nulls():
    media = responses(SUMMARY)["200"]["content"]["application/json"]
    examples = {key: example["value"] for key, example in media["examples"].items()}
    for body in examples.values():
        assert body.keys() == set(media["schema"]["required"])
    assert examples["available"]["pull_requests"]["merged"] == 1
    assert examples["available"]["pull_requests"]["author_breakdown"]["user_median_merge_seconds"] is None
    assert examples["disabled"]["pull_requests"] == {"enabled": False}
    assert examples["disabled"]["issues"] == {
        "open_issues": None, "open_prs": None, "longest_inactivity_days": None,
    }
    assert examples["partial"]["pull_requests"] == {"error": "github_unavailable", "retry_after_seconds": 35}


def test_published_author_breakdown_rejects_invalid_samples():
    media = responses(SUMMARY)["200"]["content"]["application/json"]
    validator = Draft202012Validator(media["schema"]["properties"]["pull_requests"])
    samples = {name: item["value"]["pull_requests"] for name, item in media["examples"].items()}
    sample = samples["available"].copy()
    counts = sample.pop("author_breakdown")
    assert not validator.is_valid(sample)
    for name in ("disabled", "partial"):
        assert not validator.is_valid({**samples[name], "author_breakdown": counts})
    for field in counts:
        incomplete = counts.copy()
        del incomplete[field]
        assert not validator.is_valid({**sample, "author_breakdown": incomplete})
    for changes in [
        {"bot_prs": -1}, {"user_prs": 51}, {"unknown_prs": 0.5}, {"login": "octo"},
        {"user_merged": 1, "user_median_merge_seconds": None},
        {"user_merged": 0, "user_median_merge_seconds": 0},
        {"user_merged": 1, "user_median_merge_seconds": -1},
        {"user_prs": 0, "user_merged": 1, "user_median_merge_seconds": 30},
    ]:
        assert not validator.is_valid({**sample, "author_breakdown": {**counts, **changes}}), changes


@pytest.mark.parametrize("path", [SUMMARY, MAINTENANCE, "/api/auth/verify"])
def test_recovery_examples_keep_token_repair_and_waits_separate(path):
    docs = responses(path)
    examples = {}
    for status in ("403", "502", "503", "504"):
        media = docs[status]["content"]["application/json"]
        for example in media["examples"].values():
            body = example["value"]
            assert set(media["schema"]["required"]) <= body.keys() <= media["schema"]["properties"].keys()
            assert body["code"] in media["schema"]["properties"]["code"]["enum"]
            examples[body["code"]] = body
    assert "retry_after_seconds" not in examples["invalid_token"]
    assert "malformed" not in examples["github_unavailable"]
    assert {"stop", "attempts"}.isdisjoint(examples["primary_rate_limit"])
    assert "reset_elapsed" not in examples["secondary_rate_limit"]
    assert "permission" not in examples["access_denied"] or "sso_required" not in examples["access_denied"]


@pytest.mark.parametrize("path", [SUMMARY, MAINTENANCE, VERIFY])
@pytest.mark.parametrize("status, fields", [
    ("403", dict(code="access_denied", authenticated=True, sso_required=True, permission="Issues")),
    ("403", dict(code="access_denied", authenticated=False, sso_required=True)),
    ("502", dict(code="invalid_token", malformed=False, retry_after_seconds=30)),
    ("502", dict(code="invalid_token")),
    ("502", dict(code="github_unavailable", malformed=False)),
    ("502", dict(code="github_certificate", retry_after_seconds=30)),
    ("503", dict(code="primary_rate_limit", authenticated=True, reset_elapsed=False, stop=False)),
    ("503", dict(code="primary_rate_limit", authenticated=True)),
    ("503", dict(code="secondary_rate_limit", authenticated=True, retry_after_seconds=30)),
    ("503", dict(code="secondary_rate_limit", authenticated=True, attempts=1, stop=False)),
    ("503", dict(code="secondary_rate_limit", authenticated=True, attempts=4, stop=False, retry_after_seconds=30)),
    ("503", dict(code="secondary_rate_limit", authenticated=True, attempts=3, stop=True, retry_after_seconds=30)),
])
def test_contradictory_recovery_fields_fail_validation(path, status, fields):
    validator = Draft202012Validator(schema(responses(path)[status]))
    assert not validator.is_valid({"detail": "Example", **fields})


def test_anonymous_denials_and_throttles_apply_only_to_lookups():
    for status, body in [
        ("403", {"code": "access_denied"}),
        ("503", {"code": "primary_rate_limit", "reset_elapsed": False}),
        ("503", {"code": "secondary_rate_limit", "attempts": 4, "stop": True, "retry_after_seconds": 30}),
    ]:
        data = {"detail": "Example", "authenticated": False, **body}
        for path in (SUMMARY, MAINTENANCE):
            Draft202012Validator(schema(responses(path)[status])).validate(data)
        assert not Draft202012Validator(schema(responses(VERIFY)[status])).is_valid(data)


@pytest.mark.parametrize("path", [SUMMARY, MAINTENANCE, VERIFY])
@pytest.mark.parametrize("status, headers, expected", [
    (401, {}, 502),
    (403, {}, 403),
    (403, {"X-GitHub-SSO": "required"}, 403),
    (403, {"X-RateLimit-Remaining": "0"}, 503),
    (404, {}, 404),
    (429, {"Retry-After": "15"}, 503),
    (451, {}, 502),
    (502, {"Retry-After": "20"}, 502),
    ("timeout", {}, 504),
])
def test_wire_error_body_and_headers(monkeypatch, path, status, headers, expected):
    def upstream(request):
        if status == "timeout":
            raise httpx.ConnectTimeout("offline")
        return httpx.Response(status, headers=headers)

    use_fake_github(monkeypatch, upstream, authenticated=True)
    if path == VERIFY:
        result = client.post(VERIFY, headers={"X-Repo-Pulse": "verify"})
    else:
        result = client.get(path.format(owner="octo", repo="hello", section="issues"))
    assert result.status_code == (502 if path == VERIFY and status == 404 else expected)
    assert_wire(path, result)


def test_wire_local_status_and_validation_headers(monkeypatch):
    use_fake_github(monkeypatch)
    assert_wire("/api/health", client.get("/api/health"))
    assert_wire("/api/auth/status", client.get("/api/auth/status"))
    assert_wire(VERIFY, client.post(VERIFY, headers={"X-Repo-Pulse": "verify"}))
    assert_wire(VERIFY, client.post(VERIFY))
    assert_wire(SUMMARY, client.get("/api/repo/octo/bad%20name"))
    assert_wire(MAINTENANCE, client.get("/api/maintenance/octo/hello/invalid"))
