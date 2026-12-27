"""`skein upgrade` (docs/commands.md · upgrade)."""

from __future__ import annotations

from pathlib import Path

import pytest
from skein.cli import main

from skein_tools.catalog import VERSIONS
from skein_tools.runner import Completed, FakeRunner

GH = "git+https://github.com/iRavenIO/"
PYPROJECT = f"""\
[project]
name = "demo"
version = "0.1.0"
dependencies = [
  "requests>=2",
  "skein-core @ {GH}Skein@main",
  "skein_steps.data @ {GH}skein-steps@main#subdirectory=packages/data",
  "skeinforge>=1",
]

[dependency-groups]
dev = ["pytest", "skein-tools @ {GH}skein-tools@main", {{ include-group = "other" }}]
other = []
"""
OLD, NEW = "a" * 40, "b" * 40
LOCK = ["uv", "lock"]
NAMES = ("skein-core", "skein-steps-data", "skein-tools")
UPGRADE = [
    *LOCK,
    *(part for name in NAMES for part in ("--upgrade-package", name)),
]


def locked(name: str, version: str, commit: str) -> str:
    url = f"https://github.com/iRavenIO/{name}?branch=main#{commit}"
    return f'[[package]]\nname = "{name}"\nversion = "{version}"\nsource = {{ git = "{url}" }}\n\n'


def lock_text(version: str, commit: str) -> str:
    text = 'version = 1\n\n[[package]]\nname = "demo"\nsource = { virtual = "." }\n\n'
    text += locked("skein-core", version, commit)
    return text + locked("skein-steps-data", "0.3.0", OLD) + locked("skein-tools", "0.1.0", OLD)


class LockingRunner(FakeRunner):
    """`uv lock` writes `text` to `uv.lock`, as the real one does."""

    text = lock_text("0.6.0", NEW)

    def run(self, args: list[str], cwd: Path) -> Completed:
        if args[:2] == LOCK:
            (cwd / "uv.lock").write_text(self.text)
        return super().run(args, cwd)


@pytest.fixture
def uv(project: Path, monkeypatch: pytest.MonkeyPatch) -> LockingRunner:
    (project / "pyproject.toml").write_text(PYPROJECT)
    (project / "uv.lock").write_text(lock_text("0.5.8", OLD))
    fake = LockingRunner()
    monkeypatch.setattr("skein_tools.runner.RUNNER", fake)
    return fake


def test_every_skein_package_is_upgraded_in_one_call_then_synced(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["upgrade"]) == 0
    assert uv.commands == [UPGRADE, ["uv", "sync"]]
    assert all(cwd == project for _, cwd in uv.calls)
    out = capsys.readouterr().out
    before, after = out.split("after:")
    assert f"skein-core  0.5.8  {OLD[:8]}" in before
    assert f"skein-core  {OLD[:8]} -> {NEW[:8]}  0.5.8 -> 0.6.0" in after
    assert "skein-tools  unchanged" in after
    assert "~ uv.lock" in after and "ran: uv sync" in after
    assert "next: uv run skein check" in after


