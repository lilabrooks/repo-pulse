"""End-to-end recovery checks with real JS, FastAPI and offline GitHub responses."""

import re
import socket
import threading
import time
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from app import cache
from browser_tests.server import app, mock_github


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        yield browser
        browser.close()


@contextmanager
def serve(sock, mode):
    # Uvicorn closes its listener on shutdown. Keep the original port for restarts.
    with mock_github(mode, freeze_time=True) as fake, sock.dup() as listener:
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline, "Server did not start"
                time.sleep(0.01)
            yield fake
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            assert not thread.is_alive()


@contextmanager
def restartable_dashboard(browser, mode):
    with socket.socket() as sock, ExitStack() as servers:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/"

        def restart(new_mode):
            servers.close()
            return servers.enter_context(serve(sock, new_mode))

        fake = restart(mode)
        with browser.new_context(timezone_id="America/Toronto", locale="en-US") as context:
            # Local requests must reach Uvicorn even while the test thread
            # waits for the fake server. Intercept only off-origin requests.
            context.route(re.compile(r"^(?!" + re.escape(url) + r")"), lambda route: route.abort())
            page = context.new_page()
            page.goto(url)
            initial = "Anonymous" if mode == "anonymous" else "Token configured"
            expect(page.locator("#auth-status")).to_have_text(initial)
            assert not fake.calls, "Showing configured state must not call GitHub"
            yield page, fake, restart
            assert "hidden-" not in page.content() and "mock-only" not in page.content()


@contextmanager
def dashboard(browser, mode="anonymous"):
    with restartable_dashboard(browser, mode) as (page, fake, _):
        yield page, fake


def lookup(page, name):
    page.locator("#repo-input").fill(f"octo/{name}")
    page.get_by_role("button", name="Check pulse").click()


def verification_button(page):
    button = page.locator("#verify-token")
    if not button.is_visible():
        page.locator("#connection > summary").click()
    expect(button).to_be_visible()
    return button


def expect_suppressed_chart(page):
    # A collapsed disclosure alone must not mask an incomplete chart.
    chart = page.locator("#commit-chart")
    expect(chart).to_be_hidden()
    expect(chart).to_have_js_property("hidden", True)


def expect_above(page, first, second):
    """Test the reading order on screen, including elements below the fold."""
    upper, lower = page.locator(first), page.locator(second)
    expect(upper).to_be_visible()
    expect(lower).to_be_visible()
    assert upper.bounding_box()["y"] < lower.bounding_box()["y"], f"{first} should precede {second}"


def recovery(page, title, remedy):
    expect(page.locator("#recovery-title")).to_have_text(re.compile(title, re.IGNORECASE))
    steps = page.locator("#recovery-steps")
    expect(steps).to_be_visible()
    expect(steps).to_contain_text(re.compile(remedy, re.IGNORECASE))
    assert steps.locator("li").count() >= 2
    expect(page.locator("#dashboard")).to_be_hidden()


@pytest.mark.parametrize("mode", ["anonymous", "valid", "invalid", "malformed", "denied"])
def test_verify_only_on_request(browser, mode):
    with dashboard(browser, mode) as (page, fake):
        expect(page.locator("#verify-token")).to_be_hidden()
        page.locator("#connection > summary").press("Enter")
        expect(page.locator("#verify-token")).to_be_visible()
        expect(page.locator("#verify-token")).to_have_accessible_name("Check authentication")
        assert not fake.calls
        with page.expect_response("**/api/auth/verify") as result:
            page.locator("#verify-token").click()
        assert fake.calls["/user"] == (0 if mode in ("anonymous", "malformed") else 1)
        assert "hidden-" not in result.value.text() and "mock-only" not in result.value.text()
        if mode == "denied":
            recovery(page, "permission|denied", "token")
        elif mode in ("invalid", "malformed"):
            recovery(page, "GitHub token", "make run")
            expect(page.locator("#auth-status")).to_have_text("Last check failed")
        else:
            status = "Anonymous" if mode == "anonymous" else "Token verified"
            expect(page.locator("#auth-status")).to_have_text(status)


@pytest.mark.parametrize("mode", ["valid", "malformed"])
def test_invalid_token_lookup(browser, mode):
    with dashboard(browser, mode) as (page, fake):
        page.set_viewport_size({"width": 375, "height": 720})
        lookup(page, "token")
        recovery(page, "GitHub token", "GITHUB_TOKEN")
        expect(page.locator("#verify-token")).to_be_visible()
        expect(page.locator("#auth-status")).to_have_text("Last check failed")
        expect(page.locator("#recovery-steps li").first).to_have_text(
            "Repo Pulse caught a formatting error in the server token before contacting GitHub."
            if mode == "malformed" else "GitHub rejected the server token. It may have expired or been revoked."
        )
        handoff = page.locator("#recovery .token-handoff")
        expect(handoff).to_be_visible()
        expect(handoff.locator("strong")).to_have_text("Don’t have server access?")
        expect(handoff.locator("p")).to_have_text([
            "Keep this tab open. Ask the server operator to replace the token and restart Repo Pulse. Never share tokens.",
            "Once they confirm the restart, select Check authentication under Connection.",
        ])
        expect_above(page, "#recovery .token-handoff", "#recovery .token-setup")
        setup = page.locator("#recovery details.token-setup")
        expect(setup.locator("summary")).to_have_text("Run the server? Update or remove the token")
        expect(setup).to_have_js_property("open", False)
        expect(page.locator("#recovery code:visible, #recovery a:visible")).to_have_count(0)
        activate(setup.locator("summary"))
        expect(setup).to_have_js_property("open", True)
        expect(setup.locator("strong")).to_have_text(["Use a new token.", "Continue anonymously."])
        expect(setup).to_contain_text("Stop Repo Pulse with Ctrl+C")
        expect(setup).to_contain_text("Replace GITHUB_TOKEN in .env or your shell.")
        expect(setup).to_contain_text("without spaces or extra characters")
        expect(setup).to_contain_text("Even a blank assignment in .env overrides the shell.")
        expect(setup).to_contain_text("Remove GITHUB_TOKEN from both .env and your shell.")
        expect(setup).to_contain_text("In the same terminal, restart with make run, then select Check authentication.")
        expect(setup).to_contain_text("Look for Token verified or Anonymous.")
        expect(setup).to_contain_text(".env beside the Repo Pulse Makefile")
        expect(setup).to_contain_text("GITHUB_TOKEN=")
        expect(setup).to_contain_text("unset GITHUB_TOKEN")
        expect(setup).to_contain_text("Keep the value out of the browser")
        expect(page.locator("#recovery input, #recovery textarea")).to_have_count(0)
        assert fake.calls.total() == (0 if mode == "malformed" else 1)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        reason = "before contacting GitHub" if mode == "malformed" else "GitHub rejected"
        expect(page.locator("#recovery-steps")).to_contain_text(reason)
        settings = setup.get_by_role("link", name="Manage tokens")
        expect(settings).to_be_visible()
        expect(settings).to_have_attribute("href", "https://github.com/settings/tokens")
        guide = setup.get_by_role("link", name="Token setup guide")
        expect(guide).to_be_visible()
        expect(guide).to_have_attribute(
            "href", "https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/"
            "managing-your-personal-access-tokens",
        )
        expect(page.locator("#rate-docs")).to_be_hidden()
        assert fake.calls["/repos/octo/token"] == (0 if mode == "malformed" else 1)


@pytest.mark.parametrize("mode", ["valid", "anonymous"])
def test_replace_rejected_token_restart_verify_and_repeat_lookup(browser, mode):
    with restartable_dashboard(browser, "invalid") as (page, old, restart):
        lookup(page, "hello")
        recovery(page, "GitHub token", "GitHub rejected")
        expect(page.locator("#auth-status")).to_have_text("Last check failed")
        assert old.calls == {"/repos/octo/hello": 1}

        fresh = restart(mode)
        verification_button(page).click()
        expected = "Token verified" if mode == "valid" else "Anonymous"
        expect(page.locator("#auth-status")).to_have_text(expected)
        expect(page.locator("#recovery")).to_be_hidden()
        expect(page.locator("#status")).to_contain_text("octo/hello")
        expect(page.locator("#status")).to_contain_text("Retry lookup")
        retry = page.get_by_role("button", name="Retry lookup", exact=True)
        expect(retry).to_be_enabled()
        verification_calls = {"/user": 1} if mode == "valid" else {}
        assert fresh.calls == verification_calls
        with page.expect_response("**/api/auth/status") as refreshed:
            activate(retry)
        refreshed.value.finished()
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        expect(page.locator("#recovery")).to_be_hidden()
        expect(page.locator("#auth-status")).to_have_text(expected)
        expect(page.locator("#repo-form button")).to_have_text("Check pulse")
        assert fresh.calls == {
            **verification_calls, "/repos/octo/hello": 1, "/repos/octo/hello/pulls": 2,
            "/repos/octo/hello/releases/latest": 1, "/repos/octo/hello/commits": 1,
        }


@pytest.mark.parametrize("edit", ["before", "during", "after"])
def test_edited_address_cannot_resurrect_the_interrupted_lookup(browser, edit):
    with restartable_dashboard(browser, "invalid") as (page, _, restart):
        lookup(page, "hello")
        expect(page.locator("#auth-status")).to_have_text("Last check failed")
        fresh = restart("valid")
        address = page.locator("#repo-input")
        if edit == "before":
            address.fill("octo/other")
        if edit == "during":
            pending = []
            page.route("**/api/auth/verify", lambda route: pending.append(route), times=1)
            with page.expect_request("**/api/auth/verify"):
                verification_button(page).click()
            address.fill("octo/other")
            pending[0].continue_()
        else:
            verification_button(page).click()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        if edit == "after":
            expect(page.locator("#repo-form button")).to_have_text("Retry lookup")
            address.fill("octo/other")
        expect(page.locator("#status")).not_to_contain_text("octo/hello")
        expect(page.get_by_role("button", name="Retry lookup")).to_have_count(0)
        expect(page.locator("#repo-form button")).to_have_text("Check pulse")
        assert fresh.calls == {"/user": 1}
        address.press("Enter")
        expect(page.locator("#repo-name")).to_have_text("octo/other")
        assert fresh.calls["/repos/octo/hello"] == 0


def test_failed_verification_preserves_the_original_lookup_until_repair(browser):
    with restartable_dashboard(browser, "invalid") as (page, old, restart):
        lookup(page, "hello")
        expect(page.locator("#auth-status")).to_have_text("Last check failed")
        with page.expect_response("**/api/auth/verify") as rejected:
            verification_button(page).click()
        assert rejected.value.json()["code"] == "invalid_token"
        expect(page.get_by_role("button", name="Retry lookup")).to_have_count(0)
        assert old.calls == {"/repos/octo/hello": 1, "/user": 1}
        fresh = restart("valid")
        verification_button(page).click()
        expect(page.locator("#status")).to_contain_text("octo/hello")
        assert fresh.calls == {"/user": 1}
        page.get_by_role("button", name="Retry lookup").click()
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        assert fresh.calls["/repos/octo/hello"] == 1


@pytest.mark.parametrize("mode", ["invalid", "valid"])
def test_lookup_after_token_removal_clears_previous_badge(browser, mode):
    with restartable_dashboard(browser, mode) as (page, _, restart):
        if mode == "invalid":
            lookup(page, "hello")
            expect(page.locator("#auth-status")).to_have_text("Last check failed")
        else:
            verification_button(page).click()
            expect(page.locator("#auth-status")).to_have_text("Token verified")
        fresh = restart("anonymous")
        lookup(page, "hello")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        expect(page.locator("#auth-status")).to_have_text("Anonymous")
        assert fresh.calls["/user"] == 0


@pytest.mark.parametrize("name", ["quota", "missing"])
def test_failed_lookup_refreshes_removed_token(browser, name):
    with restartable_dashboard(browser, "valid") as (page, _, restart):
        verification_button(page).click()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        expect(page.locator("#verification-note")).to_contain_text("last check")
        fresh = restart("anonymous")
        lookup(page, name)
        expect(page.locator("#auth-status")).to_have_text("Anonymous")
        expect(page.locator("#verification-note")).to_be_hidden()
        expect(page.locator("#recovery")).to_be_visible()
        assert fresh.calls == {f"/repos/octo/{name}": 1}


def test_failed_lookup_preserves_known_rejection(browser):
    with dashboard(browser, "valid") as (page, fake):
        lookup(page, "token")
        expect(page.locator("#auth-status")).to_have_text("Last check failed")
        with page.expect_response("**/api/auth/status") as refreshed:
            lookup(page, "primary")
        refreshed.value.finished()
        expect(page.locator("#countdown")).to_be_visible()
        expect(page.locator("#auth-status")).to_have_text("Last check failed")
        assert fake.calls.total() == 2


@pytest.mark.parametrize("repo", ["denied", "missing"])
def test_address_edits_keep_verification_steps_and_unrelated_failures_cannot_verify(browser, repo):
    with restartable_dashboard(browser, "invalid") as (page, old, restart):
        verify = verification_button(page)
        verify.press("Enter")
        recovery(page, "GitHub token", "Replace GITHUB_TOKEN")
        expect(verify).to_be_focused()
        address = page.locator("#repo-input")
        address.press_sequentially(f"octo/{repo}")
        expect(address).to_be_focused()
        recovery(page, "GitHub token", "Replace GITHUB_TOKEN")
        page.locator("#recovery .token-setup summary").click()
        expect(page.get_by_role("link", name="Manage tokens")).to_be_visible()
        assert old.calls == {"/user": 1}

        fresh = restart("valid")
        with page.expect_response("**/api/auth/status") as refreshed:
            address.press("Enter")
        refreshed.value.finished()
        expect(page.locator("#recovery-title")).to_have_text(
            "Check repository permissions" if repo == "denied" else "Repository not found"
        )
        expect(page.locator("#auth-status")).to_have_text("Last check failed")
        expect(page.locator("#verification-note")).to_have_text(
            "After a restart, select Check authentication to verify the new token or confirm anonymous access."
        )
        assert fresh.calls["/user"] == 0
        verify.press("Enter")
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        expect(page.locator("#verification-note")).not_to_contain_text("failed")
        assert fresh.calls["/user"] == 1


def test_cached_lookup_does_not_verify_token(browser):
    with dashboard(browser, "valid") as (page, fake):
        lookup(page, "hello")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        lookup(page, "token")
        expect(page.locator("#auth-status")).to_have_text("Last check failed")
        lookup(page, "hello")
        expect(page.locator("#auth-status")).to_have_text("Token configured")
        assert fake.calls["/repos/octo/hello"] == 1
        assert fake.calls["/user"] == 0


def test_late_lookup_status_cannot_overwrite_verification(browser):
    with dashboard(browser, "valid") as (page, fake):
        delayed = []
        page.route("**/api/auth/status", lambda route: delayed.append(route))
        with page.expect_request("**/api/auth/status"):
            lookup(page, "hello")
        verification_button(page).click()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        with page.expect_response("**/api/auth/status") as stale:
            delayed[0].fulfill(json={"status": "anonymous"})
        stale.value.finished()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        assert fake.calls["/user"] == 1


def test_verification_after_fix_clears_recovery(browser):
    with dashboard(browser, "invalid") as (page, fake):
        # A typed address is not an interrupted lookup.
        page.locator("#repo-input").fill("octo/hello")
        verification_button(page).click()
        expect(page.locator("#auth-status")).to_have_text("Last check failed")
        fake.verification = 200
        verification_button(page).click()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        expect(page.locator("#recovery")).to_be_hidden()
        expect(page.get_by_role("button", name="Retry lookup")).to_have_count(0)
        expect(page.locator("#repo-form button")).to_have_text("Check pulse")
        expect(page.locator("#status")).not_to_contain_text("octo/hello")
        assert fake.calls == {"/user": 2}


@pytest.mark.parametrize("name", ["missing", "private"])
def test_correct_repository(browser, name):
    with dashboard(browser, "valid") as (page, _):
        lookup(page, name)
        recovery(page, "repository not found", "public")
        page.locator("#edit-repo").click()
        expect(page.locator("#repo-input")).to_be_focused()
        page.keyboard.insert_text("octo/hello")
        page.keyboard.press("Enter")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        expect(page.locator("#recovery")).to_be_hidden()


@pytest.mark.parametrize("mode, name, title, remedy", [
    ("anonymous", "token", "authentication required", "token"),
    ("anonymous", "denied", "permissions", "owner"),
    ("valid", "denied", "permissions", "Pull requests"),
    ("anonymous", "timeout", "timed out", "GitHub Status"),
    ("anonymous", "offline", "connection", "api.github.com"),
    ("anonymous", "malformed", "repository URL", "public"),
    ("anonymous", "badstatus", "repository URL", "public"),
    ("anonymous", "outage", "service error", "GitHub Status"),
    ("valid", "unavailable", "service error", "GitHub Status"),
])
def test_distinct_guidance_on_mobile(browser, mode, name, title, remedy):
    with dashboard(browser, mode) as (page, _):
        page.set_viewport_size({"width": 375, "height": 720})
        lookup(page, name)
        recovery(page, title, remedy)
        if name in ("outage", "unavailable", "timeout"):
            expect(page.locator("#github-status")).to_have_attribute("href", "https://www.githubstatus.com/")
            expect(page.locator("#token-settings")).to_be_hidden()
        if name == "unavailable":
            expect(page.locator("#retry")).to_be_enabled()
            expect(page.locator("#countdown")).to_be_hidden()
        if name == "outage":
            expect(page.locator("#retry")).to_be_disabled()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("mode, name", [
    ("anonymous", "primary"), ("anonymous", "no-reset"), ("valid", "primary"), ("valid", "no-reset"),
    ("valid", "secondary"), ("anonymous", "fallback"), ("valid", "combined"),
])
def test_rate_limit_guidance(browser, mode, name):
    with dashboard(browser, mode) as (page, _):
        freeze_clock(page)
        lookup(page, name)
        primary = name in ("primary", "no-reset")
        recovery(page, "API rate limit" if primary else "secondary rate limit", "retry|wait")
        expect(page.locator("#rate-docs")).to_be_visible()
        expect(page.locator("#rate-docs")).to_have_attribute(
            "href", "https://docs.github.com/en/rest/using-the-rest-api/"
            "rate-limits-for-the-rest-api#exceeding-the-rate-limit",
        )
        expect(page.locator("#token-docs")).to_be_hidden()
        setup = page.locator("#recovery .quota-setup")
        if primary and mode == "anonymous":
            expect(setup).to_have_js_property("open", False)
            expect(setup.locator("summary")).to_have_text("Increase the limit with a GitHub token")
            expect_above(page, "#retry", "#recovery .quota-setup")
            expect(page.locator("#recovery code:visible")).to_have_count(0)
            expect(setup.locator("a")).to_be_hidden()
            activate(setup.locator("summary"))
            expect(setup.locator("p")).to_have_text([
                "Optional for people who run Repo Pulse. Set GITHUB_TOKEN in .env or your shell. "
                "Even a blank assignment in .env overrides the shell.",
                "Restart with make run, then reload this page. Reloading clears the address and any open results.",
            ])
            guide = setup.get_by_role("link", name="Token setup guide")
            expect(guide).to_be_visible()
            expect(guide).to_have_attribute("href", page.locator("#token-docs").get_attribute("href"))
        else:
            expect(setup).to_have_count(0)
        if name == "primary":
            advice = (
                "You can retry without a token."
                if mode == "anonymous" else "Pause other tools that share your GitHub quota."
            )
            expect(page.locator("#recovery-steps li")).to_have_text([
                "Wait until the countdown ends, then retry.", advice,
            ])
        if not primary:
            expect(page.locator("#recovery-steps li")).to_have_text([
                "Pause GitHub requests and wait until the countdown ends before retrying.",
                "Pause other tools using GitHub. Repeated limits can increase the wait.",
            ])
        if name == "no-reset":
            expect(page.locator("#countdown")).to_be_hidden()
            expect(page.locator("#retry")).to_be_enabled()
        else:
            expect(page.locator("#retry")).to_be_disabled()
            if name in ("combined", "primary"):
                expect(page.locator("#countdown")).to_have_text(re.compile(r"2:00|1:59"))
            if name == "fallback":
                expect(page.locator("#countdown")).to_have_text("1:00")


@pytest.mark.parametrize("name, waits", [
    ("combined-long", (600, 150)),
    ("combined-fallback", (60, 120)),
])
def test_combined_limit_countdown_tracks_secondary_retries(browser, name, waits):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        for attempt, seconds in enumerate(waits, start=1):
            with page.expect_response(f"**/api/repo/octo/{name}") as result:
                if attempt == 1:
                    lookup(page, name)
                else:
                    page.locator("#retry").click()
            assert result.value.status == 503
            assert result.value.json()["retry_after_seconds"] == int(result.value.headers["retry-after"]) == seconds
            recovery(page, "secondary rate limit", "retry")
            expect(page.locator("#countdown")).to_have_text(f"{seconds // 60}:{seconds % 60:02}")
            advance(page, fake, seconds - 1)
            expect(page.locator("#retry")).to_be_disabled()
            expect(page.locator("#countdown")).to_have_text("0:01")
            advance(page, fake, 1)
            expect(page.locator("#retry")).to_be_enabled()
            assert fake.calls == {f"/repos/octo/{name}": attempt}


