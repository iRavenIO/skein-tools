"""`skein add steps` (T1.6, docs/commands.md · add steps)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from skein import Skein
from skein.cli import main

from skein_tools.runner import Completed, FakeRunner

AI = "skein-steps-ai @ git+https://github.com/iRavenIO/skein-steps@main#subdirectory=packages/ai"
FILES_ONLY = """\
[skein]
flows = "flows/"

[use]
steps = ["steps/"]  # ours first

[drivers.files]
use = "skein_drivers_files:LocalFiles"
"""
CATALOG = ["uv", "run", "skein", "catalog", "--format", "json"]
SPEECH = (
    "uv run skein add driver speech --use openai     "
    "# only for transcribe, transcribe_with_timings, speak"
)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "demo"
    (root / "steps").mkdir(parents=True)
    (root / "skein.toml").write_text(FILES_ONLY)
    (root / "pyproject.toml").write_text('[project]\nname = "demo"\ndependencies = []\n')
    monkeypatch.chdir(root)
    return root


def installed_catalog(root: Path, package: str) -> Completed:
    """What `skein catalog --format json` answers with `package` installed (it is, in this
    repository's environment)."""
    (root / "probe").mkdir()
    (root / "probe" / "skein.toml").write_text(f'[use]\nsteps = ["{package}"]\n')
    return Completed(0, json.dumps(Skein(root / "probe").catalog()))


def test_add_steps_ai_adds_uses_and_names_the_missing_drivers(
    project: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["add", "steps", "ai"]) == 0
    assert fake_runner.commands[0] == ["uv", "add", AI]
    assert fake_runner.commands[-1] == ["uv", "run", "skein", "check"]
    text = (project / "skein.toml").read_text()
    assert 'steps = ["steps/", "skein-steps-ai"]  # ours first' in text
    out = capsys.readouterr().out
    assert "uv run skein add driver model --use anthropic\n" in out
    assert "uv run skein add driver search --use local\n" in out
    assert "add driver files" not in out
    assert SPEECH in out
    assert "~ skein.toml" in out


def test_the_needs_come_from_the_installed_steps_when_it_can_read_them(
    project: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_runner.answer(CATALOG, installed_catalog(project, "skein-steps-ai"))
    assert main(["add", "steps", "ai"]) == 0
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if line.startswith("uv run skein add driver")]
    assert lines == [
        "uv run skein add driver search --use local",
        "uv run skein add driver model --use anthropic",
        SPEECH,
        "uv run skein add driver decide --use typesafe     "
        "# only for classify, classify_at, screen_text_at",
        "uv run skein add driver vectors --use sqlite     "
        "# only for index_vectors, retrieve_similar",
        "uv run skein add driver forecast --use local     # only for forecast",
    ]


def test_twice_in_a_row_changes_nothing_the_second_time(
    project: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["add", "steps", "data"]) == 0
    # What uv add did for real: the package is a dependency now.
    (project / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["skein-steps-data @ git+https://x"]\n'
    )
    before = (project / "skein.toml").read_text()
    fake_runner.calls.clear()
    capsys.readouterr()
    assert main(["add", "steps", "data"]) == 0
    assert (project / "skein.toml").read_text() == before
    assert before.count("skein-steps-data") == 1
    assert all(c[:2] != ["uv", "add"] for c in fake_runner.commands)
    out = capsys.readouterr().out
    assert "skein-steps-data is used already" in out
    assert "add driver" not in out  # data needs files only, which is bound


@pytest.mark.parametrize(
    ("requirement", "name"),
    [
        ("skein-steps-review @ git+https://github.com/someone/steps@main", "skein-steps-review"),
        ("skein_steps_review>=1", "skein-steps-review"),
    ],
)
def test_a_full_requirement(
    project: Path, fake_runner: FakeRunner, requirement: str, name: str
) -> None:
    assert main(["add", "steps", requirement]) == 0
    assert fake_runner.commands[0] == ["uv", "add", requirement]
    assert f'steps = ["steps/", "{name}"]' in (project / "skein.toml").read_text()


@pytest.mark.parametrize("key", ["video", "Data!", ""])
def test_an_unknown_key_is_exit_2(
    project: Path, fake_runner: FakeRunner, key: str, capsys: pytest.CaptureFixture[str]
) -> None:
    before = (project / "skein.toml").read_text()
    assert main(["add", "steps", key]) == 2
    assert (project / "skein.toml").read_text() == before
    assert fake_runner.calls == []
    assert "skein add steps:" in capsys.readouterr().err


def test_a_failing_uv_add_is_exit_1(project: Path, fake_runner: FakeRunner) -> None:
    fake_runner.answer(["uv", "add"], Completed(1, "", "no network"))
    before = (project / "skein.toml").read_text()
    assert main(["add", "steps", "ai"]) == 1
    assert (project / "skein.toml").read_text() == before