def test_a_new_commit_with_the_same_version(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    uv.text = lock_text("0.5.8", NEW)
    assert main(["upgrade"]) == 0
    line = next(x for x in capsys.readouterr().out.splitlines() if NEW[:8] in x)
    assert line.strip() == f"skein-core  {OLD[:8]} -> {NEW[:8]}"


def test_a_package_that_only_the_lock_has_goes_along(project: Path, uv: LockingRunner) -> None:
    lock = project / "uv.lock"
    lock.write_text(lock.read_text() + locked("skein-drivers-files", "0.3.0", OLD))
    assert main(["upgrade"]) == 0
    assert uv.commands[0] == [*UPGRADE, "--upgrade-package", "skein-drivers-files"]


def test_the_project_itself_is_not_a_package_to_upgrade(project: Path, uv: LockingRunner) -> None:
    (project / "pyproject.toml").write_text(PYPROJECT.replace('"demo"', '"skein-demo"'))
    lock = project / "uv.lock"
    lock.write_text(lock.read_text().replace('"demo"', '"skein-demo"'))
    assert main(["upgrade"]) == 0
    assert uv.commands[0] == UPGRADE


def test_dry_run_prints_the_commands_and_calls_nothing(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    before = (project / "uv.lock").read_bytes()
    assert main(["upgrade", "--dry-run"]) == 0
    assert uv.calls == []
    assert (project / "uv.lock").read_bytes() == before
    out = capsys.readouterr().out
    assert " ".join(UPGRADE) in out and "uv sync" in out and OLD[:8] in out


@pytest.mark.parametrize("failing", [["uv", "lock"], ["uv", "sync"]], ids=lambda c: c[1])
def test_a_failing_uv_leaves_the_lock_file_as_it_was(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str], failing: list[str]
) -> None:
    lock = project / "uv.lock"
    lock.write_bytes(lock.read_bytes() + b"# \xc3\xa9\r\n")  # bytes, not lines
    before = lock.read_bytes()
    uv.answer(failing, Completed(1, "", "error: conflicting URLs"))
    assert main(["upgrade"]) == 2
    assert lock.read_bytes() == before
    err = capsys.readouterr().err
    assert " ".join(failing) in err and "conflicting URLs" in err
    assert "uv.lock was not changed" in err
    assert (["uv", "sync"] in uv.commands) is (failing[1] == "sync")


def test_a_failure_without_a_lock_file_leaves_none(project: Path, uv: LockingRunner) -> None:
    (project / "uv.lock").unlink()
    uv.answer(LOCK, Completed(1, "", "no network"))
    assert main(["upgrade"]) == 2
    assert not (project / "uv.lock").exists()


def test_the_lock_file_of_a_workspace_is_the_one_kept(
    project: Path, uv: LockingRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = project.parent
    (root / "pyproject.toml").write_text('[tool.uv.workspace]\nmembers = ["demo"]\n')
    (project / "uv.lock").rename(root / "uv.lock")
    before = (root / "uv.lock").read_bytes()

    def run(args: list[str], cwd: Path) -> Completed:
        (root / "uv.lock").write_text("broken")
        return Completed(1, "", "no")

    monkeypatch.setattr(uv, "run", run)
    assert main(["upgrade"]) == 2
    assert (root / "uv.lock").read_bytes() == before


def test_what_it_cannot_do_is_exit_2(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    uv.found["uv"] = None
    assert main(["upgrade"]) == 2
    assert "skein-tools needs uv" in capsys.readouterr().err
    uv.found["uv"] = "uv"
    (project / "pyproject.toml").write_text('[project]\nname = "demo"\n')
    (project / "uv.lock").unlink()
    assert main(["upgrade"]) == 2
    assert "no Skein package" in capsys.readouterr().err
    (project / "pyproject.toml").unlink()
    assert main(["upgrade"]) == 2
    assert "no pyproject.toml" in capsys.readouterr().err
    (project / "skein.toml").unlink()
    assert main(["upgrade"]) == 2
    assert "no skein.toml here or above" in capsys.readouterr().err
    assert uv.calls == []


WITH = ["uv", "run", "skein", "migrate", "with"]
REQUIRES = ["uv", "run", "skein", "migrate", "requires"]
NOTHING = Completed(0, "nothing to do: the project has the forms of today\n")


def test_the_migrations_of_the_new_core_run_after_the_upgrade(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    uv.text = lock_text("0.7.0", NEW)
    uv.answer(WITH, Completed(0, "changed flows/a.skein: line 4\n"))
    uv.answer(REQUIRES, NOTHING)
    assert main(["upgrade"]) == 0
    assert uv.commands == [UPGRADE, ["uv", "sync"], WITH, REQUIRES]
    assert all(cwd == project for _, cwd in uv.calls)
    out = capsys.readouterr().out
    assert "skein migrate with:\n  changed flows/a.skein: line 4" in out
    assert "skein migrate requires:\n  nothing to do" in out
    assert "ran: uv run skein migrate with" in out
    assert "next: uv run skein check" in out


def test_a_core_without_the_migrations_is_not_asked_for_them(
    project: Path, uv: LockingRunner
) -> None:
    uv.text = lock_text("0.6.1", NEW)  # a requirement that names an old tag stays there
    assert main(["upgrade"]) == 0
    assert uv.commands == [UPGRADE, ["uv", "sync"]]


def test_what_a_migration_leaves_is_shown_and_the_upgrade_stays(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    uv.text = lock_text("0.10.0", NEW)
    uv.answer(WITH, Completed(2, "not changed: flows/a.skein:4: two WITH lines\n"))
    uv.answer(REQUIRES, NOTHING)
    assert main(["upgrade"]) == 1
    assert uv.commands[-1] == REQUIRES  # the second one runs all the same
    assert (project / "uv.lock").read_text() == uv.text
    done = capsys.readouterr()
    assert "not changed: flows/a.skein:4: two WITH lines" in done.out
    assert "by hand" in done.err and "uv run skein migrate with" in done.err
    assert "skein-core  aaaaaaaa -> bbbbbbbb" in done.out


def test_a_migration_that_breaks_shows_its_message(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    uv.text = lock_text("0.7.0", NEW)
    uv.answer(WITH, Completed(4, "", "Traceback: broken"))
    assert main(["upgrade"]) == 1
    assert "Traceback: broken" in capsys.readouterr().out


def test_git_addresses_move_to_the_names_on_pypi(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    index = 'source = { registry = "https://pypi.org/simple" }\n\n'
    uv.text = "version = 1\n\n" + "".join(
        f'[[package]]\nname = "{name}"\nversion = "0.11.0"\n{index}' for name in NAMES
    )
    assert main(["upgrade"]) == 0
    text = (project / "pyproject.toml").read_text()
    assert "git+" not in text and '"skein_steps.data"' in text
    assert f'"skein-core>={VERSIONS["skein-core"]}"' in text
    out = capsys.readouterr().out
    assert "moves from a git address to PyPI: skein-core, skein-steps-data, skein-tools" in out
    assert "~ pyproject.toml" in out
    assert f"skein-core  {OLD[:8]} -> no commit  0.5.8 -> 0.11.0" in out


def test_a_move_that_uv_refuses_changes_nothing(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    uv.answer(LOCK, Completed(1, "", "error: no version of skein-core"))
    assert main(["upgrade"]) == 2
    assert (project / "pyproject.toml").read_text() == PYPROJECT
    assert "pyproject.toml is also as it was" in capsys.readouterr().err


def test_dry_run_names_the_move_and_writes_nothing(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["upgrade", "--dry-run"]) == 0
    assert (project / "pyproject.toml").read_text() == PYPROJECT
    assert "would move from a git address to PyPI: skein-core" in capsys.readouterr().out


def test_dry_run_names_the_migrations(
    project: Path, uv: LockingRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["upgrade", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert " ".join(WITH) in out and " ".join(REQUIRES) in out
    assert uv.calls == []


def test_the_core_has_the_migrations_and_they_change_a_flow(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The commands that `skein upgrade` starts, on the core of this repository."""
    flow = project / "flows" / "a.skein"
    flow.parent.mkdir()
    flow.write_text("FLOW: A\n\n  @needs:gpu\n  WHEN ask {input.q}\n    WITH model = model_fast\n")
    for args in (WITH, REQUIRES):
        assert main(args[3:]) == 0
    text = flow.read_text()
    assert "    WITH [model_fast]\n" in text and "    REQUIRES [gpu]\n" in text
    assert "@needs" not in text
    capsys.readouterr()
    assert main(WITH[3:]) == 0
    assert "nothing to do" in capsys.readouterr().out