def test_primary_wait_uses_github_clock_and_manual_retry(browser):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        lookup(page, "clock-skew")
        expect(page.locator("#countdown")).to_have_text("10:00")
        advance(page, fake, 600)
        expect(page.locator("#retry")).to_be_enabled()
        expect(page.locator("#recovery-steps li")).to_have_text([
            "Pause other tools that share your GitHub quota.",
            "The wait has ended. Select Retry lookup once.",
        ])
        expect(page.locator("#api-details summary")).to_have_text("API details (original response)")
        expect(page.locator("#recovery-steps")).not_to_contain_text("countdown")
        expect(page.locator("#recovery-steps")).to_contain_text("Pause other tools")
        assert fake.calls.total() == 1
        lookup(page, "hello")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        assert fake.calls.total() == 6


@pytest.mark.parametrize("width,height", [(320, 720), (390, 844), (1366, 768)])
@pytest.mark.parametrize("name,seconds", [("quota", 120), ("retry", 75), ("outage-once", 45)])
def test_retry_keeps_its_target_when_the_countdown_expires(browser, width, height, name, seconds):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": width, "height": height})
        freeze_clock(page)
        lookup(page, name)
        retry = page.locator("#retry")
        ready = page.locator("#recovery .wait-ended")
        expect(page.locator("#countdown")).to_be_visible()
        expect(retry).to_be_disabled()
        retry.scroll_into_view_if_needed()
        before = retry.bounding_box()
        x = before["x"] + before["width"] / 2
        y = before["y"] + before["height"] / 2
        advance(page, fake, seconds - 1)
        expect(ready).to_be_hidden()
        page.mouse.click(x, y)
        assert fake.calls.total() == 1
        advance(page, fake, 1)
        expect(retry).to_be_enabled()
        if name == "outage-once":
            expect(ready).to_have_text("Service wait ended")
            expect(page.locator("#recovery-steps")).to_contain_text("When GitHub recovers, select Retry lookup")
            expect(page.locator("#recovery .retry-ready")).to_be_hidden()
        else:
            expect(ready).to_have_text("Ready to retry")
        expect(ready).to_be_visible()
        expect(page.locator("#countdown")).to_be_hidden()
        assert fake.calls.total() == 1
        after = retry.bounding_box()
        for axis in ("x", "y"):
            assert abs(after[axis] - before[axis]) <= 1
        # Deliberately use the old center. A locator would follow a moving button.
        with page.expect_response(f"**/api/repo/octo/{name}"):
            page.mouse.click(x, y)
        assert fake.calls[f"/repos/octo/{name}"] == 2
        expect(ready).to_be_hidden()


@pytest.mark.parametrize("width,height", [(320, 720), (390, 844), (1366, 768)])
def test_quota_setup_stays_below_manual_retry_and_clears_on_next_lookup(browser, width, height):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": width, "height": height})
        freeze_clock(page)
        with page.expect_response("**/api/auth/status") as refreshed:
            lookup(page, "quota")
        refreshed.value.finished()
        setup = page.locator("#recovery .quota-setup")
        retry = page.locator("#retry")
        expect(page.locator("#countdown")).to_be_in_viewport(ratio=1)
        expect(retry).to_be_in_viewport(ratio=1)
        expect_above(page, "#cooldown", "#retry")
        expect_above(page, "#retry", "#recovery .quota-setup")
        requests = []
        page.on("request", requests.append)
        before = retry.bounding_box()["y"]
        activate(setup.locator("summary"))
        expect(setup.locator("p").last).to_be_visible()
        assert abs(retry.bounding_box()["y"] - before) <= 1
        expect(retry).to_be_disabled()
        advance(page, fake, 120)
        expect(retry).to_be_enabled()
        expect(setup).to_have_js_property("open", True)
        assert abs(retry.bounding_box()["y"] - before) <= 1
        assert not requests and fake.calls.total() == 1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        lookup(page, "missing")
        expect(page.locator("#recovery-title")).to_have_text("Repository not found")
        expect(setup).to_have_count(0)


def test_reload_after_adding_token_during_anonymous_limit(browser):
    with restartable_dashboard(browser, "anonymous") as (page, old, restart):
        freeze_clock(page)
        lookup(page, "quota")
        recovery(page, "API rate limit", "You can retry without a token.")
        activate(page.locator("#recovery .quota-setup summary"))
        expect(page.locator("#recovery .quota-setup")).to_contain_text("then reload this page")
        expect(page.locator("#countdown")).to_be_visible()
        assert old.calls == {"/repos/octo/quota": 1}
        fresh = restart("valid")
        for control in ("#verify-token", "#repo-form button", "#retry"):
            expect(page.locator(control)).to_be_disabled()
        page.locator("#repo-input").press("Enter")
        assert not fresh.calls
        page.reload()
        expect(page.locator("#auth-status")).to_have_text("Token configured")
        assert not fresh.calls
        lookup(page, "quota")
        expect(page.locator("#repo-name")).to_have_text("octo/quota")
        assert fresh.calls["/repos/octo/quota"] == 1


def freeze_clock(page):
    # Noon UTC in January is 7 am in the browser's Toronto timezone.
    page.clock.install(time="2028-01-01T11:59:00Z")
    page.clock.pause_at("2028-01-01T12:00:00Z")


def advance(page, fake, seconds):
    # Advance both clocks. The server enforces the wait even after a reload.
    fake.elapsed += seconds
    page.clock.fast_forward(seconds * 1000)


def overlap_tabs(page, fake, monkeypatch):
    """Hold the mock GitHub request until the second tab joins the same lookup."""
    other = page.context.new_page()
    other.goto(page.url)
    fake.joined = threading.Event()

    class ObservedFuture(cache.Future):
        def result(self, timeout=None):
            fake.joined.set()
            return super().result(timeout)

    monkeypatch.setattr(cache, "Future", ObservedFuture)
    return page, other


def test_tabs_share_cold_summary_and_independent_details(browser, monkeypatch):
    with dashboard(browser) as (page, fake):
        tabs = overlap_tabs(page, fake, monkeypatch)
        for tab in tabs:
            lookup(tab, "analytics")
        for tab in tabs:
            expect(tab.locator("#merge-time")).to_have_text("2.5 days")
        assert fake.calls.total() == 5
        for key, field, expected, calls in (
            ("issues", "#close-time", "6 days", 7),
            ("releases", "#release-count", "4", 9),
        ):
            fake.joined.clear()
            for tab in tabs:
                tab.locator("#load-" + key).click()
            for tab in tabs:
                expect(tab.locator(field)).to_have_text(expected)
            assert fake.calls.total() == calls


def test_tabs_share_throttle_then_retry_manually(browser, monkeypatch):
    with dashboard(browser) as (page, fake):
        tabs = overlap_tabs(page, fake, monkeypatch)
        freeze_clock(page)
        for tab in tabs:
            lookup(tab, "retry")
        for tab in tabs:
            recovery(tab, "secondary rate limit", "retry")
            expect(tab.locator("#countdown")).to_have_text("1:15")
            expect(tab.locator("#retry")).to_be_disabled()
        assert fake.calls.total() == 1
        advance(page, fake, 75)
        expect(page.locator("#retry")).to_be_enabled()
        assert fake.calls.total() == 1
        page.locator("#retry").click()
        expect(page.locator("#repo-name")).to_have_text("octo/retry")
        assert fake.calls.total() == 6


def test_deadline_blocks_early_checks_then_allows_manual_retry(browser):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, "retry")
        countdown = page.locator("#countdown")
        expect(countdown).to_contain_text("1:15")
        expect(page.locator("#retry")).to_have_text("Retry lookup")
        expect(page.locator("#retry-time")).to_contain_text("7:01")
        expect(page.locator("#verify-token")).to_be_disabled()
        expect(page.get_by_role("button", name="Check pulse")).to_be_disabled()
        page.locator("#repo-input").press("Enter")
        advance(page, fake, 74)
        expect(countdown).to_contain_text("0:01")
        expect(page.locator("#retry")).to_be_disabled()
        advance(page, fake, 2)
        expect(page.locator("#retry")).to_be_enabled()
        expect(page.locator("#recovery-steps li").first).to_contain_text("Pause other tools")
        expect(page.locator("#recovery-steps")).to_contain_text("The wait has ended. Select Retry lookup once.")
        expect(page.locator("#recovery-steps")).not_to_contain_text("countdown")
        expect(page.locator("#recovery-steps")).to_contain_text("Pause other tools")
        assert fake.calls["/repos/octo/retry"] == 1
        page.locator("#retry").click()
        expect(page.locator("#repo-name")).to_have_text("octo/retry")
        assert fake.calls["/repos/octo/retry"] == 2
        expect(page.locator("#recovery")).to_be_hidden()


def test_verification_throttle_survives_edits_and_retries_only_verification(browser):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        fake.verification = 429
        verification_button(page).click()
        expect(page.locator("#countdown")).to_have_text("1:00")
        page.locator("#repo-input").fill("octo/hello")
        page.locator("#repo-input").press("Enter")
        expect(page.get_by_role("button", name="Check pulse")).to_be_disabled()
        expect(page.locator("#retry")).to_have_text("Retry verification")
        fake.verification = 200
        advance(page, fake, 61)
        expect(page.locator("#retry")).to_be_enabled()
        expect(page.locator("#recovery-steps")).to_contain_text("The wait has ended. Select Retry verification once.")
        expect(page.locator("#recovery-steps")).not_to_contain_text("countdown")
        assert fake.calls == {"/user": 1}
        page.locator("#retry").click()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        assert fake.calls == {"/user": 2}


def test_non_github_address_stays_local(browser):
    with dashboard(browser) as (page, fake):
        page.locator("#repo-input").fill("https://example.com/octo/hello")
        page.get_by_role("button", name="Check pulse").click()
        recovery(page, "repository address", "github.com")
        assert not fake.calls


def test_edit_during_primary_limit_keeps_deadline_and_uses_new_address(browser):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, "primary")
        expect(page.locator("#countdown")).to_be_visible()
        field = page.locator("#repo-input")
        field.fill("octo/hello")
        field.press("Enter")
        expect(page.locator("#retry")).to_be_hidden()
        expect(page.locator("#recovery")).to_contain_text("Check pulse")
        expect(page.get_by_role("button", name="Check pulse")).to_be_disabled()
        advance(page, fake, 121)
        expect(page.locator("#recovery-steps")).to_contain_text("Check pulse")
        expect(page.locator("#recovery-steps")).not_to_contain_text("countdown")
        expect(page.locator("#retry")).to_be_hidden()
        assert fake.calls == {"/repos/octo/primary": 1}
        field.press("Enter")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        expect(page.locator("#recovery")).to_be_hidden()


def test_verification_preserves_results_and_hides_identity(browser):
    with dashboard(browser, "valid") as (page, _):
        lookup(page, "hello")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        verification_button(page).click()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        expect(page.locator("#dashboard")).to_be_visible()
        page.locator("#repo-input").fill("octo/another")
        expect(page.locator("#dashboard")).to_be_hidden()


def test_local_disconnect(browser):
    with dashboard(browser) as (page, fake):
        page.route("**/api/repo/**", lambda route: route.abort())
        lookup(page, "hello")
        recovery(page, "Repo Pulse", "make run")
        assert not fake.calls


@pytest.mark.parametrize("name, initial", [("fallback", 60), ("short-limit", 3)])
def test_repeated_secondary_limits_extend_the_wait_and_advise_stopping(browser, name, initial):
    with dashboard(browser, "valid") as (page, fake):
        page.set_viewport_size({"width": 375, "height": 720})
        freeze_clock(page)
        for attempt in range(4):
            with page.expect_response(f"**/api/repo/octo/{name}") as result:
                if attempt:
                    page.locator("#retry").click()
                else:
                    lookup(page, name)
            assert result.value.status == 503
            assert result.value.json()["attempts"] == attempt + 1
            assert result.value.json()["stop"] is (attempt == 3)
            assert fake.calls == {f"/repos/octo/{name}": attempt + 1}
            if attempt == 3:
                expect(page.locator("#recovery-steps")).to_contain_text("Stop")
                expect(page.locator("#recovery-steps")).to_contain_text("Check pulse once")
                expect(page.locator("#wait-label")).to_have_text("Wait remaining")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                expect(page.locator("#retry")).to_be_hidden()
                advance(page, fake, result.value.json()["retry_after_seconds"])
                expect(page.locator("#status")).to_contain_text("Check other GitHub traffic")
                expect(page.locator("#recovery-steps")).to_contain_text("Stop retrying")
                expect(page.locator("#retry")).to_be_hidden()
                assert fake.calls.total() == 4
                break
            seconds = initial * 2**attempt
            assert result.value.json()["retry_after_seconds"] == seconds
            expect(page.locator("#countdown")).to_be_visible()
            expect(page.locator("#countdown")).to_have_text(f"{seconds // 60}:{seconds % 60:02}")
            advance(page, fake, seconds - 1)
            expect(page.locator("#retry")).to_be_disabled()
            expect(page.locator("#countdown")).to_have_text("0:01")
            advance(page, fake, 1)
            expect(page.locator("#retry")).to_be_enabled()
            assert fake.calls.total() == attempt + 1


def test_repeated_verification_limits_stop_with_the_right_action(browser):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        fake.verification = 429
        for attempt, seconds in enumerate([60, 120, 240, 480]):
            (page.locator("#retry") if attempt else verification_button(page)).click()
            expect(page.locator("#countdown")).to_be_visible()
            if attempt == 3:
                expect(page.locator("#recovery-steps")).to_contain_text("Check authentication once")
                expect(page.locator("#retry")).to_be_hidden()
            advance(page, fake, seconds)
        assert fake.calls == {"/user": 4}
        fake.verification = 200
        verification_button(page).click()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        assert fake.calls == {"/user": 5}


@pytest.mark.parametrize("name", ["primary", "fallback"])
def test_reload_preserves_server_wait_across_actions_and_cached_success(browser, name):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        lookup(page, "hello")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        with page.expect_response(f"**/api/repo/octo/{name}") as initial:
            lookup(page, name)
        wait = initial.value.json()["retry_after_seconds"]
        expect(page.locator("#countdown")).to_be_visible()
        calls = fake.calls.copy()
        advance(page, fake, 10)
        page.reload()
        expect(page.locator("#auth-status")).to_have_text("Token configured")
        lookup(page, "hello")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        with page.expect_response("**/api/auth/verify") as verify:
            verification_button(page).click()
        assert verify.value.status == 503
        assert verify.value.json()["retry_after_seconds"] == wait - 10
        expect(page.locator("#retry")).to_have_text("Retry verification")
        expect(page.locator("#retry")).to_be_disabled()
        page.reload()
        with page.expect_response("**/api/repo/octo/other") as blocked:
            lookup(page, "other")
        assert blocked.value.status == 503
        assert blocked.value.headers["retry-after"] == str(wait - 10)
        expect(page.locator("#countdown")).to_be_visible()
        assert fake.calls == calls
        advance(page, fake, wait - 10)
        expect(page.locator("#retry")).to_be_enabled()
        assert fake.calls == calls
        page.locator("#retry").click()
        expect(page.locator("#repo-name")).to_have_text("octo/other")
        expect(page.locator("#recovery")).to_be_hidden()
        assert fake.calls.total() == calls.total() + 5
        if name == "fallback":
            lookup(page, name)
            expect(page.locator("#countdown")).to_have_text("1:00")


@pytest.mark.parametrize("primary_last", [True, False])
def test_overlapping_quota_preserves_stop_in_a_fresh_tab(browser, primary_last):
    with dashboard(browser, "valid") as (page, fake):
        held = page.context.new_page()
        held.goto(page.url)
        freeze_clock(page)
        for seconds in (3, 6, 12):
            lookup(page, "short-limit")
            expect(page.locator("#countdown")).to_have_text(f"0:{seconds:02}")
            advance(page, fake, seconds)
        fake.late_delay = 3
        delayed = "late-primary" if primary_last else "late-limit"
        with held.expect_response(f"**/api/repo/octo/{delayed}") as final:
            lookup(held, delayed)
            try:
                assert fake.late_started.wait(timeout=5)
                lookup(page, "short-limit" if primary_last else "long-primary")
                expect(page.locator("#countdown")).to_be_visible()
            finally:
                fake.release_late.set()
        assert final.value.json()["attempts"] == 4
        expect(held.locator("#recovery-steps")).to_contain_text("Stop retrying")
        # A tab that saw neither upstream response gets the same effective wait.
        fresh = page.context.new_page()
        fresh.goto(page.url)
        lookup(fresh, "hello")
        expect(fresh.locator("#recovery-steps")).to_contain_text("Stop retrying")
        expect(fresh.locator("#retry")).to_be_hidden()
        expect(fresh.locator("#verify-token")).to_be_disabled()
        expect(fresh.locator("#countdown")).to_have_text("1:40")
        assert fake.calls.total() == 5


def test_overlapping_limits_keep_the_full_later_wait_across_tabs(browser):
    with dashboard(browser, "valid") as (held, fake):
        first = held.context.new_page()
        third = held.context.new_page()
        for tab in (first, third):
            tab.goto(held.url)
        freeze_clock(held)
        fake.late_delay = 3
        lookup(held, "late-limit")
        try:
            assert fake.late_started.wait(timeout=5)
            lookup(first, "short-limit")
            expect(first.locator("#countdown")).to_have_text("0:03")
            advance(held, fake, 0.9)
        finally:
            fake.release_late.set()
        expect(held.locator("#countdown")).to_have_text("0:03")
        advance(held, fake, 2.11)
        expect(held.locator("#countdown")).to_have_text("0:01")
        with third.expect_response("**/api/repo/octo/hello") as blocked:
            lookup(third, "hello")
        assert blocked.value.status == 503
        assert blocked.value.json()["retry_after_seconds"] == 1
        assert blocked.value.json()["attempts"] == 1
        assert fake.calls.total() == 2
        expect(third.locator("#countdown")).to_have_text("0:01")
        advance(third, fake, 1)
        third.locator("#retry").click()
        expect(third.locator("#repo-name")).to_have_text("octo/hello")
        assert fake.calls.total() == 7


@contextmanager
def delayed_limit(page, fake):
    """Finish the abandoned request only after the replacement action starts."""
    lookup(page, "late-limit")
    try:
        assert fake.late_started.wait(timeout=5)
        yield
    finally:
        fake.release_late.set()


@pytest.mark.parametrize("section", ["issues", "releases"])
def test_late_stop_after_untimed_section_failure(browser, section):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, "details-throttled")
        load = page.locator(f"#load-{section}")
        for seconds in (75, 150, 300):
            load.click()
            expect(page.locator(f"#{section}-error #countdown")).to_be_visible()
            advance(page, fake, seconds)
        page.route(f"**/api/maintenance/**/{section}", lambda route: route.abort(), times=1)
        load.click()
        expect(page.locator(f"#{section}-error")).to_contain_text("Could not reach Repo Pulse")
        with delayed_limit(page, fake):
            page.locator("#repo-input").fill("octo/hello")
        expect(page.locator("#shared-limit")).to_contain_text("Stop retrying")
        expect(page.locator("#shared-countdown")).to_have_text("10:00")
        check = page.get_by_role("button", name="Check pulse")
        expect(check).to_be_disabled()
        expect(page.locator("#verify-token")).to_be_disabled()
        page.locator("#repo-input").press("Enter")
        advance(page, fake, 600)
        expect(check).to_be_enabled()
        assert not fake.calls["/repos/octo/hello"]


@pytest.mark.parametrize("move_focus", [False, True])
def test_keyboard_verification_completes_during_late_limit(browser, monkeypatch, move_focus):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        started, release = threading.Event(), threading.Event()
        upstream = type(fake).__call__

        def hold_verification(server, request):
            if request.url.path == "/user":
                started.set()
                assert release.wait(timeout=10)
            return upstream(server, request)

        monkeypatch.setattr(type(fake), "__call__", hold_verification)
        address = page.locator("#repo-input")
        try:
            with delayed_limit(page, fake):
                address.fill("octo/hello")
                activate(verification_button(page))
                assert started.wait(timeout=5)
                if move_focus:
                    address.focus()
            expect(page.locator("#shared-countdown")).to_have_text("0:30")
        finally:
            release.set()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        expect(page.locator("#verify-token")).to_be_disabled()
        expect(address if move_focus else page.locator("#status")).to_be_focused()
        assert fake.calls["/user"] == 1


