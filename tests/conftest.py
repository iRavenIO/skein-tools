"""Shared fixtures: a FakeRunner in place of uv and git, and a project folder."""

from __future__ import annotations

from pathlib import Path

import pytest

from skein_tools import runner
from skein_tools.runner import FakeRunner


@pytest.fixture(autouse=True)
def fake_runner(monkeypatch: pytest.MonkeyPatch) -> FakeRunner:
    """No test calls the real uv or git unless it asks for `SubprocessRunner` itself."""
    fake = FakeRunner()
    monkeypatch.setattr(runner, "RUNNER", fake)
    return fake


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project with only its own steps; the current folder is its root."""
    root = tmp_path / "demo"
    root.mkdir()
    (root / "skein.toml").write_text('[use]\nsteps = ["steps/"]\n')
    monkeypatch.chdir(root)
    return root
