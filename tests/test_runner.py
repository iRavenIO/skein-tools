"""The runner (T1.2)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from skein_tools import runner
from skein_tools.runner import Completed, FakeRunner, SubprocessRunner


def test_fake_runner_records_and_answers_by_the_longest_prefix(tmp_path: Path) -> None:
    fake = FakeRunner()
    fake.answer(["uv", "run"], Completed(1, "short"))
    fake.answer(["uv", "run", "skein", "config"], Completed(0, "{}"))
    assert fake.run(["uv", "run", "skein", "config", "drivers.model"], tmp_path).stdout == "{}"
    assert fake.run(["uv", "run", "skein", "check"], tmp_path) == Completed(1, "short")
    assert fake.run(["uv", "add", "x"], tmp_path) == Completed(0)
    assert fake.calls[0] == (["uv", "run", "skein", "config", "drivers.model"], tmp_path)
    assert fake.commands[2] == ["uv", "add", "x"]


def test_fake_runner_which() -> None:
    assert FakeRunner().which("uv") is not None
    assert FakeRunner(found={}).which("uv") is None


def test_subprocess_runner_runs_for_real(tmp_path: Path) -> None:
    real = SubprocessRunner()
    done = real.run(["python3", "-c", "import sys; print('out'); sys.exit(3)"], tmp_path)
    assert (done.code, done.stdout) == (3, "out\n")
    assert real.which("python3") is not None


def test_a_shown_command_writes_to_the_terminal(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    done = SubprocessRunner().show(["python3", "-c", "print('out')"], tmp_path)
    assert done == Completed(0)
    assert capfd.readouterr().out == "out\n"


def test_the_commands_use_the_replaceable_runner(fake_runner: FakeRunner) -> None:
    assert runner.get() is fake_runner  # what conftest put in place of uv
    default = subprocess.run(
        [
            sys.executable,
            "-c",
            "from skein_tools import runner; print(type(runner.get()).__name__)",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert default.stdout.strip() == SubprocessRunner.__name__
