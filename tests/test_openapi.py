"""Compare the published OpenAPI document with offline HTTP responses."""

import httpx
import pytest

from tests.test_repo_api import REPO_INFO, client, fake_github, use_fake_github

SUMMARY = "/api/repo/{owner}/{repo}"
MAINTENANCE = "/api/maintenance/{owner}/{repo}/{section}"


def responses(path):
    operation = "post" if path == "/api/auth/verify" else "get"
    return client.get("/openapi.json").json()["paths"][path][operation]["responses"]


def schema(response):
    return response["content"]["application/json"]["schema"]


@pytest.mark.parametrize("case", ["sample", "disabled", "service", "connect", "disconnect"])
def test_documented_summary_variants_match_the_wire(monkeypatch, case):
    def upstream(request):
        if request.url.path == "/repos/octo/hello" and case == "disabled":
            return httpx.Response(200, json={**REPO_INFO, "has_issues": False, "has_pull_requests": False})
        if request.url.params.get("state") == "closed":
            if case == "service":
                return httpx.Response(503, headers={"Retry-After": "35"})
            if case == "connect":
                raise httpx.ConnectTimeout("offline")
            if case == "disconnect":
                raise httpx.RemoteProtocolError("offline")
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    result = client.get("/api/repo/octo/hello")
    assert result.status_code == 200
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
    data = client.get("/api/maintenance/octo/hello/" + section).json()
    media = responses(MAINTENANCE)["200"]["content"]["application/json"]
    example = media["examples"][section]["value"]
    branches = media["schema"]["oneOf"]
    branch, = [item for item in branches if set(item["required"]) == data.keys()]
    assert data.keys() <= example.keys() <= branch["properties"].keys()
    if section == "issues":
        assert example["sample_size"] == example["items_scanned"] - example["skipped_dates"] - example["excluded_prs"]
        assert branch["properties"]["inverted"]["minimum"] == 1
        assert "enabled" in branch["required"]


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
    assert examples["disabled"]["pull_requests"] == {"enabled": False}
    assert examples["disabled"]["issues"] == {
        "open_issues": None, "open_prs": None, "longest_inactivity_days": None,
    }
    assert examples["partial"]["pull_requests"] == {"error": "github_unavailable", "retry_after_seconds": 35}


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