@pytest.mark.parametrize("name", ["offline", "evidence-outage", "evidence-late-outage"])
def test_stop_overrides_retry_advice_during_other_failures(browser, name):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        for seconds in (3, 6, 12):
            lookup(page, "short-limit")
            expect(page.locator("#countdown")).to_have_text(f"0:{seconds:02}")
            advance(page, fake, seconds)
        fake.late_delay = 45
        try:
            with delayed_limit(page, fake):
                lookup(page, name)
                if name == "offline":
                    recovery(page, "connection", "internet")
                elif name == "evidence-late-outage":
                    assert fake.partial_started.wait(timeout=5)
                else:
                    expect(page.locator("#partial-countdown")).to_have_text("0:35")
            expect(page.locator("#shared-limit")).to_contain_text("Stop retrying")
        finally:
            fake.release_partial.set()
        if name == "offline":
            expect(page.locator("#recovery-steps")).to_contain_text("api.github.com")
            expect(page.locator("#recovery-steps")).not_to_contain_text(re.compile("retry", re.I))
            expect(page.locator("#retry")).to_be_hidden()
        else:
            expect(page.locator("#partial-countdown")).to_have_text("0:35")
            expect(page.locator("#pr-recovery #countdown")).to_have_text("0:35")
            expect(page.locator("#dashboard")).not_to_contain_text("Retry in")
            expect(page.locator("#pr-remedy")).to_contain_text("traffic")
        calls = fake.calls.copy()
        advance(page, fake, 35)
        expect(page.locator("#partial-countdown")).to_be_hidden()
        expect(page.locator("#shared-countdown")).to_have_text("0:10")
        expect(page.locator("#repo-form button")).to_be_disabled()
        advance(page, fake, 10)
        expect(page.locator("#repo-form button")).to_be_enabled()
        assert fake.calls == calls


@pytest.mark.parametrize("verified", [True, False])
def test_late_limit_only_offers_verification_retry_if_verification_failed(browser, verified):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        with delayed_limit(page, fake):
            page.locator("#repo-input").fill("octo/hello")
            fake.verification = 200 if verified else 403
            verification_button(page).click()
            if verified:
                expect(page.locator("#auth-status")).to_have_text("Token verified")
            else:
                expect(page.locator("#recovery-title")).to_contain_text("denied token verification")
        expect(page.locator("#countdown")).to_have_text("0:30")
        retry = page.locator("#retry")
        if verified:
            expect(retry).to_be_hidden()
            expect(page.locator("#recovery-steps")).to_contain_text("Check pulse")
        else:
            expect(retry).to_have_text("Retry verification")
            expect(retry).to_be_disabled()
        advance(page, fake, 30)
        assert fake.calls == {"/user": 1, "/repos/octo/late-limit": 1}
        if verified:
            expect(page.locator("#status")).not_to_contain_text("Retry verification")
            page.get_by_role("button", name="Check pulse").click()
            expect(page.locator("#repo-name")).to_have_text("octo/hello")
            assert fake.calls["/user"] == 1
        else:
            fake.verification = 200
            retry.click()
            expect(page.locator("#auth-status")).to_have_text("Token verified")
            assert fake.calls["/user"] == 2 and not fake.calls["/repos/octo/hello"]


@pytest.mark.parametrize("name, title, edit", [
    ("missing", "Repository not found", True),
    ("unavailable", "GitHub service error", True),
    ("unavailable", "GitHub service error", False),
])
def test_late_stop_preserves_new_error_and_blocks_retry_through_expiry(browser, name, title, edit):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        for seconds in (3, 6, 12):
            lookup(page, "short-limit")
            expect(page.locator("#countdown")).to_have_text(f"0:{seconds:02}")
            advance(page, fake, seconds)
        with page.expect_response("**/api/repo/octo/late-limit") as stopped:
            with delayed_limit(page, fake):
                lookup(page, name)
                expect(page.locator("#recovery-title")).to_have_text(title)
        assert stopped.value.json()["stop"] is True
        notice = page.locator("#shared-limit")
        expect(notice).to_be_visible()
        expect(notice).to_contain_text("Stop retrying")
        expect(notice).to_contain_text("other tools")
        expect(page.locator("#recovery-title")).to_have_text(title)
        expect(page.locator("#retry")).to_be_hidden()
        advance(page, fake, 10)
        if edit:
            page.locator("#repo-input").fill("octo/hello")
        else:
            expect(page.locator("#recovery-steps")).to_contain_text("GitHub Status")
            expect(page.locator("#recovery-steps")).not_to_contain_text(re.compile("retry", re.I))
        expect(notice).to_be_visible()
        expect(notice.locator("#shared-countdown")).to_have_text("0:20")
        check = page.get_by_role("button", name="Check pulse")
        expect(check).to_be_disabled()
        advance(page, fake, 20)
        expect(page.locator("#retry")).to_be_hidden()
        expect(page.locator("#status")).to_contain_text("traffic")
        expect(check).to_be_enabled()
        assert fake.calls.total() == 5
        if not edit:
            expect(page.locator("#recovery-title")).to_have_text(title)
            page.locator("#repo-input").fill("octo/hello")
        check.click()
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        expect(notice).to_be_hidden()


@pytest.mark.parametrize("quota_seconds", [30, 45])
@pytest.mark.parametrize("quota_first", [True, False])
def test_partial_and_quota_timers_keep_separate_deadlines(browser, quota_seconds, quota_first):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        fake.late_delay = quota_seconds
        quota = page.locator("#shared-countdown")
        try:
            with delayed_limit(page, fake):
                lookup(page, "evidence-late-outage" if quota_first else "evidence-outage")
                if quota_first:
                    # Hold the closed PR response once the final request is in flight.
                    assert fake.partial_started.wait(timeout=5)
                else:
                    expect(page.locator("#partial-countdown")).to_have_text("0:35")
            expect(quota).to_be_visible()
        finally:
            fake.release_partial.set()
        timers = [page.locator("#partial-countdown"), page.locator("#pr-recovery #countdown")]
        for timer in timers:
            expect(timer).to_be_visible()
            expect(timer).to_have_text("0:35")
        expect(quota).to_have_text(f"0:{quota_seconds}")
        advance(page, fake, min(quota_seconds, 35))
        if quota_seconds < 35:
            expect(page.locator("#shared-limit")).to_be_hidden()
            for timer in timers:
                expect(timer).to_have_text("0:05")
        else:
            for timer in timers:
                expect(timer).to_be_hidden()
            expect(quota).to_have_text("0:10")
        check = page.get_by_role("button", name="Check pulse")
        expect(check).to_be_disabled()
        advance(page, fake, abs(quota_seconds - 35))
        expect(check).to_be_enabled()
        expect(quota).to_be_hidden()
        assert fake.calls.total() == 6
        check.click()
        expect(page.locator("#closed-metrics")).to_be_visible()
        assert fake.calls.total() == 11


def test_anonymous_refresh_retires_token_repair_but_keeps_late_limit(browser):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        with delayed_limit(page, fake):
            lookup(page, "analytics")
            expect(page.locator("#dashboard")).to_be_visible()
            fake.verification = 401
            verification_button(page).click()
            expect(page.locator("#recovery-steps")).to_contain_text("Replace GITHUB_TOKEN")
            delayed = []
            page.route("**/api/auth/status", lambda route: delayed.append(route))
            with page.expect_request("**/api/auth/status"):
                page.locator("#load-issues").click()
        expect(page.locator("#countdown")).to_have_text("0:30")
        delayed[0].fulfill(json={"status": "anonymous"})
        expect(page.locator("#auth-status")).to_have_text("Anonymous")
        expect(page.locator("#recovery-steps")).not_to_contain_text("Replace GITHUB_TOKEN")
        expect(page.locator("#countdown")).to_be_visible()
        expect(page.locator("#verify-token")).to_be_disabled()
        advance(page, fake, 30)
        expect(page.locator("#verify-token")).to_be_enabled()


def test_late_limit_preserves_current_token_repair(browser):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        lookup(page, "late-limit")
        try:
            assert fake.late_started.wait(timeout=5)
            lookup(page, "token")
            recovery(page, "GitHub token", "GitHub rejected")
        finally:
            fake.release_late.set()
        expect(page.locator("#countdown")).to_have_text("0:30")
        expect(page.locator("#wait-label")).to_contain_text("GitHub rate limit")
        expect(page.locator("#verify-token")).to_be_disabled()
        expect(page.locator("#recovery .token-handoff")).to_be_visible()
        page.locator("#recovery .token-setup summary").click()
        for seconds in (0, 30):
            if seconds:
                advance(page, fake, seconds)
            recovery(page, "GitHub token", "restart with make run")
            expect(page.get_by_role("link", name="Manage tokens")).to_be_visible()
            expect(page.get_by_role("link", name="Token setup guide")).to_be_visible()
            expect(page.locator("#recovery-detail")).to_contain_text("GitHub rejected")
            expect(page.locator("#auth-status")).to_have_text("Last check failed")
        expect(page.locator("#status")).not_to_contain_text("Check pulse")
        expect(page.locator("#verify-token")).to_be_enabled()
        assert fake.calls.total() == 2


def test_late_limit_keeps_new_cards_and_blocks_fresh_queries(browser):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        with page.expect_request("**/api/repo/octo/late-limit"):
            lookup(page, "late-limit")
        try:
            assert fake.late_started.wait(timeout=5)
            lookup(page, "hello")
            expect(page.locator("#repo-name")).to_have_text("octo/hello")
        finally:
            fake.release_late.set()
        expect(page.locator("#countdown")).to_be_visible()
        expect(page.locator("#countdown")).to_have_text("0:30")
        expect(page.locator("#dashboard")).to_be_visible()
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        expect(page.locator("#verify-token")).to_be_disabled()
        page.locator("#repo-input").fill("octo/other")
        page.locator("#repo-input").press("Enter")
        expect(page.get_by_role("button", name="Check pulse")).to_be_disabled()
        advance(page, fake, 30)
        expect(page.get_by_role("button", name="Check pulse")).to_be_enabled()
        assert fake.calls.total() == 6
        page.locator("#repo-input").press("Enter")
        expect(page.locator("#repo-name")).to_have_text("octo/other")
        assert fake.calls["/repos/octo/other"] == 1


@pytest.mark.parametrize("name, guidance", [
    ("no-reset", "No reliable reset time"),
    ("bad-reset", "No reliable reset time"),
    ("past-reset", "passed|past|elapsed|expired"),
    ("delay-only", "Wait until the countdown ends, then retry"),
])
def test_primary_limit_with_no_usable_future_reset(browser, name, guidance):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        lookup(page, name)
        recovery(page, "API rate limit", guidance)
        if name == "delay-only":
            expect(page.locator("#countdown")).to_have_text("0:07")
            expect(page.locator("#retry")).to_be_disabled()
            advance(page, fake, 7)
        else:
            expect(page.locator("#countdown")).to_be_hidden()
            expect(page.locator("#recovery-steps")).to_contain_text("at least one minute")
            expect(page.locator("#recovery-steps li").last).to_contain_text(
                "Wait at least one minute before selecting Retry lookup."
            )
            expect(page.locator("#recovery-detail")).to_contain_text("at least one minute")
        expect(page.locator("#retry")).to_be_enabled()
        assert fake.calls == {f"/repos/octo/{name}": 1}


def test_populated_address_offers_search_before_submission(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 760})
        lookup(page, "hello")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        field = page.locator("#repo-input")
        search = page.get_by_role("link", name="Find a repository on GitHub")
        expect(search).to_be_hidden()
        field.click()
        expect(search).to_be_in_viewport(ratio=1)
        expect(search).to_have_attribute("target", "_blank")
        expect(search).to_have_attribute("rel", re.compile(r"\bnoreferrer\b"))
        expect(search).to_have_attribute("href", "https://github.com/search?type=repositories")
        field.press("Tab")
        expect(page.locator("#repo-form button")).to_be_focused()
        page.keyboard.press("Tab")
        expect(search).to_be_focused()
        expect(field).to_have_value("octo/hello")
        expect(page.locator("#repo-name")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        field.fill("")
        expect(search).to_be_hidden()
        assert fake.calls.total() == 5


def test_description_offers_private_search_and_explicit_url_lookup(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 760})
        field = page.locator("#repo-input")
        hint = page.locator("#repo-format")
        search = page.get_by_role("link", name="Find a repository on GitHub")
        expect(hint).to_be_hidden()
        expect(search).to_be_hidden()
        field.fill("country list")
        expect(hint).to_contain_text("owner/repo")
        field.press("Enter")
        recovery(page, "repository address", "Search GitHub")
        expect(search).to_be_in_viewport(ratio=1)
        expect(search).to_have_attribute("target", "_blank")
        expect(search).to_have_attribute("rel", re.compile(r"\bnoreferrer\b"))
        destination = "https://github.com/search?type=repositories"
        expect(search).to_have_attribute("href", destination)
        with page.context.expect_event("request", predicate=lambda r: r.url.startswith("https://github.com/")) as opened:
            search.press("Enter")
        assert opened.value.url == destination
        assert "referer" not in opened.value.headers
        expect(field).to_have_value("country list")
        page.locator("#edit-repo").click()
        expect(search).to_have_count(1)
        expect(page.locator("#find-repo")).to_be_visible()
        page.keyboard.insert_text("https://github.com/octo/hello")
        expect(page.locator("#find-repo")).to_be_hidden()
        expect(search).to_have_count(1)
        expect(hint.locator("a")).to_be_visible()
        expect(hint).to_be_visible()
        assert not fake.calls
        field.press("Enter")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        expect(hint).to_be_hidden()
        assert fake.calls.total() == 5
        field.click()
        expect(hint).to_be_visible()
        expect(page.locator("#repo-name")).to_be_visible()


@pytest.mark.parametrize("address", [
    "octo/" + "r" * 256, "octo/..", "../user", "octo/%2e%2e", "octo/a b", "https://github.com/octo//name",
    "https://localhost/octo/name", "https://github.com.evil.example/octo/name",
])
def test_invalid_repository_stays_local_until_corrected(browser, address):
    with dashboard(browser) as (page, fake):
        page.locator("#repo-input").fill(address)
        page.get_by_role("button", name="Check pulse").click()
        recovery(page, "repository address", "owner/repo")
        assert not fake.calls
        page.locator("#edit-repo").click()
        page.keyboard.insert_text("https://github.com/octo-team/.github.git/tree/main?ref=1#top")
        page.keyboard.press("Enter")
        expect(page.locator("#repo-name")).to_have_text("octo-team/.github")
        assert fake.calls.total() == 5


@pytest.mark.parametrize("name", [
    "null-stars", "null-issues", "invalid-date", "invalid-link", "bad-text", "mismatched-link", "bad-integer",
])
def test_bad_metadata_needs_fresh_data_not_a_server_restart(browser, name):
    with dashboard(browser) as (page, fake):
        lookup(page, name)
        recovery(page, "Unexpected response", "GitHub Status")
        expect(page.locator("#github-status")).to_be_visible()
        expect(page.locator("#recovery-steps")).not_to_contain_text("make run")
        assert fake.calls.total() == 1
        page.locator("#retry").click()
        expect(page.locator("#repo-name")).to_have_text("octo/" + name)
        expect(page.locator("#status[role=status]")).to_contain_text(f"Loaded octo/{name}")
        expect(page.locator("#recovery")).to_be_hidden()
        assert fake.calls.total() == 6


def test_display_error_is_distinct_from_disconnect(browser):
    with dashboard(browser) as (page, fake):
        page.route("**/api/repo/**", lambda route: route.fulfill(json={"repo": {}}), times=1)
        lookup(page, "hello")
        recovery(page, "Could not display", "Reload")
        expect(page.locator("#recovery-steps")).not_to_contain_text("make run")
        assert not fake.calls
        page.locator("#retry").click()
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        assert fake.calls.total() == 5


def test_server_rejects_invalid_repository_before_github(browser):
    with dashboard(browser) as (page, fake):
        # Exercise the server boundary even though the form rejects spaces locally.
        page.route(
            "**/api/repo/**",
            lambda route: route.continue_(url=page.url + "api/repo/octo/invalid%20name"),
            times=1,
        )
        with page.expect_response("**/api/repo/**") as result:
            lookup(page, "hello")
        assert result.value.status == 400 and result.value.json()["code"] == "invalid_repository"
        recovery(page, "repository address", "owner/repo")
        assert not fake.calls
        page.locator("#edit-repo").click()
        page.keyboard.insert_text("octo/hello")
        page.keyboard.press("Enter")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        assert fake.calls.total() == 5


@pytest.mark.parametrize("name, title, remedy", [
    ("connect-timeout", "Connection timed out", "VPN or firewall"),
    ("timeout", "Request timed out", "GitHub Status"),
    ("sso", "single sign-on", "Configure SSO"),
    ("permission-hint", "permissions", "read access to Contents"),
])
def test_recover_after_connection_or_access_failure(browser, name, title, remedy):
    with dashboard(browser, "valid") as (page, fake):
        page.set_viewport_size({"width": 375, "height": 720})
        lookup(page, name)
        recovery(page, title, remedy)
        if name in ("connect-timeout", "timeout"):
            expect(page.locator("#github-status")).to_be_visible()
        else:
            expect(page.locator("#token-settings")).to_be_visible()
        assert "hidden-" not in page.content()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator("#retry").click()
        expect(page.locator("#repo-name")).to_have_text(f"octo/{name}")
        expect(page.locator("#recovery")).to_be_hidden()
        assert fake.calls[f"/repos/octo/{name}"] == 2


@pytest.mark.parametrize("operation, path, occurrence", [
    ("summary", "/repos/octo/analytics", 1),
    ("verify", "/user", 1),
    ("issues", "/repos/octo/analytics/issues", 1),
    ("closed", "/repos/octo/analytics/pulls", 2),
])
@pytest.mark.parametrize("failure, title, remedy", [
    ("certificate", "Check certificate trust", "clock"),
    ("restricted", "Access restricted for legal reasons", "administrator"),
    ("gzip", "Unexpected.*response", "GitHub Status"),
    ("idna", "Unexpected.*response", "GitHub Status"),
])
def test_upstream_recovery(browser, operation, path, occurrence, failure, title, remedy):
    with dashboard(browser, "valid") as (page, fake):
        fake.failures[path, occurrence] = failure
        if operation == "verify":
            verification_button(page).click()
        else:
            lookup(page, "analytics")

        if operation == "closed" and failure == "certificate":
            expect(page.locator("#partial-summary")).to_be_visible()
            expect(page.locator("#pr-recovery")).to_contain_text("clock")
            expect(page.locator("#pr-recovery")).to_contain_text("Check pulse")
            expect(page.locator("#closed-metrics")).to_be_hidden()
            assert fake.calls.total() == 5
            page.get_by_role("button", name="Check pulse").click()
            expect(page.locator("#closed-metrics")).to_be_visible()
            expect(page.locator("#partial-summary")).to_be_hidden()
            assert fake.calls.total() == 10
            return

        if operation == "issues":
            retry = page.locator("#load-issues")
            retry.click()
            panel = page.locator("#issues-error")
            expect(panel.locator("strong")).to_have_text(re.compile(title))
            expect(panel.locator("ol")).to_contain_text(remedy)
            expect(page.locator("#closed-metrics")).to_be_visible()
        else:
            recovery(page, title, remedy)
            retry = page.locator("#retry")
        assert fake.calls[path] == occurrence
        assert "hidden-" not in page.content()
        if failure == "restricted":
            expect(retry).to_be_hidden()
            return
        retry.click()
        if operation == "verify":
            expect(page.locator("#auth-status")).to_have_text("Token verified")
        elif operation == "issues":
            expect(page.locator("#issues-details")).to_be_visible()
        else:
            expect(page.locator("#closed-metrics")).to_be_visible()


def test_metadata_disconnect_recovers_without_token_repair(browser):
    with dashboard(browser, "valid") as (page, fake):
        path = "/repos/octo/analytics"
        fake.failures[path, 1] = "disconnect"
        with page.expect_response("**/api/repo/octo/analytics") as failed:
            lookup(page, "analytics")
        assert failed.value.status == 502
        assert failed.value.json()["code"] == "github_connection"
        recovery(page, "Check your connection", r"api\.github\.com")
        expect(page.locator("#recovery-steps li").first).to_have_text(
            "Confirm your internet connection and network access to api.github.com."
        )
        expect(page.locator("#token-settings")).to_be_hidden()
        expect(page.locator("#dashboard")).to_be_hidden()
        assert fake.calls.total() == 1
        page.locator("#retry").click()
        expect(page.locator("#closed-metrics")).to_be_visible()
        expect(page.locator("#recovery")).to_be_hidden()
        assert fake.calls[path] == 2 and fake.calls["/user"] == 0


