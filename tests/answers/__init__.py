"""Recorded answers of `skein config drivers.<binding> --json`, made with no keys set."""

from __future__ import annotations

import contextlib
import io
from pathlib import Path

from skein.cli import main

from skein_tools.runner import Completed, FakeRunner

HERE = Path(__file__).parent


def config_answer(binding: str, recorded: str) -> Completed:
    """The answer recorded for the driver `recorded` (files, search, anthropic, openai,
    minimax), as `drivers.<binding>` gives it."""
    text = (HERE / f"config_{recorded}.json").read_text()
    text = text.replace("ENV_BINDING", binding.upper()).replace("BINDING", binding)
    return Completed(2 if '"C003"' in text else 0, text)


def installed_config(root: Path, address: str, use: str) -> Completed:
    """What `skein config <address> --json` answers for the installed class `use`."""
    probe = root / "probe"
    probe.mkdir(exist_ok=True)
    (probe / "skein.toml").write_text(f'[{address}]\nuse = "{use}"\n')
    out = io.StringIO()
    with contextlib.chdir(probe), contextlib.redirect_stdout(out):
        code = main(["config", address, "--json"])
    return Completed(code, out.getvalue())


def script_config(fake: FakeRunner, binding: str, recorded: str) -> None:
    fake.answer(
        ["uv", "run", "skein", "config", f"drivers.{binding}", "--json"],
        config_answer(binding, recorded),
    )
