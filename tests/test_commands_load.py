"""The commands of skein-tools are added to `skein` (T1.1)."""

from __future__ import annotations

import pytest
from skein.cli import main


def test_skein_help_lists_init_make_and_add(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--help"])
    assert stopped.value.code == 0
    captured = capsys.readouterr()
    choices = captured.out[captured.out.index("{") : captured.out.index("}")]
    assert {"init", "make", "add"} <= set(choices.strip("{").split(","))
    assert "is not added" not in captured.err
