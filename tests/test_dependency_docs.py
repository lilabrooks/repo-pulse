"""Exercise the dependency policy through the local, hook and CI entry points."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
CORE = Path("requirements.txt")
BROWSER = Path("requirements-browser.txt")
STACK = Path("docs/adr/0001-python-web-stack.md")
MAP = Path("docs/okf-map.yml")
LOG = Path("docs/log.md")


def test_repository_dependency_inventory():
    subprocess.run([sys.executable, "scripts/check-dependency-docs.py", "--inventory"],
                   cwd=ROOT, check=True)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


@pytest.fixture
def project(tmp_path, monkeypatch):
    for name in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                 "OKF_ROOT", "OKF_BASE", "OKF_MAP_FILE", "OKF_HOOK"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    for path in (MAP, CORE, BROWSER, Path("scripts/okf"), Path("scripts/check-ci-docs"),
                 Path("scripts/check-dependency-docs.py")):
        path.parent.mkdir(exist_ok=True)
        shutil.copy(ROOT / path, path)
    shutil.copytree(ROOT / "docs/adr", "docs/adr")

    # Keep the same package inventory across future pin updates.
    for path in (CORE, BROWSER):
        path.write_text(re.sub(r"==\d+\.\d+\.\d+", "==0.9.1", path.read_text()))
    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "commit.gpgSign", "false")
    git("add", ".")
    git("commit", "-qm", "Base")
    return git("rev-parse", "HEAD")


def ci(base):
    git("add", ".")
    git("commit", "-qm", "Candidate")
    return subprocess.run(["bash", "scripts/check-ci-docs", base],
                          capture_output=True, text=True)


def hook():
    return subprocess.check_output(["bash", "scripts/okf", "check-stale"],
                                   env={**os.environ, "OKF_HOOK": "1"}, text=True)


def test_grouped_numeric_upgrades_pass_locally_in_hooks_and_ci(project):
    CORE.write_text(CORE.read_text().replace("==0.9.1", "==0.10.0", 2))
    BROWSER.write_text(BROWSER.read_text().replace("==0.9.1", "==0.9.2"))
    subprocess.run(["bash", "scripts/okf", "check-stale"], check=True)
    assert hook() == ""
    result = ci(project)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("other", [
    "app/main.py", ".github/workflows/ci.yml", ".github/workflows/actions.lock",
    "requirements-browser.txt",
])
def test_valid_bump_only_satisfies_its_own_mapping(project, other):
    CORE.write_text(CORE.read_text().replace("==0.9.1", "==0.9.2", 1))
    path = Path(other)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as stream:
        stream.write("# separate change\n")
    assert json.loads(hook())["decision"] == "block"
    assert ci(project).returncode != 0


@pytest.mark.parametrize("replacement", [
    "fastapi==1.0.0", "fastapi==0.9.0", "fastapi==0.9.2rc1",
    "fastapi[standard]==0.9.2", "fastapi>=0.9.2", "different==0.9.2",
    "fastapi==0.9.2\nfastapi==0.9.3", "fastapi==0.9.2\n--no-index",
    "fastapi==0.9.2\n# edited comment", "",
])
def test_log_cannot_approve_nonroutine_changes(project, replacement):
    before = CORE.read_text()
    assert "fastapi==0.9.1" in before
    CORE.write_text(before.replace("fastapi==0.9.1", replacement))
    LOG.write_text("## 2026-12-28\n\n- Unrelated change.\n")
    assert ci(project).returncode != 0


@pytest.mark.parametrize("change", ["order", "mode"])
def test_numeric_upgrade_requires_unchanged_order_and_mode(project, change):
    lines = CORE.read_text().replace("==0.9.1", "==0.10.0").splitlines(keepends=True)
    if change == "order":
        lines[0], lines[1] = lines[1], lines[0]
    else:
        CORE.chmod(0o755)
    CORE.write_text("".join(lines))
    assert ci(project).returncode != 0


def test_documented_major_upgrade_passes(project):
    CORE.write_text(CORE.read_text().replace("fastapi==0.9.1", "fastapi==1.0.0"))
    STACK.write_text(STACK.read_text() + "\nReviewed routing after the FastAPI major update.\n")
    result = ci(project)
    assert result.returncode == 0, result.stdout + result.stderr


def test_new_dependency_needs_a_documented_role(project):
    CORE.write_text(CORE.read_text() + "new-package==1.0.0\n")
    STACK.write_text(STACK.read_text() + "\nAn unrelated note.\n")
    LOG.write_text("## 2026-12-28\n\n- Unrelated change.\n")
    assert ci(project).returncode != 0


@pytest.mark.parametrize("symlink", [False, True], ids=["deleted", "symlink"])
def test_manifest_must_remain_a_regular_file(project, symlink):
    CORE.rename("saved.txt")
    if symlink:
        CORE.symlink_to("saved.txt")
    LOG.write_text("## 2026-12-28\n\n- Unrelated change.\n")
    assert ci(project).returncode != 0


@pytest.mark.parametrize("number", ["0001", "0010", "0016", "0023"])
@pytest.mark.parametrize("claim", ["The current version is 0.8.1.", "Use `httpx==0.8.1`."])
def test_exact_versions_stay_out_of_governing_decisions(project, number, claim):
    adr = next(Path("docs/adr").glob(f"{number}-*.md"))
    adr.write_text(adr.read_text() + f"\n{claim}\n")
    assert ci(project).returncode != 0


@pytest.mark.parametrize("path, original, replacement", [
    (STACK, "[FastAPI]", "[Different]"),
    (Path("docs/adr/0016-testclient-httpx2.md"), "../../requirements.txt", "wrong.txt"),
    (Path("docs/adr/0023-validate-openapi.md"), "../../requirements.txt", "wrong.txt"),
    (MAP, 'source: "requirements.txt"', 'source: "unmapped.txt"'),
])
def test_inventory_drift_fails_even_with_a_log_entry(project, path, original, replacement):
    before = path.read_text()
    assert original in before
    path.write_text(before.replace(original, replacement))
    LOG.write_text("## 2026-12-28\n\n- Unrelated change.\n")
    assert ci(project).returncode != 0
