"""Live: `skein init` with the real `uv` against GitHub, then the project runs
(docs/layout.md · Tests). Needs the network, not a key. Run: uv run pytest -m live -q"""

from __future__ import annotations

import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest
from skein.cli import main

from skein_tools import runner
from skein_tools.runner import SubprocessRunner

pytestmark = pytest.mark.live
SECRET = "SKEIN_DRIVERS__MODEL__API_KEY"


@pytest.fixture
def real_uv(monkeypatch: pytest.MonkeyPatch) -> None:
    if shutil.which("uv") is None:
        pytest.fail("the live test needs uv on PATH")
    monkeypatch.setattr(runner, "RUNNER", SubprocessRunner())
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

    done = subprocess.run(
        ["uv", "run", "skein", "run", "features/hello.feature", "--input", "name=x"],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    assert done.returncode == 0, done.stdout + done.stderr

    monkeypatch.chdir(project)
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 0
    drivers = tomllib.loads((project / "skein.toml").read_text())["drivers"]
    assert drivers["model"] == {"use": "skein_drivers_model.anthropic:AnthropicModel"}
    assert f"{SECRET}=" in (project / ".env.example").read_text().splitlines()
