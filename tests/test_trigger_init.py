"""`skein trigger init` (T3.4, docs/commands.md · trigger init)."""

from __future__ import annotations

import importlib
import json
from collections.abc import Mapping
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any

import pytest
import yaml
from skein import Skein
from skein.api.triggers import TriggerFiles
from skein.cli import main
from skein.model.plan import Problem
from skein.sdk.triggers import StartLine

from skein_tools import catalog
from skein_tools.runner import FakeRunner

CRONTAB = "deploy/skein.crontab"
GITLAB = ".gitlab/skein.gitlab-ci.yml"
GITHUB = ".github/workflows/skein-daily.yml"
RECORD = ".skein-triggers.json"
STEP = '''\
from skein import Result, given


@given("the text {text}")
def text(ctx, text: str) -> Result:
    """Give the text."""
    return Result(0, {"value": text})
'''
START_STEP = '''\
from skein import Result, Start


class Bell(Start):
    """The flow starts when the bell rings."""

    pattern = "when the bell rings"
    params = {}

    def run(self, ctx) -> Result:
        return Result(0)
'''


def flow(root: Path, name: str, start: str = "") -> Path:
    path = root / "flows" / f"{name}.skein"
    path.parent.mkdir(exist_ok=True)
    line = f"  START {start}\n\n" if start else ""
    path.write_text(f"FLOW: {name}\n\n{line}  GIVEN the text hello\n")
    return path


@pytest.fixture
def shop(project: Path) -> Path:
    (project / "skein.toml").write_text(
        '[project]\nname = "shop"\n\n[skein]\nflows = "flows/"\n\n[use]\nsteps = ["steps/"]\n'
    )
    (project / "steps").mkdir()
    (project / "steps" / "text.py").write_text(STEP)
    flow(project, "daily", "every day at 07:30")
    flow(project, "by_hand")
    return project


