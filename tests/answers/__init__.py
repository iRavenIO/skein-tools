"""Recorded answers of `skein config drivers.<binding> --json`, made with no keys set."""

from __future__ import annotations

from pathlib import Path

from skein_tools.runner import Completed, FakeRunner

HERE = Path(__file__).parent


def config_answer(binding: str, recorded: str) -> Completed:
    """The answer recorded for the driver `recorded` (files, search, anthropic, openai,
    minimax), as `drivers.<binding>` gives it."""
    text = (HERE / f"config_{recorded}.json").read_text()
    text = text.replace("ENV_BINDING", binding.upper()).replace("BINDING", binding)
    return Completed(2 if '"C003"' in text else 0, text)


def script_config(fake: FakeRunner, binding: str, recorded: str) -> None:
    fake.answer(
        ["uv", "run", "skein", "config", f"drivers.{binding}", "--json"],
        config_answer(binding, recorded),
    )
