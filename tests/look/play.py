"""Run `skein` as a case wants it: with the case's stand-in for `uv`, `docker` and `git`."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from skein.cli import main
from skein.look import screen

from skein_tools import requirements, runner, shown
from tests.look.capture import FOLDER, made_up, runner_of
from tests.look.cases import BY_NAME


def _show_as_made_up(folder: Path) -> None:
    """Replace the folder of the run in every text before its length counts: where it is broken
    into lines, cut, or written as a command to copy."""

    def before(owner: Any, name: str, at: int) -> None:
        inner = getattr(owner, name)

        def outer(*args: Any) -> Any:
            return inner(*args[:at], made_up(args[at], folder), *args[at + 1 :])

        setattr(owner, name, outer)

    before(screen, "fold", 0)
    before(screen.Screen, "fit", 1)
    before(shown._Page, "command", 1)


def play(name: str) -> None:
    if FOLDER in os.environ:
        _show_as_made_up(Path(os.environ[FOLDER]))
    runner.RUNNER = runner_of(BY_NAME[name])
    requirements.on_pypi = lambda package: True  # type: ignore[assignment]  # as in conftest.py
    sys.exit(main(sys.argv[1:]))
