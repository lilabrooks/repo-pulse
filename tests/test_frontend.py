"""Contract tests for the static dashboard per docs/specs/frontend.md."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_index_contains_form_and_script():
    response = client.get("/")
    assert response.status_code == 200
    assert 'id="repo-form"' in response.text
    assert 'id="try-example"' in response.text
    assert 'id="connection"' in response.text
    assert "/static/app.js" in response.text
    assert "/static/style.css" in response.text


def test_recovery_panel_and_actions_are_wired():
    page = client.get("/").text
    script = client.get("/static/app.js").text
    for hook in ("recovery", "recovery-title", "recovery-detail", "edit-repo", "github-status"):
        assert f'id="{hook}"' in page
        assert hook in script
    assert 'role="status"' in page
    assert 'href="https://www.githubstatus.com/"' in page


def test_dashboard_includes_maintenance_metrics_and_accessible_chart():
    page = client.get("/").text
    for hook in (
        "active-days", "author-share", "author-exclusions", "release-age",
        "pr-inactivity", "pr-sample", "pr-merged", "pr-unmerged", "merge-time",
        "summary-check", "summary-fetched", "counts-note", "author-basis", "merge-basis", "merge-rate",
        "merge-range", "pr-excluded", "issue-range", "issue-coverage", "release-range",
        "pr-observation", "pr-empty", "development", "repo-details",
        "issues-link", "releases-link", "prs-link", "repo-link", "stat-license",
        "archive-overview", "archive-history", "pr-closed-link", "pr-idle-link",
        "pr-inactivity-details", "pr-years", "reason-label", "issue-reasons", "close-label",
        "weekly-metric", "release-days", "interval-details",
    ):
        assert page.count(f'id="{hook}"') == 1
    assert 'id="commit-chart" role="img" hidden' in page
    assert 'id="license-link"' not in page


def test_static_assets_are_served():
    js = client.get("/static/app.js")
    assert js.status_code == 200
    assert "repo-form" in js.text

    css = client.get("/static/style.css")
    assert css.status_code == 200
    assert "banner" in css.text


def test_maintenance_details_are_separate_optional_sections():
    page = client.get("/").text
    assert 'id="indicators"' in page
    for key in ("issues", "releases"):
        assert f'id="load-{key}" aria-controls="{key}-details"' in page
        assert f'id="{key}-details" hidden' in page
        assert f'id="{key}-error" class="detail-error" hidden' in page
        assert f'id="{key}-fetched"' in page
        assert f'id="{key}-coverage-note"' in page