def test_possible_temporary_block_does_not_require_replacing_token(browser):
    with dashboard(browser, "denied") as (page, fake):
        verification_button(page).click()
        recovery(page, "denied", "may temporarily block")
        expect(page.locator("#recovery-steps")).not_to_contain_text("Replace")
        fake.verification = 200
        page.locator("#retry").click()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        assert fake.calls == {"/user": 2}


def test_renamed_repository_uses_verified_destination(browser):
    with dashboard(browser, "valid") as (page, fake):
        lookup(page, "renamed")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        expect(page.locator("#repo-link")).to_have_attribute("href", "https://github.com/octo/hello")
        readme = page.locator("#readme-link")
        expect(readme).to_be_visible()
        expect(readme).to_have_attribute("href", "https://github.com/octo/hello#readme")
        expect(readme).to_have_attribute("target", "_blank")
        assert {"noopener", "noreferrer"} <= set(readme.get_attribute("rel").split())
        assert fake.calls == {
            "/repos/octo/renamed": 1, "/repositories/42": 1,
            "/repositories/42/pulls": 2, "/repositories/42/releases/latest": 1,
            "/repositories/42/commits": 1,
        }


def test_open_and_filtered_work_links_use_the_verified_repository(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, "renamed-analytics")
        expect(page.locator("#repo-name")).to_have_text("octo/analytics")
        expect(page.locator("#issues-title")).to_have_text("Issues")
        expect(page.locator("#issues-link")).to_have_text("142 open")
        expect(page.locator("#issues-link")).to_have_accessible_name("View 142 open issues on GitHub")
        expect(page.locator("#issues-link #stat-issues")).to_have_text("142")
        expect(page.locator("#prs-link #pr-open-count")).to_have_text("24 open")
        expect(page.locator("#pr-inactivity-details")).to_have_js_property("open", False)
        activate(page.locator("#pr-inactivity-details > summary"))
        for selector, endpoint in [
            ("#issues-link", "issues"),
            ("#prs-link", "pulls"),
            ("#pr-closed-link", "pulls?q=is%3Apr+is%3Aclosed+sort%3Aupdated-desc"),
            ("#pr-idle-link", "pulls?q=is%3Apr+is%3Aopen+sort%3Aupdated-asc"),
        ]:
            link = page.locator(selector)
            expect(link).to_be_visible()
            expect(link).to_have_attribute("href", f"https://github.com/octo/analytics/{endpoint}")
            expect(link).to_have_attribute("target", "_blank")
            assert {"noopener", "noreferrer"} <= set(link.get_attribute("rel").split())
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert fake.calls.total() == 6
        lookup(page, "evidence-disabled")
        expect(page.locator("#repo-name")).to_have_text("octo/evidence-disabled")
        for selector in ("#prs-link", "#pr-closed-link", "#pr-idle-link"):
            expect(page.locator(selector)).to_be_hidden()
        expect(page.locator("#issues-link")).to_have_attribute("href", "https://github.com/octo/evidence-disabled/issues")
        expect(page.locator("#issues-link")).to_have_text("View issues")
        assert fake.calls.total() == 9


@pytest.mark.parametrize("name", ["redirect-private", "redirect-loop", "redirect-offsite"])
def test_private_or_invalid_redirect_keeps_dashboard_empty(browser, name):
    with dashboard(browser, "valid") as (page, fake):
        lookup(page, name)
        expect(page.locator("#recovery")).to_be_visible()
        expect(page.locator("#dashboard")).to_be_hidden()
        if name == "redirect-private":
            recovery(page, "repository not found", "public")
            assert fake.calls == {"/repos/octo/redirect-private": 1, "/repos/octo/private": 1}
        else:
            expect(page.locator("#recovery-steps")).to_contain_text("URL")
            assert fake.calls == {f"/repos/octo/{name}": 1}


def test_landing_example_only_populates_the_form(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        expect(page.locator("#auth-status")).to_be_hidden()
        example = page.locator("#try-example")
        expect(example).to_be_in_viewport(ratio=1)
        example.press("Enter")
        address = page.locator("#repo-input")
        expect(address).to_have_value("psf/requests")
        expect(address).to_be_focused()
        expect(page.locator("#dashboard")).to_be_hidden()
        assert not fake.calls
        address.press("Enter")
        expect(page.locator("#repo-name")).to_have_text("psf/requests")
        expect(example).to_be_hidden()
        assert fake.calls.total() == 5


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1200, 390])
def test_check_pulse_keeps_contrast_and_keyboard_focus_after_invalid_input(browser, scheme, width):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": width, "height": 760})
        page.emulate_media(color_scheme=scheme)
        field = page.locator("#repo-input")
        field.fill("missing-owner")
        field.press("Enter")
        expect(page.locator("#edit-repo")).to_be_visible()
        field.press("Tab")
        button = page.locator("#repo-form button")
        expect(button).to_be_focused()
        expect(button).to_have_css("outline-style", "solid")

        def contrast():
            # Canvas resolves color-mix and rgb to the same sRGB representation.
            return button.evaluate("""el => {
                const style = getComputedStyle(el);
                const ctx = document.createElement("canvas").getContext("2d");
                function luminance(color) {
                    ctx.fillStyle = color;
                    ctx.fillRect(0, 0, 1, 1);
                    const [r, g, b] = Array.from(ctx.getImageData(0, 0, 1, 1).data, v => {
                        const x = v / 255;
                        return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
                    });
                    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
                }
                return (luminance(style.color) + 0.05) / (luminance(style.backgroundColor) + 0.05);
            }""")

        rest = contrast()
        button.hover()
        hover = contrast()
        page.mouse.down()
        pressed = contrast()
        page.mouse.move(0, 0)
        page.mouse.up()
        assert pressed > hover > rest >= 4.5
        assert contrast() == rest
        assert not fake.calls


@pytest.mark.parametrize("width, height", [(1200, 760), (390, 760), (320, 568)])
def test_repeat_check_stays_by_verified_name_with_connection_open(browser, width, height):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": width, "height": height})
        lookup(page, "renamed-analytics")
        check = page.locator("#summary-check")
        stamp = page.locator("#summary-fetched")
        expect(page.locator("#repo-name")).to_have_text("octo/analytics")
        expect(check).to_have_text("Checked")
        expect_above(page, "#repo-name", "#summary-check")
        original = stamp.inner_text()
        assert fake.calls.total() == 6
        page.locator("#repo-form button").click()
        expect(check).to_have_text("Checked again")
        expect(page.locator("#status[role=status]")).to_contain_text("Loaded octo/analytics again")
        page.locator("#connection > summary").click()
        for selector in ("#auth-status", "#repo-name", "#summary-check", "#summary-fetched"):
            expect(page.locator(selector)).to_be_in_viewport(ratio=1)
        expect(check).to_have_text("Checked again")
        expect(stamp).to_have_text(original)
        assert fake.calls.total() == 6
        # A different address can refer to the same verified repository.
        page.locator("#repo-input").fill("octo/analytics")
        expect(check).to_be_hidden()
        page.locator("#repo-input").press("Enter")
        expect(check).to_have_text("Checked again")
        expect(check).to_be_visible()
        lookup(page, "hello")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        expect(check).to_have_text("Checked")


@pytest.mark.parametrize("width, scheme", [(1200, "light"), (390, "dark"), (320, "light")])
def test_dashboard_keeps_actions_in_their_rows_and_connection_clear_of_search(browser, width, scheme):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": width, "height": 800})
        page.emulate_media(color_scheme=scheme)
        lookup(page, "analytics")
        expect(page.locator("#repo-name")).to_have_text("octo/analytics")
        calls = fake.calls.copy()

        connection = page.locator("#connection > summary")
        connection.press("Enter")
        expect(page.locator("#verify-token")).to_be_visible()
        auth = page.locator(".auth").bounding_box()
        assert auth["y"] + auth["height"] <= page.locator("#repo-form").bounding_box()["y"]
        connection.press("Enter")
        expect(page.locator("#verify-token")).to_be_hidden()

        expect_above(page, "#releases-panel", "#issues-panel")
        expect_above(page, "#issues-panel", "#pull-requests")
        expect_above(page, "#pull-requests", "#development")
        for section, metric in (("releases", "#release-summary"), ("issues", "#issue-count")):
            row = page.locator(f"#{section}-panel").bounding_box()
            value = page.locator(metric).bounding_box()
            action = page.locator(f"#load-{section}").bounding_box()
            assert value["x"] + value["width"] <= action["x"]
            assert row["y"] <= action["y"]
            assert action["y"] + action["height"] <= row["y"] + row["height"]
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert fake.calls == calls


@pytest.mark.parametrize("width, height", [(1366, 768), (390, 844)])
def test_first_screen_pairs_maintenance_actions_with_merge_evidence(browser, width, height):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": width, "height": height})
        lookup(page, "evidence-bots")
        expect(page.locator("#repo-name")).to_have_text("octo/evidence-bots")
        expect(page.locator("#pulse-banner")).to_contain_text("Push activity")
        expect(page.locator("#pulse-banner")).to_contain_text("default branch")
        expect(page.locator("#status[role=status]")).to_contain_text("Push activity is active")
        for selector in ("#load-issues", "#load-releases", "#pr-open-count", "#pr-latest",
                         "#pr-all-median", "#pr-user-median"):
            expect(page.locator(selector)).to_be_in_viewport(ratio=1)
        expect(page.locator("#load-issues")).to_have_accessible_name("Show issue closure times")
        expect(page.locator("#load-releases")).to_have_accessible_name("Show release frequency")
        expect(page.locator("#pr-observation")).to_be_visible()
        expect(page.locator("#pr-observation")).to_contain_text(re.compile("bots.*40 of 50", re.I))
        expect(page.locator("#prs-link")).to_have_attribute("href", "https://github.com/octo/evidence-bots/pulls")
        expect(page.locator("#repo-link")).to_be_visible()
        expect(page.locator('a[href="https://github.com/octo/evidence-bots"]')).to_have_count(1)
        expect(page.locator("#stat-license")).to_have_text("Unconfirmed")
        expect(page.locator("#commit-chart")).to_be_hidden()
        methods = page.locator("#repo-details")
        heading = methods.locator("summary")
        expect(heading).to_have_text("How these metrics are calculated")
        expect(methods).to_have_js_property("open", False)
        expect(methods.get_by_text("Push activity reflects")).to_be_hidden()
        heading.press("Enter")
        expect(methods).to_have_js_property("open", True)
        expect(methods.get_by_text("Push activity reflects")).to_be_visible()
        expect(methods).to_contain_text("up to 100 closed items, most recently updated first")
        expect(methods).to_contain_text("excludes pull requests")
        expect(page.locator("#dashboard")).not_to_contain_text(re.compile(r"\b(stars|forks|watchers)\b", re.I))
        assert fake.calls.total() == 5
        lookup(page, "analytics")
        expect(page.locator("#repo-name")).to_have_text("octo/analytics")
        expect(page.locator("#license-link")).to_have_count(0)
        expect(page.locator("#stat-license")).to_have_text("MIT")
        expect(page.locator("#readme-link")).to_be_hidden()
        expect(page.locator("#pr-observation")).to_be_hidden()
        expect(page.locator("#repo-details")).to_have_js_property("open", False)
        assert fake.calls.total() == 10


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_chart_bars_use_visible_system_foreground_in_forced_colors(browser, scheme):
    with dashboard(browser) as (page, _):
        page.emulate_media(forced_colors="active", color_scheme=scheme)
        lookup(page, "analytics")
        page.locator("#development > summary").click()
        expect(page.locator("#commit-chart")).to_be_visible()
        foreground = page.locator("body").evaluate("el => getComputedStyle(el).color")
        expect(page.locator("body")).not_to_have_css("background-color", foreground)
        for bar in [page.locator("#bars .bar").first, page.locator("#share-bar")]:
            expect(bar).to_be_visible()
            expect(bar).to_have_css("background-color", foreground)
        expect(page.locator("#share-track")).not_to_have_css("background-color", foreground)


def test_maintenance_analytics_on_mobile(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, "analytics")
        expect(page.locator("#dashboard")).to_be_visible()
        expect(page.locator("#stat-commits")).to_have_text("80")
        expect(page.locator("#active-days")).to_have_text("21 active days")
        page.locator("#development > summary").click()
        expect(page.locator("#commit-chart")).to_be_visible()
        bars = page.locator("#commit-chart .bar")
        expect(bars).to_have_count(30)
        expect(bars.first).to_have_attribute("title", re.compile("2 commits"))
        expect(bars.last).to_have_attribute("title", re.compile("3 commits"))
        expect(page.locator("#stat-release")).to_have_text("v2.8.4")
        expect(page.locator("#release-age")).to_contain_text("12 days ago")
        expect(page.locator("#author-count")).to_have_text("5 linked authors")
        expect(page.locator("#author-basis")).to_contain_text("64 of 80 commits linked to users")
        expect(page.locator("#author-share")).to_have_text("50%")
        expect(page.locator("#author-detail")).to_contain_text("32 of 64 linked commits")
        expect(page.locator("#author-exclusions")).to_contain_text("8 bot")
        expect(page.locator("#author-exclusions")).to_contain_text("8 unlinked")
        expect(page.locator("#pr-inactivity")).to_have_text("47 days")
        expect(page.locator("#pr-sample")).to_contain_text("50 most recently updated closed PRs")
        expect(page.locator("#pr-merged")).to_have_text("42")
        expect(page.locator("#pr-unmerged")).to_have_text("8")
        expect(page.locator("#merge-time")).to_have_text("2.5 days")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert fake.calls.total() == 5


def test_unconfirmed_license_and_single_commit_are_explained_without_a_share_bar(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "evidence-single-commit")
        expect(page.locator("#stat-license")).to_have_text("Unconfirmed")
        expect(page.locator("#repo-link")).to_be_visible()
        expect(page.locator("#repo-link")).to_have_attribute("href", "https://github.com/octo/evidence-single-commit")
        expect(page.locator('a[href="https://github.com/octo/evidence-single-commit"]')).to_have_count(1)
        expect(page.locator("#dashboard")).not_to_contain_text("NOASSERTION")
        page.locator("#development > summary").click()
        expect(page.locator("#author-detail")).to_be_visible()
        expect(page.locator("#author-detail")).to_have_text("1 linked commit")
        expect(page.locator("#author-share")).to_be_hidden()
        expect(page.locator("#share-track")).to_be_hidden()
        assert fake.calls.total() == 5


def test_historical_merges_have_visible_dates_and_open_work_before_methods(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 390, "height": 844})
        lookup(page, "evidence-history")
        expect(page.locator("#pr-open-count")).to_have_text("1 open")
        expect(page.locator("#pr-latest")).to_have_text("Latest sampled merge 2020-02-11")
        expect(page.locator("#pr-years")).to_be_visible()
        expect(page.locator("#pr-years")).to_contain_text("2013–2020")
        expect_above(page, "#pr-open-count", "#pr-latest")
        expect_above(page, "#pr-latest", "#pr-all-median")
        table = page.get_by_role("table", name="Closed PR summary")
        expect(table.get_by_role("columnheader")).to_have_count(0)
        expect(table.get_by_role("rowheader")).to_have_text(["Merged", "Median time to merge 2013–2020"])
        expect(table.get_by_role("cell")).to_have_text(["3 of 50 (6%)", "6.2 hours"])
        expect(page.locator("#pr-all-median")).to_be_in_viewport(ratio=1)
        expect(page.locator("#pr-author-note")).to_be_hidden()
        expect(page.locator("#pr-author-counts")).to_be_hidden()
        expect(page.locator("#merge-note")).to_be_visible()
        expect(page.locator("#merge-note")).to_contain_text("First review")
        expect(page.locator("#pr-methods")).to_have_js_property("open", False)
        expect(page.locator("#pr-inactivity")).to_be_hidden()
        expect(page.locator("#inactivity-note")).to_be_hidden()
        activate(page.locator("#pr-inactivity-details > summary"))
        expect_above(page, "#pr-inactivity", "#pr-methods > summary")
        expect_above(page, "#inactivity-note", "#pr-methods > summary")
        expect(page.locator("#inactivity-note")).to_contain_text("draft")
        summary = page.locator("#pr-summary").inner_text()
        assert summary.count("Partial sample") == 1
        assert summary.count("3 of 50") == 1 and "3 sampled merges" not in summary
        assert "0 bot PRs" not in summary and "0 PRs with unknown author type" not in summary
        page.locator("#pr-methods > summary").press("Enter")
        expect(page.locator("#pr-author-counts")).to_be_visible()
        expect(page.locator("#pr-author-counts")).to_contain_text(re.compile("All 50.*user accounts.*automation"))
        expect(page.locator("#pr-author-counts")).to_contain_text("maintainers")
        expect(page.locator("#pr-author-counts")).to_contain_text("Outside contributors’ merge rate could be higher or lower")
        expect(page.locator("#merge-range")).to_be_visible()
        expect(page.locator("#merge-range")).to_contain_text("2013-03-12 to 2020-02-11")
        assert fake.calls.total() == 5


def test_minority_bot_prs_can_account_for_most_merges(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "evidence-minority")
        expect(page.locator("#pr-all-merged")).to_have_text("11 of 50 (22%)")
        expect(page.locator("#pr-user-merged")).to_have_text("4 of 39 (10%)")
        expect(page.locator("#pr-all-median")).to_have_text("1.8 days")
        expect(page.locator("#pr-user-median")).to_have_text("28.2 days")
        note = page.locator("#pr-author-note")
        expect(note).to_be_visible()
        expect(note).to_contain_text("Bots opened 11 of 50 PRs, including 7 of 11 that merged")
        expect(note).to_contain_text("user accounts can also run automation")
        expect(note).to_contain_text("maintainers")
        expect(note).to_contain_text("Outside contributors’ merge rate could be higher or lower")
        assert fake.calls.total() == 5


def test_pr_author_breakdown_compares_the_same_closed_sample(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "evidence-bots")
        table = page.get_by_role("table", name="Closed PRs by author type")
        expect(table).to_be_visible()
        expect(table.get_by_role("columnheader")).to_have_text(["Closed PRs", "All authors", "User accounts"])
        expect(table.get_by_role("rowheader")).to_have_text(["Merged", "Median time to merge"])
        expect(page.locator("#pr-all-merged")).to_have_text("43 of 50 (86%)")
        expect(page.locator("#pr-user-merged")).to_have_text("3 of 10 (30%)")
        expect(page.locator("#pr-all-median")).to_have_text("10 minutes")
        expect(page.locator("#pr-user-median")).to_have_text("20 days")
        expect(page.locator("#pr-author-counts")).to_have_text("40 bot PRs · 0 PRs with unknown author type")
        expect(page.locator("#pr-author-note")).to_contain_text("user accounts can also run automation")
        expect(page.locator("#merge-time")).to_have_text("10 minutes")
        expect(page.locator("#merge-rate")).to_have_text("86%")
        assert fake.calls.total() == 5


def test_pr_author_breakdown_marks_exclusions_and_limited_evidence_on_mobile(browser):
    with dashboard(browser) as (page, _):
        page.set_viewport_size({"width": 320, "height": 720})
        page.emulate_media(color_scheme="dark")
        lookup(page, "evidence-mixed-authors")
        expect(page.locator("#pr-all-merged")).to_have_text("3 of 4 (75%)")
        expect(page.locator("#pr-user-merged")).to_have_text("1 of 2 (50%)")
        expect(page.locator("#pr-all-median")).to_have_text("1 day")
        expect(page.locator("#pr-user-median")).to_have_text("Under a minute · Limited evidence")
        expect(page.locator("#pr-author-counts")).to_have_text(
            "Partial sample · 1 bot PR · 1 PR with unknown author type")
        expect(page.locator("#pr-author-note")).to_be_visible()
        expect(page.locator("#pr-author-note")).to_contain_text("unknown")
        expect(page.locator("#pr-author-note")).not_to_contain_text("that merged")
        expect(page.locator("#pr-excluded")).to_contain_text("Excluded 1 future-dated merge")
        expect(page.locator("#pr-excluded")).to_contain_text("Excluded 1 PR with a merge date before creation")
        assert page.locator("#pr-author-breakdown").evaluate("box => box.scrollWidth <= box.clientWidth")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_enlarged_phone_text_preserves_search_and_merge_context(browser):
    with dashboard(browser) as (page, _):
        page.set_viewport_size({"width": 320, "height": 720})
        page.evaluate("document.documentElement.style.fontSize = '200%'")
        lookup(page, "evidence-history")
        expect(page.locator("#repo-name")).to_have_text("octo/evidence-history")
        title = page.locator("h1").bounding_box()
        assert title["y"] + title["height"] <= page.locator("#connection > summary").bounding_box()["y"]
        assert page.locator("#repo-input").bounding_box()["width"] >= 200
        years = page.locator("#pr-years")
        expect(years).to_have_text("2013–2020")
        assert years.evaluate("el => el.scrollWidth <= el.clientWidth")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        lookup(page, "evidence-mixed-authors")
        table = page.get_by_role("table", name="Closed PRs by author type")
        expect(table.get_by_role("columnheader")).to_have_count(3)
        expect(table.get_by_role("cell")).to_have_count(4)
        assert table.evaluate("el => el.scrollWidth <= el.clientWidth")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_pr_author_breakdown_distinguishes_no_user_prs_from_no_user_merges(browser):
    with dashboard(browser) as (page, _):
        lookup(page, "evidence-only-bots")
        table = page.get_by_role("table", name="Closed PR summary")
        expect(table.get_by_role("cell")).to_have_text(["2 of 2 (100%)", "1 day"])
        expect(page.locator("#pr-user-merged")).to_be_hidden()
        expect(page.locator("#pr-user-median")).to_be_hidden()
        expect(page.locator("#pr-author-note")).to_be_visible()
        expect(page.locator("#pr-author-note")).to_contain_text("no user accounts")
        expect(page.locator("#pr-author-note")).not_to_contain_text("outside contributor")
        expect(page.locator("#pr-observation")).to_contain_text("Bots opened 2 of 2")
        lookup(page, "evidence-user-no-merges")
        expect(page.get_by_role("table", name="Closed PRs by author type")).to_be_visible()
        expect(page.locator("#pr-user-merged")).to_be_visible()
        expect(page.locator("#pr-user-merged")).to_have_text("0 of 1 (0%)")
        expect(page.locator("#pr-author-note")).to_contain_text("can’t predict an outside contributor’s chances")
        expect(page.locator("#pr-user-median")).to_have_text("No merges")
        expect(page.locator("#pr-all-median")).to_have_text("1 day · Limited evidence")


