"""Exercise the CI comparison and the real OKF helper in a throwaway checkout."""

import shutil
import subprocess
from pathlib import Path

import pytest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
MAP = Path("docs/okf-map.yml")


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def check(*args):
    return subprocess.run(
        ["bash", SCRIPTS / "check-ci-docs", *args], capture_output=True, text=True
    )


@pytest.fixture
def base(tmp_path, monkeypatch):
    # Keep Git pointed at the fixture even when pytest runs under a Git hook.
    for name in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "commit.gpgSign", "false")
    Path("scripts").mkdir()
    shutil.copy(SCRIPTS / "okf", "scripts/okf")
    MAP.parent.mkdir()
    MAP.write_text('mappings:\n  - source: "app.py"\n    docs:\n      - "docs/api.md"\n')
    git("add", ".")
    git("commit", "-qm", "Add map")
    sha = git("rev-parse", "HEAD")
    Path("app.py").write_text("new = True\n")
    git("add", "app.py")
    git("commit", "-qm", "Change source")
    return sha


def test_comparison_checks_committed_changes(base):
    for revision in (base, "HEAD^1"):
        stale = check(revision)
        assert stale.returncode != 0
        assert "Stale OKF mappings" in stale.stdout
    Path("docs/api.md").write_text("Updated contract\n")
    current = check(base)
    assert current.returncode == 0, current.stderr
    assert "OKF mappings are current" in current.stdout


def test_missing_invalid_or_self_base_fails(base):
    for args in ((), ("",), ("0" * 40,), ("HEAD",)):
        assert check(*args).returncode != 0


def test_diff_failure_is_fatal(base, monkeypatch):
    # A non-index file forces git diff to fail even with a valid comparison commit.
    monkeypatch.setenv("GIT_INDEX_FILE", str(MAP.resolve()))
    assert git("rev-parse", "--verify", base) == base
    assert check(base).returncode != 0


def test_missing_empty_or_inactive_map_fails(base):
    MAP.unlink()
    assert check(base).returncode != 0
    for content in ("", "# no mappings", "mappings:\n  - source: app.py\n    docs: []"):
        MAP.write_text(content)
        assert check(base).returncode != 0
