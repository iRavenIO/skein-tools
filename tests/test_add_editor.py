"""`skein add editor` (LS7, docs/commands.md · add editor)."""

from __future__ import annotations

from pathlib import Path

import pytest
from skein.cli import main

from skein_tools.runner import Completed, FakeRunner

EDITOR = "skein-editor @ git+https://github.com/iRavenIO/skein-editor@main"
ADD = ["uv", "add", "--dev", EDITOR]


@pytest.fixture
def with_pyproject(project: Path) -> Path:
    (project / "pyproject.toml").write_text('[project]\nname = "demo"\ndependencies = []\n')
    return project


def test_add_editor_adds_the_package_to_the_development_group(
    with_pyproject: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    toml = (with_pyproject / "skein.toml").read_text()
    assert main(["add", "editor"]) == 0
    assert fake_runner.commands == [ADD]
    out = capsys.readouterr().out
    assert "make vsix" in out and "VS Code" in out
    assert "docs/language-server.md" in out
    assert (with_pyproject / "skein.toml").read_text() == toml


def test_add_editor_again_installs_nothing(
    project: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "pyproject.toml").write_text(
        f'[project]\nname = "demo"\n[dependency-groups]\ndev = ["{EDITOR}"]\n'
    )
    assert main(["add", "editor"]) == 0
    assert fake_runner.calls == []
    assert "skein-editor is a dependency already" in capsys.readouterr().out


def test_add_editor_says_when_uv_fails(
    with_pyproject: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_runner.answer(ADD, Completed(1, "", "no network"))
    assert main(["add", "editor"]) == 1
    assert "no network" in capsys.readouterr().err