def test_pr_comparison_follows_group_membership_even_if_results_match(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, "evidence-equal-medians")
        comparison = page.get_by_role("table", name="Closed PRs by author type")
        expect(comparison.get_by_role("cell")).to_have_text(["3 of 3 (100%)", "2 of 2 (100%)", "1 day", "1 day"])
        expect(page.locator("#pr-author-note")).to_contain_text("unknown for 1 PR")
        expect(page.locator("#pr-author-note")).to_contain_text("can’t predict an outside contributor’s chances")
        lookup(page, "evidence-history")
        expect(page.get_by_role("table", name="Closed PR summary")).to_be_visible()
        expect(page.locator("#pr-user-median")).to_be_empty()
        expect(page.locator("#pr-author-note")).to_be_hidden()
        expect(comparison).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        lookup(page, "evidence-small")
        expect(page.locator("#pr-author-note")).to_contain_text("unknown for 50 PRs")
        expect(page.locator("#pr-author-note")).to_contain_text("no user accounts")
        expect(page.locator("#pr-all-median")).to_have_text("1 day · Limited evidence")
        expect(page.locator("#pr-user-median")).to_be_hidden()
        assert fake.calls.total() == 15


@pytest.mark.parametrize("name", ["empty", "evidence-filtered", "evidence-disabled", "evidence-disconnect"])
def test_pr_author_breakdown_disappears_without_a_usable_sample(browser, name):
    with dashboard(browser) as (page, fake):
        lookup(page, "analytics")
        comparison = page.locator("#pr-author-breakdown")
        expect(comparison).to_be_visible()
        expect(page.locator("#pr-user-merged")).to_have_text("31 of 38 (82%)")
        lookup(page, name)
        expect(page.locator("#repo-name")).to_have_text("octo/" + name)
        expect(page.locator("#dashboard")).to_be_visible()
        expect(comparison).to_be_hidden()
        before = fake.calls.total()
        lookup(page, "analytics")
        expect(comparison).to_be_visible()
        expect(page.locator("#pr-user-merged")).to_have_text("31 of 38 (82%)")
        assert fake.calls.total() == before


@pytest.mark.parametrize("invalid", [
    {"merged": 51}, {"closed_unmerged": 7}, {"median_merge_seconds": None},
    {"author_breakdown": {"user_prs": 1, "bot_prs": 49, "unknown_prs": 0, "user_merged": 2}},
    {"author_breakdown": {"user_prs": 45, "bot_prs": 3, "user_merged": 43}},
    {"author_breakdown": {"bot_prs": 9}},
    {"author_breakdown": {"user_merged": 29}},  # 9 unmerged user PRs exceed the total of 8.
    {"author_breakdown": {"user_median_merge_seconds": None}},
])
def test_inconsistent_merge_data_preserves_independent_metrics(browser, invalid):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, "analytics")
        comparison = page.locator("#pr-author-breakdown")
        expect(comparison).to_be_visible()

        def corrupt(route):
            body = route.fetch().json()
            sample = body["pull_requests"]
            if "author_breakdown" in invalid:
                sample["author_breakdown"].update(invalid["author_breakdown"])
            else:
                sample.update(invalid)
            route.fulfill(json=body)

        page.route("**/api/repo/octo/analytics", corrupt, times=1)
        lookup(page, "analytics")
        note = page.locator("#pr-comparison-unavailable")
        if "author_breakdown" in invalid:
            expect(note).to_be_visible()
            expect(note).to_contain_text("inconsistent")
            expect(page.locator("#merge-time")).to_have_text("2.5 days")
            expect(page.locator("#merge-rate")).to_have_text("84%")
        else:
            expect(page.locator("#pr-sample")).to_have_text("Closed PRs unavailable")
            expect(page.locator("#pr-excluded")).to_contain_text("inconsistent")
            expect(page.locator("#closed-metrics")).to_be_hidden()
            expect(page.locator("#merge-time")).to_have_text("Unavailable")
            expect(page.locator("#merge-basis")).to_be_empty()
            expect(page.locator("#merge-range")).to_be_empty()
            expect(note).to_be_hidden()
        expect(comparison).to_be_hidden()
        expect(page.locator("#pr-recovery")).to_be_hidden()
        expect(page.locator("#stat-prs")).to_have_text("24")
        expect(page.locator("#stat-issues")).to_have_text("142")
        page.locator("#development > summary").click()
        expect(page.locator("#commit-chart")).to_be_visible()
        expect(page.locator("#load-issues")).to_be_enabled()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        lookup(page, "analytics")
        expect(comparison).to_be_visible()
        expect(note).to_be_hidden()
        expect(page.locator("#pr-user-merged")).to_have_text("31 of 38 (82%)")
        expect(page.locator("#merge-rate")).to_have_text("84%")
        assert fake.calls.total() == 5


def test_partial_and_empty_analytics_replace_previous_results(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "analytics")
        page.locator("#development > summary").click()
        expect(page.locator("#commit-chart")).to_be_visible()
        lookup(page, "busy")
        expect(page.locator("#pulse-banner")).to_contain_text("At least 100 commits in 30 days (default branch)")
        expect(page.locator("#stat-commits")).to_have_text("100+")
        expect(page.locator("#active-days")).to_have_text("Partial sample")
        expect_suppressed_chart(page)
        expect(page.locator("#chart-note")).to_contain_text("100")
        expect(page.locator("#chart-note")).to_contain_text("at least 100 commits")
        expect(page.locator("#author-detail")).to_contain_text("40 of 80 linked commits")
        lookup(page, "empty")
        expect(page.locator("#pulse-banner")).not_to_contain_text("At least")
        expect(page.locator("#stat-commits")).to_have_text("0")
        expect_suppressed_chart(page)
        expect(page.locator("#chart-note")).to_contain_text("No commits")
        expect(page.locator("#release-age")).to_be_empty()
        expect(page.locator("#author-share")).to_have_text("Unavailable")
        expect(page.locator("#author-detail")).to_be_empty()
        expect(page.locator("#pr-inactivity")).to_have_text("No open PRs")
        expect(page.locator("#pr-sample")).to_have_text("No closed PRs")
        expect(page.locator("#merge-time")).to_have_text("No merges")
        assert fake.calls.total() == 15


@pytest.mark.parametrize("name, prs, reason", [
    ("evidence-next", "At least 2", "exact PR count"),
    ("evidence-conflict", "4", "totals disagree"),
])
def test_uncertain_open_counts_preserve_other_results(browser, name, prs, reason):
    with dashboard(browser) as (page, fake):
        lookup(page, name)
        expect(page.locator("#stat-prs")).to_have_text(prs)
        expect(page.locator("#stat-issues")).to_have_text("Unavailable")
        expect(page.locator("#counts-note")).to_contain_text(reason)
        expect(page.locator("#pr-inactivity")).to_contain_text("days")
        page.locator("#development > summary").click()
        expect(page.locator("#commit-chart")).to_be_visible()
        assert fake.calls.total() == 5
        lookup(page, "analytics")
        expect(page.locator("#stat-issues")).to_have_text("142")
        expect(page.locator("#counts-note")).not_to_be_visible()
        assert fake.calls.total() == 10


def test_methods_explain_open_issue_counts_without_extra_requests(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 760})
        methods = page.locator("#repo-details")
        explanation = methods.get_by_text("Open issues exclude pull requests")
        toggle = page.locator("#load-issues")
        rule = page.locator("#issues-details > #open-issue-rule")
        for name, count in [("analytics", "142"), ("evidence-disabled", "Unavailable"), ("empty", "3")]:
            lookup(page, name)
            expect(page.locator("#stat-issues")).to_have_text(count)
            requests = fake.calls.total()
            expect(explanation).to_be_hidden()
            methods.locator("summary").press("Enter")
            expect(explanation).to_be_visible()
            expect(explanation).to_contain_text("unavailable")
            expect(explanation).to_contain_text("combined total")
            assert fake.calls.total() == requests

            # The same definition moves above the sample, even with both panels open.
            toggle.press("Enter")
            expect(rule).to_have_text("Open issues exclude pull requests.", use_inner_text=True)
            expect(rule).to_be_in_viewport(ratio=1)
            expect_above(page, "#open-issue-rule", "#issue-sample")
            expect(explanation).to_have_count(0)
            if name == "empty":
                expect(page.locator("#issue-sample")).to_have_text("No closed issues")
            if name == "evidence-disabled":
                expect(page.locator("#counts-note")).to_contain_text("combined count")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            toggle.press("Enter")
            expect(explanation).to_be_visible()
            toggle.press("Enter")
            expect(rule).to_be_visible()
            assert fake.calls.total() == requests + 2


def test_failed_issue_details_keep_open_count_definition_available(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "details-limit")
        page.locator("#load-issues").click()
        expect(page.locator("#issues-error")).to_be_visible()
        page.locator("#repo-details > summary").click()
        expect(page.locator("#repo-details #open-issue-rule")).to_be_visible()
        assert fake.calls.total() == 7


def test_future_and_undated_activity_affect_all_indicators_consistently(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "evidence-future")
        expect(page.locator("#pulse-banner")).to_contain_text("UNKNOWN")
        expect(page.locator("#pulse-banner")).to_contain_text("in the future")
        expect(page.locator("#pulse-banner")).to_contain_text("commit count unavailable")
        expect(page.locator("#stat-commits")).to_have_text("Unavailable")
        expect(page.locator("#author-count")).to_have_text("Unavailable")
        expect(page.locator("#author-share")).to_have_text("Unavailable")
        expect(page.locator("#chart-note")).to_contain_text("Excluded 1 commit outside")
        expect_suppressed_chart(page)
        expect(page.locator("#pr-excluded")).to_contain_text("Excluded 1 future-dated merge")
        expect(page.locator("#pr-merged")).to_have_text("1")
        expect(page.locator("#pr-unmerged")).to_have_text("0")
        expect(page.locator("#merge-time")).to_have_text("1 day")
        expect(page.locator("#merge-range")).to_contain_text("2022-04-11")
        assert fake.calls.total() == 5
        lookup(page, "evidence-mixed")
        expect(page.locator("#pulse-banner")).to_contain_text("2 commits")
        expect(page.locator("#stat-commits")).to_have_text("2")
        expect(page.locator("#author-count")).to_have_text("1 linked author")
        page.locator("#development > summary").click()
        expect(page.locator("#share-track")).to_be_hidden()
        expect(page.locator("#author-share")).to_be_hidden()
        expect(page.locator("#author-detail")).to_have_text("One author made all 2 linked commits.")
        expect(page.locator("#chart-note")).to_contain_text("Excluded 2 commits outside")
        expect(page.locator("#chart-note")).to_contain_text("Included 1 commit without a date")
        expect_suppressed_chart(page)
        expect(page.locator("#pr-excluded")).not_to_be_visible()
        assert fake.calls.total() == 10
        lookup(page, "evidence-archived")
        expect(page.locator("#pulse-banner")).to_contain_text("ARCHIVED")
        assert fake.calls.total() == 15


@pytest.mark.parametrize("name, has_release", [("evidence-archived", True), ("evidence-archive-empty", False)])
def test_archive_leads_with_guidance_and_only_loads_details_on_demand(browser, name, has_release):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, name)
        overview = page.locator("#archive-overview")
        expect(overview).to_be_visible()
        expect(page.locator("#pulse-banner")).to_contain_text("Read-only")
        readme = overview.locator("#readme-link")
        expect(readme).to_be_in_viewport(ratio=1)
        expect(readme).to_have_attribute("href", f"https://github.com/octo/{name}#readme")
        expect(page.locator("#readme-link")).to_have_count(1)
        if has_release:
            expect(overview.locator("#stat-release")).to_be_visible()
            expect(overview.locator("#stat-release")).to_have_text("v2.8.4")
            expect(overview.locator("#release-date")).to_be_visible()
        else:
            expect(page.locator("#archive-release")).to_be_hidden()
        history = page.locator("#archive-history")
        expect(history).to_have_js_property("open", False)
        expect(page.locator("#indicators")).to_be_hidden()
        expect(page.locator("#development")).to_be_hidden()
        toggle = history.locator(":scope > summary")
        expect(toggle).to_have_text("View history")
        activate(toggle)
        expect(history.locator("#stat-prs")).to_be_visible()
        expect(history.locator("#development")).to_be_visible()
        expect(history.locator("#load-releases")).to_be_visible()
        assert fake.calls.total() == 5
        activate(history.locator("#load-issues"))
        expect(history.locator("#issues-details")).to_be_visible()
        activate(toggle)
        expect(page.locator("#issues-details")).to_be_hidden()
        activate(toggle)
        expect(history.locator("#issues-details")).to_be_visible()
        assert fake.calls.total() == 7
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        lookup(page, "analytics")
        expect(overview).to_be_hidden()
        expect(history).to_be_hidden()
        expect(page.locator("#releases-panel #stat-release")).to_be_visible()
        expect(page.locator("#issues-details")).to_be_hidden()
        expect(page.locator("#development")).to_be_visible()
        lookup(page, name)
        expect(overview).to_be_visible()
        expect(history).to_have_js_property("open", False)
        assert fake.calls.total() == 12


def test_archived_partial_summary_reveals_keyboard_recovery_target_without_a_fetch(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "evidence-archive-outage")
        history = page.locator("#archive-history")
        expect(history).to_be_visible()
        expect(history).to_have_js_property("open", False)
        expect(page.locator("#pr-recovery")).to_be_hidden()
        activate(page.locator('#partial-summary a[href="#pr-recovery"]'))
        expect(history).to_have_js_property("open", True)
        expect(history.locator("#pr-recovery")).to_be_focused()
        expect(history.locator("#pr-recovery")).to_be_in_viewport()
        assert fake.calls.total() == 5


@pytest.mark.parametrize("collapse_pending", [True, False])
def test_archive_history_cannot_hide_or_restart_a_section_wait(browser, collapse_pending):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, "evidence-archive-limit")
        history = page.locator("#archive-history")
        toggle = history.locator(":scope > summary")
        activate(toggle)
        try:
            activate(page.locator("#load-issues"))
            assert fake.late_started.wait(timeout=5)
            if collapse_pending:
                activate(toggle)
        finally:
            fake.release_late.set()
        if not collapse_pending:
            expect(page.locator("#issues-error #countdown")).to_have_text("1:15")
            activate(toggle)
        expect(history).to_have_js_property("open", False)
        expect(page.locator("#cooldown")).to_be_visible()
        expect(page.locator("#countdown")).to_have_text("1:15")
        check = page.get_by_role("button", name="Check pulse")
        expect(check).to_be_disabled()
        assert fake.calls.total() == 7
        advance(page, fake, 10)
        activate(toggle)
        expect(page.locator("#issues-error #countdown")).to_be_visible()
        expect(page.locator("#issues-error #countdown")).to_have_text("1:05")
        activate(toggle)
        expect(page.locator("#cooldown")).to_be_visible()
        advance(page, fake, 65)
        expect(history).to_have_js_property("open", False)
        expect(check).to_be_enabled()
        assert fake.calls.total() == 7


def test_few_issue_closures_show_exclusions_before_the_median(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, "evidence-few-issues")
        page.locator("#load-issues").click()
        expect(page.locator("#issue-sample")).to_have_text("Partial sample · 4 closed issues")
        expect(page.locator("#issue-range")).to_contain_text("2022-04-12")
        expect(page.locator("#issue-coverage")).to_contain_text("Scanned 100 items. Excluded 96 PRs.")
        for selector in ("#issue-sample", "#issue-range", "#issue-coverage"):
            expect_above(page, selector, "#close-time")
        expect(page.locator("#close-time")).to_have_text("795 days")
        expect(page.locator("#closed-week")).to_have_text("25% (1 of 4)")
        expect(page.locator("#reason-label")).to_have_text("Reason for 1 issue closed within 7 days")
        expect(page.locator("#issue-reasons")).to_have_text("1 unknown")
        expect(page.locator("#issue-scope")).to_contain_text("duplicates and declined requests")
        expect(page.locator("#issue-scope")).to_contain_text(re.compile("first response", re.I))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert fake.calls.total() == 7


def test_one_long_closure_has_no_weekly_rate_or_inferred_reason(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "evidence-one-long")
        page.locator("#load-issues").click()
        expect(page.locator("#issue-range")).to_contain_text("2022-04-12")
        expect(page.locator("#issue-coverage")).to_contain_text("Excluded 99 PRs. Limited evidence.")
        expect(page.locator("#close-label")).to_have_text("Time to close")
        expect(page.locator("#close-time")).to_have_text("2,124 days")
        expect(page.locator("#weekly-metric")).to_be_hidden()
        expect(page.locator("#reason-metric")).to_be_hidden()
        assert "%" not in page.locator("#issues-details").inner_text()
        assert fake.calls.total() == 7


@pytest.mark.parametrize("invalid", [
    None,  # Responses from before reason counts were available.
    {"completed": 2, "not_planned": 1, "duplicate": 1, "unknown": 0},
    {"completed": 2, "not_planned": -1, "duplicate": 1, "unknown": 1},
    {"completed": 2, "not_planned": 1, "duplicate": 0},
])
def test_missing_or_inconsistent_reasons_keep_valid_issue_results(browser, invalid):
    with dashboard(browser) as (page, fake):
        def alter(route):
            body = route.fetch().json()
            if invalid is None:
                del body["closed_within_7d_reasons"]
            else:
                body["closed_within_7d_reasons"] = invalid
            route.fulfill(json=body)

        for changed in (False, True):
            lookup(page, "analytics")
            if changed:
                page.route("**/api/maintenance/octo/analytics/issues", alter, times=1)
            page.locator("#load-issues").click()
            expect(page.locator("#issues-details")).to_be_visible()
            expect(page.locator("#close-time")).to_have_text("6 days")
            expect(page.locator("#closed-week")).to_have_text("75% (3 of 4)")
            expect(page.locator("#issues-error")).to_be_hidden()
            if changed:
                expect(page.locator("#reason-metric")).to_be_hidden()
                expect(page.locator("#issue-reasons")).to_be_empty()
            else:
                expect(page.locator("#issue-reasons")).to_be_visible()
                expect(page.locator("#reason-label")).to_have_text("Reasons for 3 issues closed within 7 days")
                expect(page.locator("#issue-reasons")).to_have_text("1 completed · 1 not planned · 1 duplicate")
        assert fake.calls.total() == 7


@pytest.mark.parametrize("width, height", [(320, 720), (390, 844)])
def test_issue_expansion_reveals_the_result_and_scope_without_losing_the_control(browser, width, height):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": width, "height": height})
        page.emulate_media(reduced_motion="reduce")
        lookup(page, "analytics")
        button = page.locator("#load-issues")
        expect(button).to_be_in_viewport(ratio=1)
        for _ in range(2):
            page.evaluate("scrollTo(0, 0)")
            activate(button)
            expect(page.locator("#issues-details")).to_be_visible()
            expect(button).to_be_focused()
            for selector in ("#load-issues", "#issue-coverage", "#close-time",
                             "#closed-week", "#issue-reasons", "#issue-scope"):
                expect(page.locator(selector)).to_be_in_viewport(ratio=1)
            expect(page.locator("#issue-scope")).to_contain_text(
                "Even a “completed” label can’t verify a fix or show the first response time."
            )
            scope_bottom = page.locator("#issue-scope").evaluate("el => el.getBoundingClientRect().bottom")
            # If the result fit initially, it should not have shifted the page.
            scroll = page.evaluate("scrollY")
            if width == 320:
                assert scroll > 0
            if scroll:
                assert scope_bottom >= height - 13
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            activate(button)
            expect(page.locator("#issues-details")).to_be_hidden()
            assert fake.calls.total() == 7


