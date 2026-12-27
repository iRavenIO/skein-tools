"""Shared fixtures: a FakeRunner in place of uv and git, and a project folder."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from skein_tools import requirements, runner
from skein_tools.runner import FakeRunner

# Skein says less in a CI. A test sees what a person sees, wherever it runs; a test about a CI sets
# these names itself. The settings of uv in the workflow are for this repository, not for a new
# project.
for name in ("CI", "GITHUB_ACTIONS", "GITLAB_CI", "UV_FROZEN", "UV_PYTHON"):
    os.environ.pop(name, None)


@pytest.fixture(autouse=True)
def fake_runner(monkeypatch: pytest.MonkeyPatch) -> FakeRunner:
    """No test calls the real uv or git unless it asks for `SubprocessRunner` itself."""
    fake = FakeRunner()
    monkeypatch.setattr(runner, "RUNNER", fake)
    return fake


@pytest.fixture(autouse=True)
def every_package_on_pypi(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test asks PyPI. A test about a package that is missing there says so itself."""
    monkeypatch.setattr(requirements, "on_pypi", lambda package: True)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project with only its own steps; the current folder is its root."""
    root = tmp_path / "demo"
    root.mkdir()
    (root / "skein.toml").write_text('[use]\nsteps = ["steps/"]\n')
    monkeypatch.chdir(root)
    return root