def tree(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): p.read_text()
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def test_every_installed_writer_is_asked(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    before = tree(shop)
    assert main(["trigger", "init"]) == 0
    after = tree(shop)
    assert set(after) - set(before) == {CRONTAB, GITLAB, GITHUB, RECORD}
    assert {path: after[path] for path in before} == before
    assert {p: after[p] for p in (CRONTAB, GITLAB, GITHUB)} == dict(Skein(shop).triggers())
    assert "30 7 * * *" in after[CRONTAB] and "flows/by_hand.skein" not in after[CRONTAB]
    assert "skein flows/daily.skein" in yaml.safe_load(after[GITLAB])
    out = capsys.readouterr().out
    for path in (CRONTAB, GITLAB, GITHUB, RECORD):
        assert f"+ {path}\n" in out
    assert not fake_runner.calls


@pytest.mark.parametrize(
    "args",
    [
        ["--writer", "crontab", "gitlab-ci"],
        ["--writer", "crontab", "--writer", "gitlab-ci"],
    ],
)
def test_only_the_writers_that_are_named(shop: Path, args: list[str]) -> None:
    assert main(["trigger", "init", *args]) == 0
    assert (shop / CRONTAB).is_file() and (shop / GITLAB).is_file()
    assert not (shop / ".github").exists()


def test_print_shows_the_files_and_writes_nothing(
    shop: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = tree(shop)
    assert main(["trigger", "init", "--writer", "crontab", "--print"]) == 0
    assert tree(shop) == before
    out = capsys.readouterr().out
    assert f"+ {CRONTAB}\n" in out and Skein(shop).triggers(["crontab"])[CRONTAB] in out
    assert RECORD not in out


def test_again_changes_nothing(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["trigger", "init"]) == 0
    before = tree(shop)
    capsys.readouterr()
    assert main(["trigger", "init"]) == 0
    assert tree(shop) == before
    out = capsys.readouterr().out
    assert "up to date" in out and "+ " not in out and "~ " not in out


def test_again_updates_what_it_wrote(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (shop / "deploy").mkdir()
    (shop / "deploy" / "notes.md").write_text("mine\n")
    assert main(["trigger", "init"]) == 0
    flow(shop, "daily", "every day at 09:00")
    capsys.readouterr()
    assert main(["trigger", "init"]) == 0
    assert "0 9 * * *" in (shop / CRONTAB).read_text()
    assert (shop / "deploy" / "notes.md").read_text() == "mine\n"
    out = capsys.readouterr().out
    assert f"~ {CRONTAB}\n" in out and "+ " not in out


def test_one_writer_keeps_the_record_of_the_others(shop: Path) -> None:
    assert main(["trigger", "init"]) == 0
    flow(shop, "daily", "every day at 09:00")
    assert main(["trigger", "init", "--writer", "crontab"]) == 0
    assert set(json.loads((shop / RECORD).read_text())["files"]) == {CRONTAB, GITLAB, GITHUB}
    assert main(["trigger", "init"]) == 0
    assert "0 9 * * *" in (shop / GITHUB).read_text()


def test_a_file_of_somebody_else_is_kept(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (shop / "deploy").mkdir()
    (shop / CRONTAB).write_text("0 0 * * * backup\n")
    before = tree(shop)
    assert main(["trigger", "init"]) == 2
    assert tree(shop) == before  # not the other files either
    err = capsys.readouterr().err
    assert CRONTAB in err and "--force" in err and GITHUB not in err


def test_a_file_that_was_edited_is_kept(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["trigger", "init"]) == 0
    path = shop / GITHUB
    path.write_text(path.read_text() + "# a secret of ours\n")
    flow(shop, "daily", "every day at 09:00")
    before = tree(shop)
    assert main(["trigger", "init"]) == 2
    assert tree(shop) == before
    assert GITHUB in capsys.readouterr().err
    assert main(["trigger", "init", "--force"]) == 0
    assert "a secret of ours" not in path.read_text() and "0 9 * * *" in path.read_text()


def test_other_line_ends_are_no_edit(shop: Path) -> None:
    assert main(["trigger", "init", "--writer", "crontab"]) == 0
    path = shop / CRONTAB
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert main(["trigger", "init", "--writer", "crontab"]) == 0


@pytest.mark.parametrize("args", [[], ["--writer", "gitlab-ci"]])
def test_a_file_that_no_line_asks_for_any_more_is_named(
    shop: Path, capsys: pytest.CaptureFixture[str], args: list[str]
) -> None:
    assert main(["trigger", "init"]) == 0
    flow(shop, "daily")
    before = tree(shop)
    capsys.readouterr()
    assert main(["trigger", "init", *args]) == 0
    assert tree(shop) == before  # it still starts the flow, so a person must remove it
    out = capsys.readouterr().out
    for path in (CRONTAB, GITLAB, GITHUB):
        assert f"  {path}\n" in out
    assert "no START line asks for" in out
    for path in (CRONTAB, GITLAB, GITHUB):
        (shop / path).unlink()
    assert main(["trigger", "init", *args]) == 0
    assert "asks for" not in capsys.readouterr().out


def test_a_project_without_a_start_line(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    flow(shop, "daily")
    before = tree(shop)
    assert main(["trigger", "init"]) == 0
    assert tree(shop) == before
    assert "nothing to write" in capsys.readouterr().out


def test_a_line_that_no_writer_accepts(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    flow(shop, "odd", "every 7 minutes")
    (shop / "steps" / "bell.py").write_text(START_STEP)
    flow(shop, "bell", "when the bell rings")
    assert main(["trigger", "init"]) == 1
    assert "flows/daily.skein" in (shop / CRONTAB).read_text()  # the others are written
    err = capsys.readouterr().err
    assert "flows/odd.skein:3" in err and "every 7 minutes" in err and "divides an hour" in err
    assert "flows/bell.skein:3" in err and "when the bell rings" in err
    assert "uv add" not in err


def test_the_start_steps_of_the_step_packages(
    shop: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    toml = shop / "skein.toml"
    packages = '"steps/", "skein-steps-github", "skein-steps-gitlab"'
    toml.write_text(toml.read_text().replace('"steps/"', packages))
    flow(shop, "daily")
    flow(shop, "review", "when a merge request is opened in my-group/shop")
    flow(shop, "greet", "when a pull request is opened in me/shop")
    assert main(["trigger", "init"]) == 0
    assert "skein flows/review.skein" in yaml.safe_load((shop / GITLAB).read_text())
    assert "pull_request" in (shop / ".github/workflows/skein-greet.yml").read_text()
    assert not (shop / "deploy").exists()
    out = capsys.readouterr().out
    greet = "  flows/greet.skein (github-actions does)\n"
    review = "  flows/review.skein (gitlab-ci does)\n"
    assert f"crontab does not start:\n{greet}{review}" in out
    assert f"github-actions does not start:\n{review}" in out
    assert f"gitlab-ci does not start:\n{greet}" in out


@pytest.mark.parametrize("args", [[], ["--print"]])
def test_a_flow_that_the_chosen_writer_does_not_start(
    shop: Path, capsys: pytest.CaptureFixture[str], args: list[str]
) -> None:
    flow(shop, "often", "every 2 minutes")  # GitHub starts a schedule every 5 minutes at most
    assert main(["trigger", "init", "--writer", "github-actions", *args]) == 1
    assert (shop / GITHUB).is_file() == (not args)  # the other flow is written
    out, err = capsys.readouterr()
    assert f"+ {GITHUB}\n" in out
    assert "github-actions does not start" in err and "  flows/often.skein (crontab, " in err
    assert "flows/daily.skein" not in err and "flows/by_hand.skein" not in err


def test_a_chosen_writer_that_starts_no_flow(
    shop: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    flow(shop, "daily", "every 2 minutes")
    before = tree(shop)
    assert main(["trigger", "init", "--writer", "github-actions"]) == 1
    assert tree(shop) == before
    out, err = capsys.readouterr()
    assert "nothing to write" in out
    assert "  flows/daily.skein (crontab, " in err


@pytest.mark.parametrize("args", [[], ["--writer", "crontab", "github-actions"]])
def test_a_flow_that_only_some_of_the_writers_start(
    shop: Path, capsys: pytest.CaptureFixture[str], args: list[str]
) -> None:
    flow(shop, "often", "every 2 minutes")
    assert main(["trigger", "init", *args]) == 0  # crontab starts it
    out, err = capsys.readouterr()
    assert "github-actions does not start:\n  flows/often.skein (crontab" in out
    assert "crontab does not start" not in out and "flows/daily.skein (" not in out
    assert not err


def test_a_line_that_nobody_accepts_is_listed_once(
    shop: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    flow(shop, "odd", "every 7 minutes")
    assert main(["trigger", "init", "--writer", "github-actions"]) == 1
    out, err = capsys.readouterr()
    assert "flows/odd.skein" not in out and err.count("flows/odd.skein") == 1
    assert "no installed writer starts" in err and "does not start" not in err


def answer(monkeypatch: pytest.MonkeyPatch, *steps: str) -> None:
    """`Skein.triggers` refuses a line of each of these steps."""
    refused = tuple(StartLine("flows/a.skein", "opened", {}, step) for step in steps)
    problems = tuple(Problem("R011", f"nobody accepts {step}", None, "a hint") for step in steps)
    files: Mapping[str, str] = {}
    monkeypatch.setattr(
        Skein, "triggers", lambda *_: TriggerFiles(files, refused=refused, problems=problems)
    )


def test_the_package_that_would_accept_a_line(
    shop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answer(monkeypatch, "skein_steps_gitlab.merge_request_opened:MergeRequestOpened")
    monkeypatch.setattr("skein_tools.trigger.load_triggers", lambda: ({}, {}))
    assert main(["trigger", "init"]) == 1
    err = capsys.readouterr().err
    assert (
        'uv add "skein-drivers-gitlab @ git+https://github.com/iRavenIO/skein-drivers@main'
        '#subdirectory=packages/gitlab"' in err
    )


def test_an_installed_package_is_not_named_again(
    shop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answer(monkeypatch, "skein_steps_github.pull_request_opened:PullRequestOpened")
    assert main(["trigger", "init"]) == 1
    err = capsys.readouterr().err
    assert "uv add" not in err and "a hint" in err


def test_an_unknown_writer(
    shop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    before = tree(shop)
    assert main(["trigger", "init", "--writer", "jenkins"]) == 2
    err = capsys.readouterr().err
    assert "'jenkins'" in err and "crontab, github-actions, gitlab-ci" in err
    assert tree(shop) == before

    def missing(*_: Any) -> TriggerFiles:
        raise ValueError("no trigger writer is named 'gitlab-ci'; installed: crontab")

    monkeypatch.setattr(Skein, "triggers", missing)
    assert main(["trigger", "init", "--writer", "gitlab-ci"]) == 2
    assert 'uv add "skein-drivers-gitlab @ ' in capsys.readouterr().err


def test_a_writer_that_fails_or_a_flow_that_cannot_be_read_writes_nothing(
    shop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    flow(shop, "broken", "when nobody knows this step")
    before = tree(shop)
    assert main(["trigger", "init"]) == 2
    assert tree(shop) == before
    assert "flows/broken.skein:3" in capsys.readouterr().err
    (shop / "flows" / "broken.skein").unlink()
    before = tree(shop)
    problem = Problem("R012", "the trigger writer 'x' cannot be used: no")
    monkeypatch.setattr(
        Skein, "triggers", lambda *_: TriggerFiles({CRONTAB: "x\n"}, problems=(problem,))
    )
    assert main(["trigger", "init"]) == 2
    assert tree(shop) == before
    assert "cannot be used" in capsys.readouterr().err


def test_no_file_outside_the_project(
    shop: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (shop / "deploy").symlink_to(outside)
    assert main(["trigger", "init"]) == 2
    assert not list(outside.iterdir()) and not (shop / GITLAB).exists()
    assert CRONTAB in capsys.readouterr().err


def test_a_record_that_cannot_be_read(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (shop / RECORD).write_text("[]")
    before = tree(shop)
    assert main(["trigger", "init"]) == 2
    assert tree(shop) == before
    assert RECORD in capsys.readouterr().err


@pytest.mark.parametrize("text", [None, "[skein\n", "[skein]\nflow = 1\n"])
def test_without_a_project_that_can_be_read(
    shop: Path, capsys: pytest.CaptureFixture[str], text: str | None
) -> None:
    path = shop / "skein.toml"
    path.unlink() if text is None else path.write_text(text)
    assert main(["trigger", "init"]) == 2
    assert "skein.toml" in capsys.readouterr().err
    assert not (shop / "deploy").exists()


@pytest.mark.parametrize("writer", catalog.WRITERS, ids=lambda w: w.name)
def test_the_catalog_agrees_with_the_installed_writers(writer: catalog.Writer) -> None:
    entry = next(e for e in entry_points(group="skein.triggers") if e.name == writer.name)
    assert entry.dist is not None and entry.dist.name == writer.package
    module = importlib.import_module(entry.value.split(":")[0])
    assert writer.steps == module.STEPS