def test_issue_expansion_leaves_already_visible_scope_in_place(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 390, "height": 1080})
        lookup(page, "analytics")
        page.locator("#load-issues").click()
        expect(page.locator("#issue-scope")).to_be_in_viewport(ratio=1)
        assert page.evaluate("scrollY") == 0
        assert fake.calls.total() == 7


@pytest.mark.parametrize("action", ["focus", "scroll"])
def test_late_issue_response_does_not_interrupt_deliberate_navigation(browser, action):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, "details-late")
        try:
            activate(page.locator("#load-issues"))
            assert fake.late_started.wait(timeout=5)
            if action == "focus":
                page.locator("#repo-input").focus()
            else:
                page.evaluate("scrollTo(0, 25)")
                page.wait_for_function("scrollY === 25")
        finally:
            fake.release_late.set()
        expect(page.locator("#issues-details")).to_be_visible()
        expect(page.locator("#load-issues")).to_be_enabled()
        if action == "focus":
            expect(page.locator("#repo-input")).to_be_focused()
            assert page.evaluate("scrollY") == 0
        else:
            assert page.evaluate("scrollY") == 25
        assert fake.calls.total() == 7


def test_missing_latest_release_allows_explicit_history_with_one_observed_gap(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "evidence-history")
        expect(page.locator("#repo-name")).to_have_text("octo/evidence-history")
        expect(page.locator("#no-release")).to_contain_text("No latest stable release found on GitHub")
        expect(page.locator("#no-release")).to_be_visible()
        expect(page.locator("#releases-link")).to_have_text("View releases")
        expect(page.locator("#readme-link")).to_be_visible()
        button = page.locator("#load-releases")
        expect(button).to_have_accessible_name("Check GitHub release history")
        assert fake.calls["/repos/octo/evidence-history/releases"] == 0
        button.click()
        expect(page.locator("#release-count")).to_have_text("2")
        expect(page.locator("#release-sample")).to_contain_text("3 stable releases")
        expect_above(page, "#release-count", "#release-range")
        expect_above(page, "#release-range", "#release-interval")
        expect_above(page, "#release-interval", "#release-sample")
        expect(page.locator("#interval-label")).to_have_text("Gap between two releases")
        expect(page.locator("#release-interval")).to_have_text("62.5 days")
        expect(page.locator("#release-days")).to_be_hidden()
        expect(page.locator("#interval-details")).to_be_hidden()
        expect(page.locator("#no-release")).to_have_text("No latest stable release found on GitHub")
        assert fake.calls["/repos/octo/evidence-history/releases"] == 1
        assert fake.calls.total() == 7


def test_clustered_publications_show_dates_and_keep_the_original_gap_on_demand(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, "details-clustered")
        page.locator("#load-releases").click()
        expect(page.locator("#release-count")).to_have_text("At least 4")
        expect(page.locator("#release-days")).to_be_visible()
        expect(page.locator("#release-days")).to_have_text("2 distinct UTC dates in sample")
        expect(page.locator("#release-interval")).to_be_hidden()
        expect(page.locator("#interval-details")).to_have_js_property("open", False)
        activate(page.locator("#interval-details > summary"))
        expect(page.locator("#interval-details #release-interval")).to_be_visible()
        expect(page.locator("#interval-label")).to_have_text("Median interval in sample")
        expect(page.locator("#release-interval")).to_have_text("11 minutes")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert fake.calls.total() == 7
        lookup(page, "analytics")
        page.locator("#load-releases").click()
        expect(page.locator("#release-days")).to_be_hidden()
        expect(page.locator("#interval-details")).to_be_hidden()
        expect(page.locator("#release-interval")).to_be_visible()
        expect(page.locator("#release-interval")).to_have_text("30 days")
        assert fake.calls.total() == 14


@pytest.mark.parametrize("days", [None, 1, 5])
def test_release_dates_must_match_existing_counts_and_date_range(browser, days):
    with dashboard(browser) as (page, fake):
        def alter(route):
            body = route.fetch().json()
            if days is None:
                del body["release_days_last_year"]
            else:
                body["release_days_last_year"] = days
            route.fulfill(json=body)

        lookup(page, "analytics")
        page.route("**/api/maintenance/octo/analytics/releases", alter)
        page.locator("#load-releases").click()
        expect(page.locator("#release-count")).to_have_text("4")
        expect(page.locator("#release-days")).to_be_hidden()
        expect(page.locator("#interval-details")).to_be_hidden()
        expect(page.locator("#release-interval")).to_be_visible()
        expect(page.locator("#release-interval")).to_have_text("30 days")
        assert fake.calls.total() == 7


def test_small_samples_explain_denominators_and_partial_intervals_on_mobile(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, "evidence-small")
        expect(page.locator("#pr-observation")).to_be_visible()
        expect(page.locator("#pr-observation")).to_contain_text("2022-04-11")
        expect(page.locator("#merge-time")).to_have_text("1 day")
        for evidence in ("1 merge from 50 closed PRs", "Partial sample", "Limited evidence"):
            expect(page.locator("#merge-basis")).to_contain_text(evidence)
        expect(page.locator("#merge-rate")).to_have_text("2%")
        expect(page.locator("#merge-note")).to_contain_text("First review")
        expect(page.locator("#merge-range")).to_contain_text("2022-04-11")
        assert fake.calls.total() == 5
        page.locator("#load-issues").click()
        expect(page.locator("#close-label")).to_have_text("Time to close")
        expect(page.locator("#close-time")).to_have_text("1 day")
        expect(page.locator("#weekly-metric")).to_be_hidden()
        expect(page.locator("#issue-reasons")).to_be_visible()
        expect(page.locator("#reason-label")).to_have_text("Closure reason")
        expect(page.locator("#issue-reasons")).to_have_text("1 not planned")
        assert "%" not in page.locator("#issues-details").inner_text()
        expect(page.locator("#issue-scope")).to_contain_text("Only sampled closed issues count")
        expect(page.locator("#issue-coverage")).to_contain_text("Scanned 100 items. Excluded 99 PRs.")
        expect(page.locator("#issue-coverage")).to_contain_text("Limited evidence")
        expect(page.locator("#issue-range")).to_contain_text("2022-04-12")
        expect(page.locator("#issues-coverage-note")).to_contain_text("More pages available")
        assert fake.calls.total() == 7
        page.locator("#load-releases").click()
        expect(page.locator("#release-count")).to_have_text("At least 4")
        expect(page.locator("#interval-label")).to_have_text("Median interval in sample")
        expect(page.locator("#release-interval")).to_have_text("30 days")
        expect(page.locator("#releases-coverage-note")).to_contain_text("More pages available")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert fake.calls.total() == 9


def test_future_dates_leave_no_measurable_merges_closures_or_releases(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "evidence-filtered")
        expect(page.locator("#pr-sample")).to_contain_text("No eligible records")
        expect(page.locator("#merge-time")).to_have_text("Unavailable")
        expect(page.locator("#merge-rate")).to_be_empty()
        expect(page.locator("#release-age")).to_have_text("Age unavailable")
        expect(page.locator("#release-date")).to_be_empty()
        for section in ("issues", "releases"):
            page.locator(f"#load-{section}").click()
            expect(page.locator(f"#{section}-coverage-note")).to_have_text(
                "Skipped 1 record with missing or future dates."
            )
        for field in ("close-time", "closed-week", "release-count", "release-interval"):
            expect(page.locator(f"#{field}")).to_have_text("Unavailable")
        assert fake.calls.total() == 9


@pytest.mark.parametrize("name, count", [("evidence-issue-mixed", 99), ("evidence-issue-all-inverted", 0)])
def test_inverted_issue_dates_preserve_usable_evidence_and_cache(browser, name, count):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 375, "height": 740})
        for _ in range(2):
            lookup(page, name)
            with page.expect_response(f"**/api/maintenance/octo/{name}/issues") as issues:
                page.locator("#load-issues").click()
            assert issues.value.status == 200
            sample = issues.value.json()
            assert sample["items_scanned"] == count + 1
            assert sample["inverted"] == sample["skipped_dates"] == 1
            assert sample["sample_size"] == sample["closed_within_7d"] == count
            expect(page.locator("#issues-details")).to_be_visible()
            expect(page.locator("#issues-coverage-note")).to_have_text("Excluded 1 issue closed before creation.")
            expect(page.locator("#issue-sample")).to_contain_text("Partial sample")
            if count:
                expect(page.locator("#close-time")).to_have_text("1 day")
                expect(page.locator("#closed-week")).to_have_text("100% (99 of 99)")
                expect(page.locator("#issue-range")).to_contain_text("2022-04-12")
                expect(page.locator("#issue-range")).not_to_contain_text("2022-04-10")
            else:
                expect(page.locator("#issue-sample")).to_contain_text("No eligible records")
                expect(page.locator("#close-time")).to_have_text("Unavailable")
                expect(page.locator("#closed-week")).to_have_text("Unavailable")
                expect(page.locator("#issue-range")).to_be_empty()
            assert fake.calls.total() == 7


def test_disabled_issue_tracker_keeps_open_pr_counts(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "evidence-issues-disabled")
        expect(page.locator("#stat-issues")).to_have_text("Disabled")
        expect(page.locator("#counts-note")).to_contain_text("Issues are disabled")
        expect(page.locator("#stat-prs")).to_have_text("1")
        expect(page.locator("#load-issues")).to_be_hidden()
        expect(page.locator("#issues-link")).to_be_hidden()
        expect(page.locator("#readme-link")).to_be_visible()
        expect(page.locator("#readme-link")).to_have_attribute(
            "href", "https://github.com/octo/evidence-issues-disabled#readme")
        expect(page.locator("#issues-panel #readme-link")).to_contain_text("reporting guidance")
        expect(page.locator("#prs-link")).to_be_visible()
        assert fake.calls["/repos/octo/evidence-issues-disabled"] == 1
        assert fake.calls["/repos/octo/evidence-issues-disabled/issues"] == 0
        lookup(page, "evidence-small")
        expect(page.locator("#stat-issues")).to_have_text("2")
        expect(page.locator("#counts-note")).not_to_contain_text("Issues are disabled")
        expect(page.locator("#load-issues")).to_be_visible()
        expect(page.locator("#issues-link")).to_be_visible()
        expect(page.locator("#readme-link")).to_be_hidden()


def test_tracker_disabled_between_lookup_and_detail_request(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "tracker-turned-off")
        expect(page.locator("#stat-issues")).to_have_text("3")
        activate(page.locator("#load-issues"))
        expect(page.locator("#issue-sample")).to_be_visible()
        expect(page.locator("#issue-sample")).to_have_text("Issues are disabled")
        expect(page.locator("#issues-details")).to_be_focused()
        expect(page.locator("#stat-issues")).to_be_hidden()
        expect(page.locator("#load-issues")).to_be_hidden()
        expect(page.locator("#issues-link")).to_be_hidden()
        expect(page.locator("#issue-metrics")).to_be_hidden()
        expect(page.locator("#readme-link")).to_be_visible()
        expect(page.locator("#issues-panel #readme-link")).to_contain_text("reporting guidance")
        assert fake.calls["/repos/octo/tracker-turned-off"] == 2
        assert fake.calls["/repos/octo/tracker-turned-off/issues"] == 0
        lookup(page, "analytics")
        expect(page.locator("#stat-issues")).to_be_visible()
        expect(page.locator("#stat-issues")).to_have_text("142")
        expect(page.locator("#load-issues")).to_be_visible()


def test_compact_release_timestamp_renders_fresh_and_cached(browser):
    with dashboard(browser) as (page, fake):
        for _ in range(2):
            with page.expect_response("**/api/repo/octo/evidence-compact") as summary:
                lookup(page, "evidence-compact")
            assert summary.value.json()["release"]["published_at"] in (
                "2022-04-01T12:00:00Z", "2022-04-01T12:00:00+00:00",
            )
            expect(page.locator("#dashboard")).to_be_visible()
            expect(page.locator("#release-date")).to_have_text("2022-04-01")
            expect(page.locator("#release-age")).to_contain_text("ago")
            assert fake.calls.total() == 5


def test_summary_local_time_rolls_over_only_on_a_new_observation(browser, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            start = datetime(2028, 1, 1, 4, 58, tzinfo=UTC)
            return (start + timedelta(seconds=fake.elapsed)).astimezone(tz)

    with dashboard(browser) as (page, fake):
        monkeypatch.setattr("browser_tests.server.datetime", Clock)
        monkeypatch.setattr("app.github.datetime", Clock)
        monkeypatch.setattr(cache, "elapsed", lambda: fake.elapsed)
        page.set_viewport_size({"width": 320, "height": 760})
        local = page.locator("#summary-local")
        disclosure = page.locator("#summary-time > summary")
        for elapsed, utc, toronto, calls in (
            (0, "04:58:00", "Dec 31, 2027, 11:58:00 PM EST", 5),
            (180, "04:58:00", "Dec 31, 2027, 11:58:00 PM EST", 5),
            (301, "05:03:01", "Jan 1, 2028, 12:03:01 AM EST", 10),
        ):
            fake.elapsed = elapsed
            with page.expect_response("**/api/repo/octo/hello"):
                lookup(page, "hello")
            # A cache hit can match the previous timestamp while the dashboard
            # is still hidden. Wait until the control can receive Enter.
            expect(disclosure).to_be_visible()
            expect(page.locator("#summary-fetched")).to_have_text(f"As of 2028-01-01 {utc} UTC")
            expect(local).to_be_hidden()
            disclosure.press("Enter")
            expect(local).to_be_visible()
            expect(local).to_have_text(toronto)
            expect(page.locator("#summary-time")).to_contain_text("five minutes")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert fake.calls.total() == calls


def test_event_ranges_and_independent_fetch_times_survive_cache_hits(browser, monkeypatch):
    # Advance server time between fetches. The browser is in Toronto, dates are UTC.
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return (datetime(2028, 1, 1, 12, tzinfo=UTC) + timedelta(seconds=fake.elapsed)).astimezone(tz)

    with dashboard(browser) as (page, fake):
        monkeypatch.setattr("browser_tests.server.datetime", Clock)
        monkeypatch.setattr("app.github.datetime", Clock)
        monkeypatch.setattr(cache, "elapsed", lambda: fake.elapsed)
        for _ in range(2):
            lookup(page, "analytics")
            expect(page.locator("#summary-fetched")).to_be_visible()
            expect(page.locator("#summary-fetched")).to_have_text("As of 2028-01-01 12:00:00 UTC")
            expect(page.locator("#merge-range")).to_contain_text(re.compile("2027-11-12.*2027-12-31"))
            fake.elapsed += 30
            page.locator("#load-issues").click()
            expect(page.locator("#issues-fetched")).to_be_visible()
            expect(page.locator("#issues-fetched")).to_have_text("As of 2028-01-01 12:00:30 UTC")
            expect(page.locator("#issue-range")).to_contain_text(re.compile("2027-12-28.*2027-12-31"))
            fake.elapsed += 30
            page.locator("#load-releases").click()
            expect(page.locator("#releases-fetched")).to_be_visible()
            expect(page.locator("#releases-fetched")).to_have_text("As of 2028-01-01 12:01:00 UTC")
            expect(page.locator("#release-range")).to_contain_text(re.compile("2027-09-21.*2027-12-20"))
            assert fake.calls.total() == 9

        # The summary and issues expired, but releases are still fresh.
        fake.elapsed = 331
        lookup(page, "analytics")
        expect(page.locator("#summary-fetched")).to_have_text("As of 2028-01-01 12:05:31 UTC")
        expect(page.locator("#summary-check")).to_have_text("Checked again")
        assert "octo/analytics/issues" not in cache._store
        page.locator("#load-issues").click()
        expect(page.locator("#issues-fetched")).to_have_text("As of 2028-01-01 12:05:31 UTC")
        page.locator("#load-releases").click()
        expect(page.locator("#releases-fetched")).to_have_text("As of 2028-01-01 12:01:00 UTC")
        assert fake.calls.total() == 16


def test_closed_pull_request_limit_requires_manual_retry(browser):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, "merge-limit")
        recovery(page, "secondary rate limit", "retry")
        expect(page.locator("#retry")).to_be_disabled()
        assert fake.calls.total() == 5
        assert fake.calls["/repos/octo/merge-limit/pulls"] == 2
        advance(page, fake, 75)
        expect(page.locator("#retry")).to_be_enabled()
        assert fake.calls.total() == 5
        page.locator("#retry").click()
        expect(page.locator("#repo-name")).to_have_text("octo/merge-limit")
        expect(page.locator("#recovery")).to_be_hidden()
        expect(page.locator("#dashboard")).to_be_visible()
        assert fake.calls.total() == 10


def test_incomplete_commit_dates_and_unmerged_pr_do_not_imply_zero_time(browser):
    with dashboard(browser) as (page, _):
        lookup(page, "incomplete")
        expect(page.locator("#stat-commits")).to_have_text("1")
        expect(page.locator("#active-days")).to_have_text("Active days unavailable")
        expect_suppressed_chart(page)
        expect(page.locator("#chart-note")).to_contain_text("date")
        expect(page.locator("#author-share")).to_have_text("Unavailable")
        expect(page.locator("#author-exclusions")).to_contain_text("1 unlinked commit")
        expect(page.locator("#pr-unmerged")).to_have_text("1")
        expect(page.locator("#merge-time")).to_have_text("No merges")
        expect(page.locator("#pr-merged-label")).to_have_text("Merged on GitHub")
        expect(page.locator("#pr-all-merged")).to_have_text("0 of 1 (0%)")
        expect(page.locator("#pr-all-median")).to_be_hidden()
        expect(page.locator("#readme-link")).to_be_visible()


def test_maintenance_details_are_optional_and_cached_on_mobile(browser):
    with dashboard(browser) as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, "analytics")
        expect(page.locator("#indicators")).to_be_visible()
        expect(page.locator("#issues-details")).to_be_hidden()
        expect(page.locator("#releases-details")).to_be_hidden()
        assert fake.calls.total() == 5
        for attempt in range(2):
            if attempt:
                lookup(page, "analytics")
                expect(page.locator("#repo-name")).to_have_text("octo/analytics")
            page.locator("#load-issues").click()
            expect(page.locator("#issues-details")).to_be_visible()
            expect(page.locator("#issue-sample")).to_have_text("4 closed issues")
            expect(page.locator("#close-time")).to_have_text("6 days")
            # Three closures in <=7 days, including the boundary. Exclude a PR.
            expect(page.locator("#closed-week")).to_have_text("75% (3 of 4)")
            if not attempt:
                assert fake.calls.total() == 7
                assert fake.calls["/repos/octo/analytics/releases"] == 0
            page.locator("#load-releases").click()
            # Exclude draft and prerelease, then restrict the gap calculation to one year.
            expect(page.locator("#releases-details")).to_be_visible()
            expect(page.locator("#release-sample")).to_have_text("5 stable releases")
            expect(page.locator("#release-count")).to_have_text("4")
            expect(page.locator("#release-interval")).to_have_text("30 days")
            expect(page.locator("#issues-details")).to_be_visible()
            assert fake.calls.total() == 9
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.locator("#load-issues").click()
            expect(page.locator("#issues-details")).to_be_hidden()
            expect(page.locator("#releases-details")).to_be_visible()
            page.locator("#load-issues").click()
            expect(page.locator("#issues-details")).to_be_visible()
            assert fake.calls.total() == 9


