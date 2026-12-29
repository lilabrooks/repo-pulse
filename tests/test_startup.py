"""Run the startup path with isolated synthetic settings and no listening server."""

import os
import subprocess
import sys
from unittest.mock import Mock

import pytest
import uvicorn

from app import startup


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "mock-inherited")
    run = Mock()
    monkeypatch.setattr(uvicorn, "run", run)
    return run


@pytest.mark.parametrize("settings, expected", [
    (None, "mock-inherited"),
    ("\n# No assignment\n", "mock-inherited"),
    ("GITHUB_TOKEN=", ""),
    ('GITHUB_TOKEN=""', ""),
    ("# Test settings\r\nGITHUB_TOKEN=mock_A9./+-=\r\n", "mock_A9./+-="),
    ("export GITHUB_TOKEN='mock-file'", "mock-file"),
    ('GITHUB_TOKEN="mock-file"', "mock-file"),
])
def test_startup_applies_file_precedence_before_serving(tmp_path, server, settings, expected):
    path = tmp_path / "settings.fixture"
    if settings is not None:
        path.write_text(settings, encoding="utf-8")
    seen = []
    server.side_effect = lambda *args, **kwargs: seen.append(os.environ.get("GITHUB_TOKEN"))
    startup.main(path)
    server.assert_called_once_with("app.main:app", host="127.0.0.1", port=8000)
    assert seen == [expected]


def test_missing_settings_and_token_keep_startup_anonymous(tmp_path, monkeypatch, server):
    monkeypatch.delenv("GITHUB_TOKEN")
    startup.main(tmp_path / "settings.fixture")
    server.assert_called_once()
    assert "GITHUB_TOKEN" not in os.environ


def test_broken_settings_link_stops_startup(tmp_path, server):
    path = tmp_path / "settings.fixture"
    path.symlink_to(tmp_path / "missing.fixture")
    with pytest.raises(SystemExit, match="GITHUB_TOKEN=value"):
        startup.main(path)
    server.assert_not_called()


@pytest.mark.parametrize("settings", [
    b"GITHUB_TOKEN= mock-private",
    b"GITHUB_TOKEN =mock-private",
    b"GITHUB_TOKEN=mock-private extra",
    b"GITHUB_TOKEN=mock-private # inline",
    b"GITHUB_TOKEN='mock-private",
    b'GITHUB_TOKEN="mock-private other"',
    b"GITHUB_TOKEN=mock-private\nGITHUB_TOKEN=",
    b"GITHUB_TOKEN=\nGITHUB_TOKEN=mock-private",
    b"GITHUB_TOKEN=mock-private\nOTHER=ignored",
    b"GITHUB_TOKEN=mock-private\xff",
    b"GITHUB_TOKEN= true",
    b"GITHUB_TOKEN=$(touch marker)",
    b"GITHUB_TOKEN=mock-private; touch marker",
    b"touch marker",
    None,  # Existing directory rather than a readable settings file.
])
def test_invalid_settings_stop_before_mutating_environment_or_serving(
    server, tmp_path, monkeypatch, capsys, settings,
):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "settings.fixture"
    if settings is None:
        path.mkdir()
    else:
        path.write_bytes(settings)
    with pytest.raises(SystemExit) as failure:
        startup.main(path)
    server.assert_not_called()
    assert os.environ["GITHUB_TOKEN"] == "mock-inherited"
    assert not (tmp_path / "marker").exists()
    out, err = capsys.readouterr()
    message = out + err + str(failure.value)
    assert "GITHUB_TOKEN=value" in message and "make run" in message
    assert "mock-private" not in message and "mock-inherited" not in message


def test_startup_failure_exits_without_echoing_input(tmp_path):
    path = tmp_path / "settings.fixture"
    path.write_text("GITHUB_TOKEN= mock-private\n", encoding="utf-8")
    script = """
import sys
from pathlib import Path
from unittest.mock import patch
from app.startup import main

with patch("uvicorn.run"):
    main(Path(sys.argv[1]))
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(path)], env={"GITHUB_TOKEN": "mock-inherited"},
        capture_output=True, text=True, timeout=10,
    )
    assert result.returncode != 0
    assert "GITHUB_TOKEN=value" in result.stderr and "make run" in result.stderr
    for private in ("mock-private", "mock-inherited", "Traceback"):
        assert private not in result.stdout + result.stderr
