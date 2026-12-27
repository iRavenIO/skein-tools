"""The commands of skein-tools are added to `skein` (T1.1)."""

from __future__ import annotations

import pytest
from skein.cli import main


def test_skein_help_lists_the_commands(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--help"])
    assert stopped.value.code == 0
    captured = capsys.readouterr()
    choices = captured.out[captured.out.index("{") : captured.out.index("}")]
    assert {"init", "make", "add", "upgrade", "ci", "image", "doctor"} <= set(
        choices.strip("{").split(",")
    )
    assert "is not added" not in captured.err