@pytest.mark.parametrize("name, issue_note, release_note", [
    ("disabled", "Issues are disabled", "No stable releases"),
    ("empty", "No closed issues", "No stable releases"),
    ("busy", "Partial sample", "Partial sample"),
    ("incomplete", "Unavailable", "Unavailable"),
])
def test_maintenance_details_disclose_limits(browser, name, issue_note, release_note):
    with dashboard(browser) as (page, fake):
        lookup(page, name)
        if name == "disabled":
            expect(page.locator("#dashboard")).to_be_visible()
            expect(page.locator("#load-issues")).to_be_hidden()
            expect(page.locator("#issues-link")).to_be_hidden()
            expect(page.locator("#counts-note")).to_contain_text(issue_note)
            expect(page.locator("#pr-empty")).to_be_visible()
            expect(page.locator("#pr-open")).to_be_hidden()
            expect(page.locator("#prs-link")).to_be_hidden()
            expect(page.locator("#development")).to_be_hidden()
            assert fake.calls.total() == 5
        else:
            page.locator("#load-issues").click()
            expect(page.locator("#issues-details")).to_contain_text(issue_note)
        page.locator("#load-releases").click()
        if name in ("disabled", "empty"):
            expect(page.locator("#no-release")).to_have_text("No stable releases found on GitHub")
            expect(page.locator("#load-releases")).to_be_hidden()
            expect(page.locator("#release-sample")).to_be_hidden()
            expect(page.locator("#readme-link")).to_be_visible()
            expect(page.locator("#releases-fetched")).to_be_visible()
            assert page.locator("#releases-panel").inner_text().count(release_note) == 1
        else:
            expect(page.locator("#releases-details")).to_contain_text(release_note)
        if name == "busy":
            expect(page.locator("#pr-sample")).to_contain_text("Partial sample")
            expect(page.locator("#release-count")).to_have_text("At least 4")
        elif name == "disabled":
            expect(page.locator("#stat-issues")).to_have_text("Disabled")
            assert fake.calls[f"/repos/octo/{name}/issues"] == 0
        elif name == "incomplete":
            expect(page.locator("#release-count")).to_have_text("Unavailable")
            expect(page.locator("#closed-week")).to_have_text("Unavailable")
            for section in ("issues", "releases"):
                expect(page.locator(f"#{section}-coverage-note")).to_contain_text(
                    "Skipped 1 record with missing or future dates."
                )
        else:
            expect(page.locator("#release-count")).to_have_text("0")


def test_maintenance_details_single_release_has_no_interval(browser):
    with dashboard(browser) as (page, _):
        lookup(page, "details-single")
        page.locator("#load-releases").click()
        expect(page.locator("#release-count")).to_have_text("1")
        expect(page.locator("#release-interval")).to_have_text("Unavailable")
        expect(page.locator("#release-interval")).to_be_hidden()
        expect(page.locator("#interval-note")).to_be_visible()
        expect(page.locator("#interval-note")).to_contain_text("two releases")


@pytest.mark.parametrize("name, section, remedy", [
    ("details-denied", "issues", "read access to Issues"),
    ("details-contents", "releases", "read access to Contents"),
    ("details-token", "issues", "GITHUB_TOKEN"),
    ("details-outage", "issues", "GitHub Status"),
    ("details-missing", "issues", "repository"),
])
def test_maintenance_details_recover_independently(browser, name, section, remedy):
    with dashboard(browser, "valid") as (page, fake):
        sibling = "releases" if section == "issues" else "issues"
        lookup(page, name)
        page.locator(f"#load-{sibling}").click()
        expect(page.locator(f"#{sibling}-details")).to_be_visible()
        button = page.locator(f"#load-{section}")
        button.click()
        error = page.locator(f"#{section}-error")
        expect(error).to_be_visible()
        expect(error).to_contain_text(re.compile(remedy, re.I))
        expect(page.locator("#repo-name")).to_have_text(f"octo/{name}")
        expect(page.locator("#dashboard")).to_be_visible()
        expect(page.locator(f"#{sibling}-details")).to_be_visible()
        if name == "details-token":
            expect(page.locator("#auth-status")).to_have_text("Last check failed")
            verification_button(page).click()
            expect(page.locator("#auth-status")).to_have_text("Token verified")
            expect(page.locator(f"#{sibling}-details")).to_be_visible()
        expect(button).to_contain_text("Retry")
        button.click()
        expect(page.locator(f"#{section}-details")).to_be_visible()
        expect(error).to_be_hidden()
        assert fake.calls[f"/repos/octo/{name}/{section}"] == 2
        assert fake.calls[f"/repos/octo/{name}/{sibling}"] == 1
        assert fake.calls[f"/repos/octo/{name}/commits"] == 1


@pytest.mark.parametrize("section, mode", [("issues", "valid"), ("releases", "anonymous")])
def test_section_token_repair_changes_to_manual_retry_after_verification(browser, section, mode):
    with restartable_dashboard(browser, "valid") as (page, _, restart):
        page.set_viewport_size({"width": 320, "height": 720})
        sibling = "releases" if section == "issues" else "issues"
        lookup(page, "analytics")
        page.locator(f"#load-{sibling}").click()
        expect(page.locator(f"#{sibling}-details")).to_be_visible()
        restart("invalid")
        button = page.locator(f"#load-{section}")
        button.click()
        error = page.locator(f"#{section}-error")
        expect(error).to_contain_text("Replace GITHUB_TOKEN")
        expect(error).to_contain_text("Ask the server operator to replace the token and restart Repo Pulse.")
        expect(error).to_contain_text("Never share tokens.")
        expect(error.locator(".token-handoff")).to_contain_text(
            "Once they confirm the restart, select Check authentication under Connection."
        )
        expect(error.locator("code:visible, a:visible")).to_have_count(0)
        expect(error.locator(".token-setup")).to_have_js_property("open", False)
        jump = error.get_by_role("button", name="Go to Connection")
        expect(jump).to_have_count(1)
        expect(jump).to_be_in_viewport(ratio=1)
        expect(error.locator(".token-handoff button, details button")).to_have_count(0)
        setup = error.locator("details.token-setup")
        expect(setup.locator("summary")).to_be_visible()
        expect_above(page, f"#{section}-error .token-setup", f"#{section}-error .verify-repair")
        requests = []
        page.on("request", requests.append)
        activate(setup.locator("summary"))
        expect(setup).to_have_js_property("open", True)
        bounds = setup.bounding_box()
        assert jump.bounding_box()["y"] >= bounds["y"] + bounds["height"]
        activate(jump)
        expect(page.locator("#verify-token")).to_be_focused()
        assert not requests
        verification_button(page).click()
        expect(page.locator("#recovery-steps")).to_contain_text("Replace GITHUB_TOKEN")
        expect(error).to_contain_text("Replace GITHUB_TOKEN")
        fresh = restart(mode)
        verification_button(page).click()
        expect(page.locator("#auth-status")).to_have_text("Token verified" if mode == "valid" else "Anonymous")
        expect(error).to_contain_text(f"Retry {section[:-1]} details")
        expect(page.locator("#status")).to_contain_text(f"Back to {section.title()}")
        expect(button).to_have_accessible_name(f"Retry {section[:-1]} details")
        expect(page.get_by_role("button", name="Retry lookup")).to_have_count(0)
        expect(error).not_to_contain_text("Replace GITHUB_TOKEN")
        resume = page.locator(f'#status a[href="#load-{section}"]')
        expect(resume).to_have_accessible_name(f"Back to {section.title()}")
        requests.clear()
        activate(resume)
        expect(button).to_be_focused()
        expect(button).to_be_in_viewport(ratio=1)
        expect(page.locator(f"#{sibling}-details")).to_be_visible()
        assert not requests
        assert fresh.calls.total() == (1 if mode == "valid" else 0)
        button.click()
        expect(page.locator(f"#{section}-details")).to_be_visible()
        expect(page.locator(f"#{sibling}-details")).to_be_visible()
        expect(resume).to_have_count(0)
        expect(error).to_be_hidden()
        assert fresh.calls[f"/repos/octo/analytics/{section}"] == 1
        assert fresh.calls[f"/repos/octo/analytics/{sibling}"] == 0


def test_verified_section_links_reopen_history_and_expire_on_address_edit(browser):
    with restartable_dashboard(browser, "valid") as (page, _, restart):
        page.set_viewport_size({"width": 320, "height": 720})
        lookup(page, "evidence-archived")
        history = page.locator("#archive-history")
        toggle = history.locator(":scope > summary")
        activate(toggle)
        restart("invalid")
        for section in ("issues", "releases"):
            activate(history.locator(f"#load-{section}"))
            expect(history.locator(f"#{section}-error")).to_contain_text("Replace GITHUB_TOKEN")
        activate(toggle)
        expect(history).to_have_js_property("open", False)
        fresh = restart("valid")
        activate(verification_button(page))
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        expect(page.locator("#status a")).to_have_count(2)
        expect(history).to_have_js_property("open", False)
        for section in ("issues", "releases"):
            resume = page.locator(f'#status a[href="#load-{section}"]')
            expect(resume).to_have_accessible_name(f"Back to {section.title()}")
            activate(resume)
            expect(history).to_have_js_property("open", True)
            retry = history.locator(f"#load-{section}")
            expect(retry).to_be_focused()
            expect(retry).to_be_in_viewport(ratio=1)
            activate(toggle)
        page.locator("#repo-input").fill("octo/other")
        expect(page.locator("#status a")).to_have_count(0)
        expect(page.locator("#dashboard")).to_be_hidden()
        assert fresh.calls == {"/user": 1}


@pytest.mark.parametrize("section", ["issues", "releases"])
def test_sibling_status_refresh_clears_removed_token_guidance(browser, section):
    with restartable_dashboard(browser, "valid") as (page, _, restart):
        sibling = "releases" if section == "issues" else "issues"
        lookup(page, "analytics")
        expect(page.locator("#dashboard")).to_be_visible()
        restart("invalid")
        button = page.locator(f"#load-{section}")
        button.click()
        error = page.locator(f"#{section}-error")
        expect(error).to_contain_text("Replace GITHUB_TOKEN")
        verification_button(page).click()
        expect(page.locator("#recovery-steps")).to_contain_text("Replace GITHUB_TOKEN")

        fresh = restart("anonymous")
        page.locator(f"#load-{sibling}").click()
        expect(page.locator("#auth-status")).to_have_text("Anonymous")
        expect(page.locator("#verification-note")).to_be_hidden()
        expect(page.locator("#recovery")).to_be_hidden()
        expect(error).to_contain_text(f"Retry {section[:-1]} details")
        expect(error).not_to_contain_text("Replace GITHUB_TOKEN")
        expect(page.locator(f"#{sibling}-details")).to_be_visible()
        assert fresh.calls[f"/repos/octo/analytics/{section}"] == fresh.calls["/user"] == 0
        button.press("Enter")
        expect(page.locator(f"#{section}-details")).to_be_visible()
        expect(page.locator(f"#{sibling}-details")).to_be_visible()
        assert fresh.calls[f"/repos/octo/analytics/{section}"] == 1


@pytest.mark.parametrize("name", ["details-limit", "details-primary", "details-delay"])
def test_maintenance_details_wait_for_targeted_manual_retry(browser, name):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, name)
        retry = page.locator("#load-issues")
        with page.expect_response(f"**/api/maintenance/octo/{name}/issues") as failure:
            retry.click()
        error = page.locator("#issues-error")
        if name == "details-delay":
            assert failure.value.status == 502 and failure.value.json()["code"] == "github_unavailable"
            expect(error).to_contain_text("GitHub Status")
            expect(error).not_to_contain_text(re.compile("rate limit", re.I))
        else:
            expect(error).to_contain_text(re.compile("rate limit", re.I))
            if name == "details-primary":
                setup = error.locator(".quota-setup")
                expect(setup).to_have_js_property("open", False)
                expect_above(page, "#issues-error #cooldown", "#issues-error .quota-setup")
                expect(error.locator("code:visible")).to_have_count(0)
                activate(setup.locator("summary"))
                expect(setup.get_by_role("link", name="Token setup guide")).to_be_visible()
                expect(error).to_contain_text("Optional")
                expect(error).to_contain_text("Reloading clears the address and any open results.")
            else:
                expect(error).not_to_contain_text("GITHUB_TOKEN")
        expect(page.locator("#countdown")).to_have_text("1:15")
        expect(page.locator("#dashboard")).to_be_visible()
        expect(page.locator("#verify-token")).to_be_disabled()
        expect(page.locator("#load-releases")).to_be_disabled()
        expect(page.get_by_role("button", name="Check pulse")).to_be_disabled()
        expect(retry).to_be_disabled()
        advance(page, fake, 75)
        expect(retry).to_be_enabled()
        if name != "details-delay":
            expect(error.locator(".retry-ready")).to_be_visible()
            expect(error.locator("ol")).to_contain_text("The wait has ended. Select Retry issue details once.")
            expect(error.locator("ol")).not_to_contain_text("countdown")
        assert fake.calls.total() == 7
        retry.click()
        expect(page.locator("#close-time")).to_have_text("6 days")
        expect(page.locator("#issues-error")).to_be_hidden()
        assert fake.calls.total() == 9
        assert fake.calls[f"/repos/octo/{name}/issues"] == 2


def test_release_limit_expiry_names_the_failed_action_and_keeps_issue_results(browser):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        lookup(page, "details-release-limit")
        page.locator("#load-issues").click()
        expect(page.locator("#close-time")).to_have_text("6 days")
        page.locator("#load-releases").click()
        error = page.locator("#releases-error")
        expect(error.locator("#countdown")).to_have_text("1:15")
        retry = page.get_by_role("button", name="Retry release details")
        expect(retry).to_be_disabled()
        advance(page, fake, 75)
        expect(error.locator("ol")).to_contain_text("The wait has ended. Select Retry release details once.")
        expect(error.locator("ol")).not_to_contain_text("countdown")
        expect(retry).to_be_enabled()
        assert fake.calls["/repos/octo/details-release-limit/releases"] == 1
        activate(retry)
        expect(page.locator("#release-count")).to_have_text("4")
        expect(page.locator("#close-time")).to_have_text("6 days")
        assert fake.calls["/repos/octo/details-release-limit/releases"] == 2
        assert fake.calls["/repos/octo/details-release-limit/issues"] == 1


def test_section_unknown_reset_keeps_advisory_wait_next_to_manual_retry(browser):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        lookup(page, "details-no-reset")
        page.locator("#load-releases").click()
        expect(page.locator("#releases-details")).to_be_visible()
        page.locator("#load-issues").click()
        retry = page.get_by_role("button", name="Retry issue details")
        error = page.locator("#issues-error")
        expect(error.locator("ol li").first).to_contain_text(
            "Wait at least one minute before selecting Retry issue details."
        )
        expect(error).to_contain_text("No reliable reset time")
        expect(page.locator("#countdown")).to_be_hidden()
        expect(retry).to_be_enabled()
        advance(page, fake, 60)
        assert fake.calls["/repos/octo/details-no-reset/issues"] == 1
        retry.click()
        expect(page.locator("#close-time")).to_have_text("6 days")
        expect(page.locator("#releases-details")).to_be_visible()
        assert fake.calls["/repos/octo/details-no-reset/issues"] == 2
        assert fake.calls["/repos/octo/details-no-reset/releases"] == 1


@pytest.mark.parametrize("name", ["details-late", "details-late-limit"])
def test_maintenance_details_from_previous_repository_only_keep_waits(browser, name):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, name)
        with page.expect_response(f"**/api/maintenance/octo/{name}/issues") as response:
            page.locator("#load-issues").click()
            try:
                assert fake.late_started.wait(timeout=5)
                lookup(page, "empty")
                expect(page.locator("#repo-name")).to_have_text("octo/empty")
            finally:
                fake.release_late.set()
        response.value.finished()
        if name == "details-late-limit":
            expect(page.locator("#countdown")).to_have_text("0:30")
            expect(page.locator("#load-issues")).to_be_disabled()
            expect(page.locator("#load-releases")).to_be_disabled()
            advance(page, fake, 30)
        expect(page.locator("#issues-details")).to_be_hidden()
        expect(page.locator("#issues-error")).to_be_hidden()
        page.locator("#load-issues").click()
        expect(page.locator("#issues-details")).to_contain_text("No closed issues")


@pytest.mark.parametrize("section, metric, value", [
    ("issues", "#close-time", "6 days"),
    ("releases", "#release-count", "4"),
])
def test_maintenance_details_after_rename_do_not_mix_repositories(browser, section, metric, value):
    with dashboard(browser) as (page, _):
        lookup(page, "details-moved")
        button = page.locator(f"#load-{section}")
        button.click()
        error = page.locator(f"#{section}-error")
        expect(error).to_contain_text("Repository name changed")
        expect(error).to_contain_text("octo/analytics")
        expect(error.locator("a")).to_have_count(0)
        expect(error).to_contain_text("Check pulse")
        expect(button).to_be_hidden()
        expect(page.locator(f"#{section}-details")).to_be_hidden()
        expect(page.locator("#repo-name")).to_have_text("octo/details-moved")
        error.get_by_role("button", name="Edit repository").click()
        expect(page.locator("#repo-input")).to_be_focused()
        lookup(page, "analytics")
        button.click()
        expect(page.locator("#repo-name")).to_have_text("octo/analytics")
        expect(page.locator(metric)).to_have_text(value)
        expect(error).to_be_hidden()


@pytest.mark.parametrize("section", ["issues", "releases"])
def test_maintenance_stop_guidance_survives_address_edits(browser, section):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, "details-throttled")
        button = page.locator(f"#load-{section}")
        for seconds in (75, 150, 300):
            button.click()
            expect(page.locator("#countdown")).to_have_text(f"{seconds // 60}:{seconds % 60:02}")
            advance(page, fake, seconds)

        button.click()
        expect(page.locator(f"#{section}-error")).to_contain_text("Stop retrying")
        expect(page.locator("#countdown")).to_have_text("10:00")
        assert fake.calls[f"/repos/octo/details-throttled/{section}"] == 4
        calls = fake.calls.copy()
        advance(page, fake, 10)
        address = page.locator("#repo-input")
        address.fill("octo/hello")
        address.fill("octo/empty")
        recovery(page, "GitHub keeps limiting requests", "Stop retrying")
        steps = page.locator("#recovery-steps")
        expect(steps).to_contain_text("Pause other tools")
        expect(steps).to_contain_text("traffic is under control and the wait has ended, select Check pulse once")
        expect(page.locator("#rate-docs")).to_be_visible()
        expect(page.locator("#retry")).to_be_hidden()
        expect(page.locator("#wait-label")).to_have_text("Wait remaining")
        expect(page.locator("#recovery #countdown")).to_have_text("9:50")
        advance(page, fake, 589)
        expect(page.locator("#verify-token")).to_be_disabled()
        expect(page.get_by_role("button", name="Check pulse")).to_be_disabled()
        address.press("Enter")
        advance(page, fake, 1)
        expect(page.locator("#status")).to_contain_text("Check other GitHub traffic")
        expect(page.locator("#recovery .retry-ready")).to_be_hidden()
        assert fake.calls == calls
        page.get_by_role("button", name="Check pulse").click()
        expect(page.locator("#repo-name")).to_have_text("octo/empty")
        expect(page.locator("#recovery")).to_be_hidden()


def test_maintenance_details_wait_survives_edit(browser):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, "details-limit")
        page.locator("#load-issues").click()
        expect(page.locator("#issues-error #countdown")).to_have_text("1:15")
        page.locator("#repo-input").fill("octo/empty")
        expect(page.locator("#dashboard")).to_be_hidden()
        expect(page.locator("#recovery #countdown")).to_be_visible()
        expect(page.locator("#verify-token")).to_be_disabled()
        advance(page, fake, 75)
        expect(page.get_by_role("button", name="Check pulse")).to_be_enabled()
        assert fake.calls.total() == 7
        page.locator("#repo-input").press("Enter")
        expect(page.locator("#repo-name")).to_have_text("octo/empty")
        assert fake.calls["/repos/octo/details-limit/issues"] == 1


@pytest.mark.parametrize("problem", [
    "incomplete", "disconnect", "invalid-fetch-time", "missing-event-date", "inverted-exceeds-skipped",
])
def test_detail_display_and_connection_errors_preserve_results(browser, problem):
    with dashboard(browser) as (page, fake):
        lookup(page, "analytics")
        page.locator("#load-releases").click()
        expect(page.locator("#release-count")).to_have_text("4")

        def interrupt(route):
            if problem == "disconnect":
                route.abort()
            elif problem == "incomplete":
                route.fulfill(json={"full_name": "octo/analytics", "sample_size": 4})
            else:
                response = route.fetch()
                invalid = {
                    "invalid-fetch-time": {"fetched_at": "bad-date"},
                    "missing-event-date": {"first_event_at": None},
                    "inverted-exceeds-skipped": {"inverted": 1},
                }[problem]
                route.fulfill(response=response, json={**response.json(), **invalid})

        page.route("**/api/maintenance/octo/analytics/issues", interrupt, times=1)
        button = page.locator("#load-issues")
        button.click()
        error = page.locator("#issues-error")
        expect(error).to_contain_text("make run" if problem == "disconnect" else "Could not display")
        expect(page.locator("#issues-details")).to_be_hidden()
        expect(page.locator("#releases-details")).to_be_visible()
        button.click()
        expect(page.locator("#close-time")).to_have_text("6 days")
        assert fake.calls.total() == 9


