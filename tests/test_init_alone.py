"""A new project stands alone, also inside another Python project: nothing outside its
folder changes. `uv init` and `uv lock` run for real; they need no network here."""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

import pytest

from skein_tools import runner
from skein_tools.init import init
from skein_tools.runner import Completed, FakeRunner, SubprocessRunner

# The Python that runs the test: uv finds no other one on a machine that has only this.
PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}"
ABOVE = """\
[project]
name = "outer"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = []
"""
WORKSPACE = """
[tool.uv.workspace]
members = ["*"]

[tool.uv.sources]
skein = { git = "https://example.invalid/skein" }
"""


class UvInit(FakeRunner):
    def run(self, args: list[str], cwd: Path) -> Completed:
        answered = super().run(args, cwd)
        return SubprocessRunner().run(args, cwd) if args[:2] == ["uv", "init"] else answered


def made_and_locked(tmp_path: Path, folder: str, above: str) -> None:
    """The new project and the one above both lock, and nothing above has changed."""
    assert init(Path(folder), "none", None, PYTHON) == 0
    for where in (tmp_path / folder, tmp_path):
        locked = SubprocessRunner().run(["uv", "lock", "--offline"], where)
        assert locked.code == 0, locked.stderr
    assert (tmp_path / "pyproject.toml").read_bytes() == above.encode()
    made = tomllib.loads((tmp_path / folder / "pyproject.toml").read_text(encoding="utf-8"))
    assert made["tool"]["uv"]["workspace"] == {}


def inside(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, above: str) -> None:
    (tmp_path / "pyproject.toml").write_text(above, encoding="utf-8")
    monkeypatch.setattr(runner, "RUNNER", UvInit())
    monkeypatch.chdir(tmp_path)


@pytest.mark.parametrize(
    "above",
    [ABOVE, ABOVE + WORKSPACE.replace('["*"]', '["packages/*"]\nexclude = ["packages/demo"]')],
    ids=["project", "workspace that excludes it"],
)
def test_nothing_above_the_new_project_changes(
    above: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inside(tmp_path, monkeypatch, above)
    made_and_locked(tmp_path, "packages/demo", above)


@pytest.mark.parametrize(("members", "folder"), [("*", "demo"), ("packages/*", "packages/demo")])
def test_a_workspace_that_takes_the_folder_in_stops_the_command(
    members: str,
    folder: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    above = ABOVE + WORKSPACE.replace('["*"]', f'["{members}"]')
    inside(tmp_path, monkeypatch, above)
    assert init(Path(folder), "none", None, "3.12") == 2
    assert f'exclude = ["{folder}"]' in capsys.readouterr().err
    assert [one.name for one in tmp_path.iterdir()] == ["pyproject.toml"]
    assert (tmp_path / "pyproject.toml").read_bytes() == above.encode()
