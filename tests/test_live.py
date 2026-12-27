"""Live: `skein init` with the real `uv` against PyPI, then the project runs
(docs/layout.md · Tests). Needs the network, not a key. Run: uv run pytest -m live -q"""

from __future__ import annotations

import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest
from skein.cli import main

from skein_tools import requirements, runner
from skein_tools.runner import SubprocessRunner

pytestmark = pytest.mark.live
real_on_pypi = requirements.on_pypi  # before the fixture for all tests replaces it
SECRET = "SKEIN_DRIVERS__MODEL__API_KEY"
# One step of each default step package, with the fake model of the new project.
ASK = """FLOW: Ask about the names

  GIVEN the rows read from names.csv
    AS [names]
  WHEN the model is asked Which of {names.rows} is the oldest?
    AS [reply]
"""


def skein_in(project: Path, *args: str) -> None:
    """Run the project's own `skein`, which must end with exit 0."""
    done = subprocess.run(
        ["uv", "run", "skein", *args],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.fixture
def real_uv(monkeypatch: pytest.MonkeyPatch) -> None:
    if shutil.which("uv") is None:
        pytest.fail("the live test needs uv on PATH")
    monkeypatch.setattr(runner, "RUNNER", SubprocessRunner())
    monkeypatch.setattr(requirements, "on_pypi", real_on_pypi)
    # The project gets its own environment: nothing of this repository's may leak in.
    for name in ("VIRTUAL_ENV", "UV_NO_SYNC", "UV_PROJECT_ENVIRONMENT", SECRET):
        monkeypatch.delenv(name, raising=False)


def test_init_runs_hello_and_adds_a_real_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, real_uv: None
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["init", "demo"]) == 0
    project = tmp_path / "demo"
    assert (project / "uv.lock").is_file()

    (project / "names.csv").write_text("name\nAda\nGrace\n")
    (project / "flows" / "ask.skein").write_text(ASK)
    skein_in(project, "check")
    skein_in(project, "run", "flows/hello.skein", "--input", "name=x")
    skein_in(project, "run", "flows/ask.skein")
    results = [path.read_text() for path in (project / ".runs").rglob("result.json")]
    assert any("A scripted answer of the fake model." in text for text in results)

    monkeypatch.chdir(project)
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 0
    drivers = tomllib.loads((project / "skein.toml").read_text())["drivers"]
    assert drivers["model"] == {"use": "skein_drivers_model.anthropic:AnthropicModel"}
    assert f"{SECRET}=" in (project / ".env.example").read_text().splitlines()