def test_disabled_prs_and_inverted_merges_do_not_erase_the_summary(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "analytics")
        expect(page.locator("#closed-metrics")).to_be_visible()
        lookup(page, "evidence-disabled")
        expect(page.locator("#prs-disabled")).to_be_visible()
        expect(page.locator("#prs-link")).to_be_hidden()
        expect(page.locator("#pr-summary")).to_be_hidden()
        expect(page.locator("#stat-issues")).to_have_text("Unavailable")
        expect(page.locator("#merge-time")).to_have_text("Disabled")
        assert fake.calls["/repos/octo/evidence-disabled/pulls"] == 0
        page.locator("#load-issues").click()
        expect(page.locator("#issues-details")).to_be_visible()
        lookup(page, "evidence-inverted")
        expect(page.locator("#prs-disabled")).to_be_hidden()
        expect(page.locator("#pr-excluded")).to_contain_text("Excluded 1 PR with a merge date before creation")
        expect(page.locator("#merge-basis")).to_contain_text("1 merge from 1 closed PR")
        expect(page.locator("#merge-time")).to_have_text("1 day")
        expect(page.locator("#stat-prs")).to_have_text("1")


def test_closed_pr_outage_keeps_open_counts_and_allows_manual_refresh(browser):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        page.set_viewport_size({"width": 375, "height": 740})
        lookup(page, "evidence-outage")
        expect(page.locator("#pr-recovery")).to_contain_text("Check pulse")
        expect(page.locator("#pr-recovery #countdown")).to_have_text("0:35")
        banner = page.locator("#partial-summary")
        expect(banner).to_be_in_viewport(ratio=1)
        expect(banner).to_contain_text("Partial results")
        expect(banner).to_contain_text("Closed PRs unavailable")
        expect(page.locator("#status")).not_to_contain_text("Pulse is active")
        expect(page.locator("#status")).to_have_text("Showing octo/evidence-outage without merge data.")
        expect(banner.locator("#partial-countdown")).to_have_text("0:35")
        expect(page.locator("#stat-prs")).to_have_text("1")
        expect(page.locator("#stat-issues")).to_have_text("2")
        expect(page.locator("#merge-time")).to_have_text("Unavailable")
        expect(page.locator("#closed-metrics")).to_be_hidden()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        check = page.get_by_role("button", name="Check pulse")
        expect(check).to_be_disabled()
        advance(page, fake, 10)
        expect(banner.locator("#partial-countdown")).to_have_text("0:25")
        expect(page.locator("#pr-recovery #countdown")).to_have_text("0:25")
        banner.locator('a[href="#pr-recovery"]').press("Enter")
        expect(page.locator("#pr-recovery")).to_be_focused()
        expect(page.locator("#pr-recovery")).to_be_in_viewport()
        advance(page, fake, 25)
        expect(banner.locator("#partial-countdown")).to_be_hidden()
        expect(check).to_be_enabled()
        assert fake.calls.total() == 5
        check.click()
        expect(page.locator("#closed-metrics")).to_be_visible()
        expect(page.locator("#pr-recovery")).to_be_hidden()
        expect(banner).to_be_hidden()
        assert fake.calls.total() == 10


def test_closed_pr_retry_time_fits_its_container_at_320px(browser):
    with dashboard(browser) as (page, _):
        page.set_viewport_size({"width": 320, "height": 640})
        # A two-digit local day and hour expose overflow hidden by the January 1 fixture.
        page.clock.set_fixed_time(datetime(2026, 9, 22, 16, 30, tzinfo=UTC))
        lookup(page, "evidence-outage")
        expect(page.locator("#pr-recovery #retry-time")).to_be_visible()
        assert page.locator("#cooldown").evaluate("box => box.scrollWidth <= box.clientWidth")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_closed_pr_disconnect_preserves_summary_and_secondary_limit_streak(browser):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, "secondary")
        expect(page.locator("#countdown")).to_have_text("1:15")
        advance(page, fake, 75)
        with page.expect_response("**/api/repo/octo/evidence-disconnect") as partial:
            lookup(page, "evidence-disconnect")
        assert partial.value.status == 200
        assert partial.value.json()["pull_requests"] == {"error": "github_connection"}
        expect(page.locator("#partial-summary")).to_be_visible()
        expect(page.locator("#pr-remedy")).to_contain_text("api.github.com")
        expect(page.locator("#stat-prs")).to_have_text("1")
        with page.expect_response("**/api/repo/octo/secondary") as limited:
            lookup(page, "secondary")
        assert limited.value.status == 503
        assert limited.value.json()["attempts"] == 2
        expect(page.locator("#countdown")).to_have_text("2:30")
        assert fake.calls.total() == 7
        advance(page, fake, 150)
        lookup(page, "evidence-disconnect")
        expect(page.locator("#closed-metrics")).to_be_visible()
        assert fake.calls.total() == 12


def test_malformed_closed_pr_redirect_still_blocks_summary(browser):
    with dashboard(browser) as (page, fake):
        with page.expect_response("**/api/repo/octo/evidence-bad-redirect") as invalid:
            lookup(page, "evidence-bad-redirect")
        assert invalid.value.status == 502 and invalid.value.json()["code"] == "github_response"
        recovery(page, "Unexpected response", "GitHub Status")
        assert fake.calls.total() == 5


@pytest.mark.parametrize("name", ["evidence-connect", "evidence-read"])
def test_closed_pr_timeout_distinguishes_connection_and_response(browser, name):
    with dashboard(browser) as (page, fake):
        with page.expect_response(f"**/api/repo/octo/{name}") as response:
            lookup(page, name)
        assert response.value.status == 200
        failure = response.value.json()["pull_requests"]
        assert failure["error"] == "github_timeout"
        remedy = page.locator("#pr-remedy")
        expect(remedy).to_contain_text("Check pulse")
        if name == "evidence-connect":
            assert failure["phase"] == "connect"
            expect(remedy).to_contain_text("VPN")
            expect(remedy).to_contain_text("firewall")
        else:
            assert "phase" not in failure
            expect(remedy).to_contain_text("GitHub Status")
            expect(remedy).not_to_contain_text("VPN")
        expect(page.locator("#partial-summary")).to_be_visible()
        expect(page.locator("#partial-countdown")).to_be_hidden()
        expect(page.get_by_role("button", name="Check pulse")).to_be_enabled()
        page.locator("#repo-input").fill("octo/hello")
        expect(page.locator("#partial-summary")).to_be_hidden()
        assert fake.calls.total() == 5


def assert_service_wait(response, seconds):
    assert response.status == 502
    assert response.json()["code"] == "github_unavailable"
    assert response.json()["retry_after_seconds"] == int(response.headers["retry-after"]) == seconds


@pytest.mark.parametrize("old, new, failure_calls", [
    ("old-partial", "evidence-outage", 5),
    ("old-hard", "evidence-release-delay", 3),
])
@pytest.mark.parametrize("old_first", [True, False])
def test_summary_wait_covers_verified_rename_in_both_directions(browser, old, new, failure_calls, old_first):
    with dashboard(browser) as (page, fake):
        first, second = (old, new) if old_first else (new, old)
        freeze_clock(page)
        with page.expect_response(f"**/api/repo/octo/{first}") as failed:
            lookup(page, first)
        if old == "old-partial":
            assert failed.value.status == 200
            expect(page.locator("#partial-countdown")).to_have_text("0:35")
            expect(page.locator("#repo-name")).to_have_text(f"octo/{new}")
            # An unconfirmed license shares the one verified repository destination.
            expect(page.locator("#stat-license")).to_be_visible()
            expect(page.locator("#stat-license")).to_have_text("Unconfirmed")
            expect(page.locator(f'a[href="https://github.com/octo/{new}"]')).to_have_count(1)
            destinations = {"repo": "", "issues": "/issues", "releases": "/releases", "prs": "/pulls"}
            for key, suffix in destinations.items():
                link = page.locator(f"#{key}-link")
                expect(link).to_be_visible()
                expect(link).to_have_attribute("href", f"https://github.com/octo/{new}{suffix}")
                expect(link).to_have_attribute("target", "_blank")
                assert {"noopener", "noreferrer"} <= set(link.get_attribute("rel").split())
        else:
            assert_service_wait(failed.value, 35)
            expect(page.locator("#countdown")).to_have_text("0:35")
        assert fake.calls.total() == failure_calls + int(old_first)
        advance(page, fake, 10)
        other = page.context.new_page()
        other.goto(page.url)
        freeze_clock(other)
        before = fake.calls.copy()
        with other.expect_response(f"**/api/repo/octo/{second}") as blocked:
            lookup(other, second)
        assert_service_wait(blocked.value, 25)
        # An unknown old address needs only the redirect and public metadata.
        expected = {} if old_first else {f"/repos/octo/{old}": 1, f"/repos/octo/{new}": 1}
        assert fake.calls - before == expected
        expect(other.locator("#countdown")).to_have_text("0:25")
        expect(other.locator("#retry")).to_be_disabled()
        calls = fake.calls.total()
        advance(other, fake, 25)
        expect(other.locator("#retry")).to_be_enabled()
        assert fake.calls.total() == calls
        other.locator("#retry").click()
        expect(other.locator("#repo-name")).to_have_text(f"octo/{new}")
        expect(other.locator("#closed-metrics")).to_be_visible()
        assert fake.calls.total() == calls + 5 + int(second == old)


@pytest.mark.parametrize("section, new", [("issues", "details-delay"), ("releases", "details-release-delay")])
def test_renamed_section_wait_allows_fresh_summary_and_sibling_section(browser, section, new):
    with dashboard(browser) as (page, fake):
        sibling = "releases" if section == "issues" else "issues"
        freeze_clock(page)
        lookup(page, f"old-{section}")
        button = page.locator(f"#load-{section}")
        button.click()
        expect(page.locator(f"#{section}-error #countdown")).to_have_text("1:15")
        advance(page, fake, 15)
        page.reload()
        lookup(page, new)
        page.locator(f"#load-{sibling}").click()
        expect(page.locator(f"#{sibling}-details")).to_be_visible()
        calls = fake.calls.copy()
        with page.expect_response(f"**/api/maintenance/octo/{new}/{section}") as blocked:
            button.click()
        assert_service_wait(blocked.value, 60)
        expect(page.locator("#countdown")).to_have_text("1:00")
        advance(page, fake, 60)
        expect(button).to_be_enabled()
        assert fake.calls == calls
        button.click()
        expect(page.locator(f"#{section}-details")).to_be_visible()
        expect(page.locator(f"#{sibling}-details")).to_be_visible()
        assert fake.calls[f"/repos/octo/{new}/{section}"] == 2


@pytest.mark.parametrize("name, seconds, calls", [("outage-once", 45, 1), ("evidence-outage", 35, 5)])
def test_service_wait_survives_reload_and_other_tabs_without_blocking_other_lookups(browser, name, seconds, calls):
    with dashboard(browser, "valid") as (page, fake):
        other = page.context.new_page()
        other.goto(page.url)
        freeze_clock(page)
        lookup(page, name)
        expect(page.locator("#countdown")).to_have_text(f"0:{seconds}")
        assert fake.calls.total() == calls
        advance(page, fake, 5)
        page.reload()
        with page.expect_response(f"**/api/repo/octo/{name}") as blocked:
            lookup(page, name)
        assert_service_wait(blocked.value, seconds - 5)
        recovery(page, "GitHub service error", "GitHub Status")
        assert fake.calls.total() == calls

        lookup(other, "hello")
        expect(other.locator("#repo-name")).to_have_text("octo/hello")
        verification_button(other).click()
        expect(other.locator("#auth-status")).to_have_text("Token verified")
        assert fake.calls.total() == calls + 6
        advance(page, fake, seconds - 6)
        with other.expect_response(f"**/api/repo/octo/{name}") as last_second:
            lookup(other, name)
        assert_service_wait(last_second.value, 1)
        expect(other.locator("#countdown")).to_have_text("0:01")
        expect(other.locator("#retry")).to_be_disabled()
        advance(other, fake, 1)
        expect(other.locator("#retry")).to_be_enabled()
        assert fake.calls.total() == calls + 6
        other.locator("#retry").click()
        expect(other.locator("#repo-name")).to_have_text(f"octo/{name}")
        expect(other.locator("#closed-metrics")).to_be_visible()
        assert fake.calls.total() == calls + 11


def test_service_wait_for_issues_allows_cached_summary_and_fresh_release_details(browser):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, "details-delay")
        page.locator("#load-issues").click()
        expect(page.locator("#issues-error #countdown")).to_have_text("1:15")
        assert fake.calls.total() == 7
        advance(page, fake, 15)
        page.reload()
        lookup(page, "details-delay")
        expect(page.locator("#dashboard")).to_be_visible()
        assert fake.calls.total() == 7
        page.locator("#load-releases").click()
        expect(page.locator("#releases-details")).to_be_visible()
        with page.expect_response("**/api/maintenance/octo/details-delay/issues") as repeated:
            page.locator("#load-issues").click()
        assert_service_wait(repeated.value, 60)
        expect(page.locator("#issues-error #countdown")).to_have_text("1:00")
        expect(page.locator("#releases-details")).to_be_visible()
        advance(page, fake, 60)
        expect(page.locator("#load-issues")).to_be_enabled()
        assert fake.calls.total() == 9
        page.locator("#load-issues").click()
        expect(page.locator("#issues-details")).to_be_visible()
        assert fake.calls.total() == 11


def test_verification_service_wait_survives_reload_and_preserves_loaded_summary(browser):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        fake.verification = 503
        verification_button(page).click()
        expect(page.locator("#countdown")).to_have_text("0:45")
        advance(page, fake, 15)
        page.reload()
        lookup(page, "hello")
        expect(page.locator("#dashboard")).to_be_visible()
        fake.verification = 200
        with page.expect_response("**/api/auth/verify") as repeated:
            verification_button(page).click()
        assert_service_wait(repeated.value, 30)
        expect(page.locator("#countdown")).to_have_text("0:30")
        expect(page.locator("#retry")).to_have_text("Retry verification")
        expect(page.locator("#dashboard")).to_be_visible()
        advance(page, fake, 30)
        expect(page.locator("#retry")).to_be_enabled()
        assert fake.calls["/user"] == 1
        page.locator("#retry").click()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        assert fake.calls["/user"] == 2


def activate(button):
    expect(button).to_be_visible()
    expect(button).to_be_enabled()
    button.press("Enter")


def test_keyboard_verify_and_section_load_keep_focus_after_failure_and_success(browser):
    with dashboard(browser, "denied") as (page, fake):
        verify = verification_button(page)
        activate(verify)
        expect(page.locator("#recovery-title")).to_contain_text("denied")
        expect(verify).to_be_focused()
        fake.verification = 200
        page.keyboard.press("Enter")
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        expect(verify).to_be_focused()
        lookup(page, "details-outage")
        load = page.locator("#load-issues")
        activate(load)
        expect(load).to_have_text("Retry issue details")
        expect(load).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.locator("#issues-details")).to_be_visible()
        expect(load).to_be_focused()


def test_scroll_queued_before_retry_does_not_cancel_keyboard_focus(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "details-outage")
        button = page.locator("#load-issues")
        activate(button)
        expect(button).to_have_text("Retry issue details")
        expect(button).to_be_focused()
        # Retry within the same frame as a scroll. Let the browser deliver the
        # queued event during the request, before the response restores focus.
        held = []
        route = "**/api/maintenance/octo/details-outage/issues"
        page.route(route, lambda request: held.append(request))
        with page.expect_request(route):
            button.evaluate("""button => {
                window.addEventListener('scroll', () => { window.scrolled = true }, {once: true})
                window.scrollBy(0, 10)
                button.click()
            }""")
        page.wait_for_function("window.scrolled")
        held[0].continue_()
        expect(page.locator("#issues-details")).to_be_visible()
        expect(button).to_be_focused()


def test_keyboard_retry_tracks_the_visible_action_or_result(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "unavailable")
        retry = page.locator("#retry")
        with page.expect_response("**/api/repo/octo/unavailable"):
            activate(retry)
        expect(retry).to_be_focused()
        assert fake.calls["/repos/octo/unavailable"] == 2
        lookup(page, "timeout")
        activate(retry)
        expect(page.locator("#repo-name")).to_be_focused()
        expect(page.locator("#repo-name")).to_have_text("octo/timeout")
        lookup(page, "details-moved")
        activate(page.locator("#load-issues"))
        expect(page.locator("#issues-error button")).to_be_focused()


def test_keyboard_cooldown_and_deliberate_focus_move(browser):
    with dashboard(browser) as (page, fake):
        lookup(page, "details-late")
        try:
            activate(page.locator("#load-issues"))
            assert fake.late_started.wait(timeout=5)
            address = page.locator("#repo-input")
            address.focus()
        finally:
            fake.release_late.set()
        expect(page.locator("#issues-details")).to_be_visible()
        expect(address).to_be_focused()
        lookup(page, "details-limit")
        activate(page.locator("#load-issues"))
        expect(page.locator("#issues-error > strong")).to_be_focused()
        expect(page.locator("#load-issues")).to_be_disabled()


@pytest.mark.parametrize("standalone", [True, False])
def test_narrow_screen_shows_token_steps_next_to_verification(browser, standalone):
    with dashboard(browser, "invalid") as (page, fake):
        page.set_viewport_size({"width": 320, "height": 720})
        if standalone:
            verification_button(page).click()
        else:
            lookup(page, "hello")
        recovery(page, "GitHub token", "GitHub rejected")
        for selector in ("#verify-token", "#recovery-title", "#recovery-steps", "#recovery .token-handoff"):
            expect(page.locator(selector)).to_be_in_viewport(ratio=1)
        assert fake.calls.total() == 1
        if standalone:
            lookup(page, "hello")
            expect(page.locator("#intro")).to_be_hidden()
            expect_above(page, "#repo-form", "#recovery-title")
            assert fake.calls["/repos/octo/hello"] == 1


@pytest.mark.parametrize("hour, period", [(12, "AM"), (17, "PM")])
def test_narrow_screen_keeps_anonymous_and_local_clock_intact(browser, hour, period):
    with dashboard(browser) as (page, _):
        page.set_viewport_size({"width": 320, "height": 720})
        activate(page.locator("#connection > summary"))
        status = page.locator("#auth-status")
        expect(status).to_have_text("Anonymous")
        assert status.evaluate("el => el.offsetHeight <= Math.ceil(parseFloat(getComputedStyle(el).lineHeight))")
        expect(page.locator("#verify-token")).to_be_in_viewport(ratio=1)
        page.clock.install(time=f"2028-12-29T{hour - 1}:59:00Z")
        page.clock.pause_at(f"2028-12-29T{hour}:00:00Z")
        lookup(page, "details-limit")
        activate(page.locator("#load-issues"))
        clock = page.locator("#issues-error #retry-time span")
        expect(clock).to_contain_text(f":01:15 {period}")
        assert clock.evaluate("el => el.offsetHeight <= Math.ceil(parseFloat(getComputedStyle(el).lineHeight))")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("name", ["details-limit", "details-primary", "details-token"])
def test_touch_error_shows_the_remedy_and_preserves_loaded_release(browser, name):
    with dashboard(browser, "valid") as (original, fake):
        with browser.new_context(viewport={"width": 320, "height": 720}, is_mobile=True, has_touch=True) as phone:
            page = phone.new_page()
            page.goto(original.url)
            freeze_clock(page)
            lookup(page, name)
            page.locator("#load-releases").tap()
            expect(page.locator("#release-count")).to_have_text("4")
            issues = page.locator("#load-issues")
            issues.tap()
            error = page.locator("#issues-error")
            expect(error).to_be_visible()
            for target in (issues, error.locator(":scope > strong"), error.locator("ol")):
                expect(target).to_be_in_viewport(ratio=1)
            initial = fake.calls.total()
            if name == "details-token":
                jump = error.locator(".verify-repair")
                expect(jump).to_have_accessible_name("Go to Connection")
                expect(jump).to_be_in_viewport(ratio=1)
                requests = []
                page.on("request", requests.append)
                jump.tap()
                verify = page.locator("#verify-token")
                expect(verify).to_be_focused()
                expect(verify).to_be_in_viewport(ratio=1)
                assert not requests
                assert fake.calls.total() == initial
                verify.tap()
                expect(page.locator("#status")).to_contain_text("Back to Issues")
                expect(issues).to_have_accessible_name("Retry issue details")
                page.locator('#status a[href="#load-issues"]').tap()
                expect(issues).to_be_focused()
                expect(issues).to_be_in_viewport(ratio=1)
                assert [request.url for request in requests] == [page.url + "api/auth/verify"]
                assert fake.calls.total() == initial + 1
            else:
                expect(error.locator("#cooldown")).to_be_in_viewport(ratio=1)
                expect(issues).to_be_disabled()
                advance(page, fake, 75)
                expect(error).to_contain_text("Retry issue details")
                expect(error.locator("ol li").first).to_contain_text("Pause other tools")
                expect(error.locator("details summary")).to_contain_text("original response")
                assert fake.calls.total() == initial
            expect(issues).to_be_enabled()
            issues.tap()
            expect(page.locator("#close-time")).to_have_text("6 days")
            expect(page.locator("#releases-details")).to_be_visible()
            assert fake.calls[f"/repos/octo/{name}/releases"] == 1
            assert fake.calls[f"/repos/octo/{name}/issues"] == 2
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
