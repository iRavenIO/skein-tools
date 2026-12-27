"""What every `skein add` command does: find the project and `uv`, and install a package."""

from __future__ import annotations

from pathlib import Path

from skein import look

from skein_tools import runner, shown
from skein_tools.project import Changes, find_project
from skein_tools.shown import NO_PROJECT, NO_UV, Refusal


def fail(what: str, refusal: Refusal) -> int:
    return shown.fail(f"add {what}", refusal)


def by_hand(what: str, reason: object, text: str) -> int:
    """The tables cannot be added without a change of something else: the person does it."""
    shown.fail_with_lines(
        f"add {what}",
        Refusal(
            f"cannot edit skein.toml ({reason}); add this yourself",
            "The file has a table of this kind in a form that the command cannot add to.",
            "Copy what is needed from these lines into the file:",
        ),
    )
    err = look.err()
    shown.gap(err)
    err.write(text.rstrip("\n") if err.person else f"\n{text}")
    return 2


def project_and_uv(what: str) -> Path | int:
    project = find_project(Path.cwd())
    if project is None:
        return fail(what, NO_PROJECT)
    if runner.get().which("uv") is None:
        return fail(what, NO_UV)
    return project


def uv_add(project: Path, args: list[str], changes: Changes, what: str) -> bool:
    ended = shown.run(args, project)
    changes.ran(args, ended.code)
    if ended.code != 0:
        why = "The package is not installed, so the project was not changed for it."
        shown.failed_run(f"add {what}", args, ended, changes, why, shown.AGAIN)
    return ended.code == 0
