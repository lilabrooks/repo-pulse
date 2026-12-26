"""End-to-end recovery checks with real JS, FastAPI and offline GitHub responses."""

import re
import socket
import threading
import time
from contextlib import contextmanager

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from browser_tests.server import app, mock_github


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        yield browser
        browser.close()


@contextmanager
def dashboard(browser, mode="anonymous"):
    with mock_github(mode) as fake, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline, "Server did not start"
                time.sleep(0.01)
            with browser.new_context(timezone_id="America/Toronto", locale="en-US") as context:
                context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
                page = context.new_page()
                page.goto(url)
                initial = "Anonymous" if mode == "anonymous" else "Token configured"
                expect(page.locator("#auth-status")).to_have_text(initial)
                assert not fake.calls, "Showing configured state must not call GitHub"
                yield page, fake
                assert "hidden-" not in page.content() and "mock-only" not in page.content()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            assert not thread.is_alive()


def lookup(page, name):
    page.locator("#repo-input").fill(f"octo/{name}")
    page.get_by_role("button", name="Check pulse").click()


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
        with page.expect_response("**/api/auth/verify") as result:
            page.locator("#verify-token").click()
        assert fake.calls["/user"] == (0 if mode in ("anonymous", "malformed") else 1)
        assert "hidden-" not in result.value.text() and "mock-only" not in result.value.text()
        if mode == "denied":
            recovery(page, "permission|denied", "token")
        elif mode in ("invalid", "malformed"):
            recovery(page, "GitHub token", "make run")
            expect(page.locator("#auth-status")).to_have_text("Token invalid")
        else:
            status = "Anonymous" if mode == "anonymous" else "Token verified"
            expect(page.locator("#auth-status")).to_have_text(status)


@pytest.mark.parametrize("mode", ["valid", "malformed"])
def test_invalid_token_lookup(browser, mode):
    with dashboard(browser, mode) as (page, fake):
        lookup(page, "token")
        recovery(page, "GitHub token", "GITHUB_TOKEN")
        reason = "before contacting GitHub" if mode == "malformed" else "GitHub rejected"
        expect(page.locator("#recovery-steps")).to_contain_text(reason)
        expect(page.locator("#token-settings")).to_have_attribute("href", "https://github.com/settings/tokens")
        expect(page.locator("#token-docs")).to_be_visible()
        expect(page.locator("#rate-docs")).to_be_hidden()
        assert fake.calls["/repos/octo/token"] == (0 if mode == "malformed" else 1)


def test_verification_after_fix_clears_recovery(browser):
    with dashboard(browser, "invalid") as (page, fake):
        page.locator("#verify-token").click()
        expect(page.locator("#auth-status")).to_have_text("Token invalid")
        fake.verification = 200
        page.locator("#verify-token").click()
        expect(page.locator("#auth-status")).to_have_text("Token verified")
        expect(page.locator("#recovery")).to_be_hidden()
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
    ("anonymous", "primary"), ("valid", "primary"), ("valid", "no-reset"),
    ("valid", "secondary"), ("anonymous", "fallback"), ("valid", "combined"),
])
def test_rate_limit_guidance(browser, mode, name):
    with dashboard(browser, mode) as (page, _):
        freeze_clock(page)
        lookup(page, name)
        primary = name in ("primary", "no-reset")
        recovery(page, "API rate limit" if primary else "secondary rate limit", "retry|wait")
        expect(page.locator("#rate-docs")).to_be_visible()
        assert page.locator("#token-docs").is_visible() == (primary and mode == "anonymous")
        if name == "no-reset":
            expect(page.locator("#countdown")).to_be_hidden()
            expect(page.locator("#retry")).to_be_enabled()
        else:
            expect(page.locator("#retry")).to_be_disabled()
            if name in ("combined", "primary"):
                expect(page.locator("#countdown")).to_have_text(re.compile(r"2:00|1:59"))
            if name == "fallback":
                expect(page.locator("#countdown")).to_have_text("1:00")


def freeze_clock(page):
    # Noon UTC in January is 7 am in the browser's Toronto timezone.
    page.clock.install(time="2028-01-01T11:59:00Z")
    page.clock.pause_at("2028-01-01T12:00:00Z")


def test_deadline_blocks_early_checks_then_allows_manual_retry(browser):
    with dashboard(browser) as (page, fake):
        freeze_clock(page)
        lookup(page, "retry")
        countdown = page.locator("#countdown")
        expect(countdown).to_contain_text("1:15")
        expect(page.locator("#retry-time")).to_contain_text("7:01")
        expect(page.locator("#verify-token")).to_be_disabled()
        expect(page.get_by_role("button", name="Check pulse")).to_be_disabled()
        page.locator("#repo-input").press("Enter")
        page.clock.fast_forward(74_000)
        expect(countdown).to_contain_text("0:01")
        expect(page.locator("#retry")).to_be_disabled()
        page.clock.fast_forward(2_000)
        expect(page.locator("#retry")).to_be_enabled()
        assert fake.calls["/repos/octo/retry"] == 1
        page.locator("#retry").click()
        expect(page.locator("#repo-name")).to_have_text("octo/retry")
        assert fake.calls["/repos/octo/retry"] == 2
        expect(page.locator("#recovery")).to_be_hidden()


def test_verification_throttle_survives_edits_and_retries_only_verification(browser):
    with dashboard(browser, "valid") as (page, fake):
        freeze_clock(page)
        fake.verification = 429
        page.locator("#verify-token").click()
        expect(page.locator("#countdown")).to_have_text("1:00")
        page.locator("#repo-input").fill("octo/hello")
        page.locator("#repo-input").press("Enter")
        expect(page.get_by_role("button", name="Check pulse")).to_be_disabled()
        fake.verification = 200
        page.clock.fast_forward(61_000)
        expect(page.locator("#retry")).to_be_enabled()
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
        expect(page.get_by_role("button", name="Check pulse")).to_be_disabled()
        page.clock.fast_forward(121_000)
        assert fake.calls == {"/repos/octo/primary": 1}
        field.press("Enter")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        expect(page.locator("#recovery")).to_be_hidden()


def test_verification_preserves_results_and_hides_identity(browser):
    with dashboard(browser, "valid") as (page, _):
        lookup(page, "hello")
        expect(page.locator("#repo-name")).to_have_text("octo/hello")
        page.locator("#verify-token").click()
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
