"""A run in parts is the same run as a whole one. No CI runs here: `ci_sim.py` runs the jobs of
`skein ci init --level 2`, each in a fresh copy of the project at a path of its own. A job sees
only the secrets that the file gives it."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from skein.cli import main
from skein.env.config import ExecutorInstance
from skein.executors.inline import InlineExecutor

from tests.ci_project import SECRET, project_files
from tests.ci_sim import NOT_COPIED, PLATFORMS, Ci, environment, inside

THREE = 'FLOW: One\n  GIVEN note "a"\n    AS [first]\n  WHEN note "b"\n  THEN ask "c"\n'
FAILS = 'FLOW: One\n  GIVEN note "a"\n  WHEN need flag\n  THEN ask "c"\n'
WAITS = 'FLOW: One\n  GIVEN note "a"\n  WAIT until approved\n  THEN ask "c"\n'
TWO = 'FLOW: Zwei Wörter und "mehr"\n  GIVEN note "große Post"\n  THEN send "über alles"\n'
QUOTES = (
    'FLOW: One\n  GIVEN quote\n    AS [first]\n  THEN send "große Post"\n'
    '    ONCE PER {first.value}\n    AS [sent]\n  THEN ask "c"\n'
)

WHOLE: dict[tuple[str, ...], dict[str, Any]] = {}  # each whole run once for both platforms
BOTH = pytest.mark.parametrize("provider", ["github", "gitlab"])


class InThisProcess(InlineExecutor):
    """The `local` executor of the test process: no process for each step. The pipelines that
    run `skein` as a program keep the real one."""

    def __init__(self, config: ExecutorInstance | None = None) -> None:
        super().__init__(None, config)


@pytest.fixture(autouse=True)
def quick_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("skein.executors.local.LocalExecutor", InThisProcess)


def pipeline(project: Path, tmp: Path, provider: str, real: bool = False) -> Ci:
    assert main(["ci", "init", provider, "--level", "2", "--force"]) == 0
    return PLATFORMS[provider](project, tmp / f"ci-{provider}", real)


def seen(folder: Path, bin_folder: Path, flow: str = "flows/one.skein") -> dict[str, Any]:
    """What `skein show` says of the run of `flow` in `folder`, without times and paths."""
    env = environment(bin_folder, {SECRET: "a-key"})
    ids = sorted(p.name for p in (folder / ".runs").iterdir() if p.name != "once")
    for run in ids:
        code, out, err = inside(folder, env, ["show", run, "--json"])
        assert code == 0, err
        data = json.loads(out)
        if data["feature"].endswith(flow):
            lines = [(e["line"], e["key"], e["status"], e["outputs"]) for e in data["executions"]]
            once = sorted(p.name for p in (folder / ".runs/once").glob("*.json"))
            return {
                "status": data["status"],
                "exit": data["exit_status"],
                "lines": lines,
                "once": once,
            }
    raise AssertionError(f"no run of {flow} in {folder}")


def whole(project: Path, ci: Ci, flow: str = "flows/one.skein") -> dict[str, Any]:
    key = ((project / flow).read_text(encoding="utf-8"), flow, str((project / "flag").exists()))
    if key not in WHOLE:
        folder = ci.root / f"whole-{Path(flow).stem}" / "checkout"
        shutil.copytree(project, folder, ignore=NOT_COPIED)
        inside(folder, environment(ci.bin, {SECRET: "a-key"}), ["run", flow])
        WHOLE[key] = seen(folder, ci.bin, flow)
    return WHOLE[key]


@BOTH
def test_all_pass_as_programs(project: Path, tmp_path: Path, provider: str) -> None:
    project_files(project, THREE)
    ci = pipeline(project, tmp_path, provider, real=True)
    ci.all()
    assert set(ci.result.values()) == {"success"}, ci.log
    end = ci.folder["one-end"]
    assert seen(end, ci.bin) == whole(project, ci)
    assert list((end / "out").iterdir())


@BOTH
def test_a_failed_part_stops_the_later_ones_and_end_gives_the_status(
    project: Path, tmp_path: Path, provider: str
) -> None:
    project_files(project, FAILS)
    ci = pipeline(project, tmp_path, provider)
    ci.all()
    assert list(ci.result.values()) == ["success", "failure", "skipped", "failure"], ci.log
    found = seen(ci.folder["one-end"], ci.bin)
    assert found["status"] == "failed" and found["exit"] == 1
    assert found == whole(project, ci)


@BOTH
def test_a_job_that_is_run_again(project: Path, tmp_path: Path, provider: str) -> None:
    project_files(project, FAILS)
    ci = pipeline(project, tmp_path, provider)
    ci.all()
    assert ci.result["one-2-need"] == "failure"
    (ci.project / "flag").write_text("now it is there")
    for name in list(ci.jobs)[1:]:
        ci.run(name)
    assert set(ci.result.values()) == {"success"}, ci.log
    assert seen(ci.folder["one-end"], ci.bin) == whole(project, ci)
    ci.run("one-2-need")  # a job that passed, once more
    assert ci.result["one-2-need"] == "success", ci.log["one-2-need"]


@BOTH
def test_a_job_whose_install_fails_is_red_and_end_still_reads_the_run(
    project: Path, tmp_path: Path, provider: str
) -> None:
    project_files(project, THREE)
    ci = pipeline(project, tmp_path, provider)
    ci.sync_fails = {"one-2-note"}
    ci.all()
    assert list(ci.result.values()) == ["success", "failure", "skipped", "failure"], ci.log
    assert "is still paused" in ci.log["one-end"]


@BOTH
def test_a_flow_that_waits_for_an_approval(project: Path, tmp_path: Path, provider: str) -> None:
    project_files(project, WAITS)
    ci = pipeline(project, tmp_path, provider)
    ci.all()
    assert set(ci.result.values()) == {"success"}, ci.log
    assert "waiting" in ci.log["one-2-until"]
    assert seen(ci.folder["one-end"], ci.bin) == whole(project, ci)


@BOTH
def test_two_flows_and_names_with_spaces_and_other_letters(
    project: Path, tmp_path: Path, provider: str
) -> None:
    (project_files(project, THREE) / "two.skein").write_text(TWO, encoding="utf-8")
    ci = pipeline(project, tmp_path, provider)
    ci.all()
    assert set(ci.result.values()) == {"success"}, ci.log
    for flow in ("one", "two"):
        path = f"flows/{flow}.skein"
        assert seen(ci.folder[f"{flow}-end"], ci.bin, path) == whole(project, ci, path)


@BOTH
def test_a_value_with_quotes_in_a_key_of_once(project: Path, tmp_path: Path, provider: str) -> None:
    project_files(project, QUOTES)
    ci = pipeline(project, tmp_path, provider)
    ci.all()
    assert set(ci.result.values()) == {"success"}, ci.log
    found = seen(ci.folder["one-end"], ci.bin)
    assert found == whole(project, ci) and len(found["once"]) == 1
    assert not list(ci.root.rglob("pwned")) and not os.path.exists("pwned")


@BOTH
def test_with_a_remote_store_the_run_goes_on_with_no_artifact(
    project: Path, tmp_path: Path, provider: str
) -> None:
    project_files(project, THREE)
    toml = project / "skein.toml"
    toml.write_text(toml.read_text() + f'\n[store]\nurl = "memory://{tmp_path.name}"\n')
    ci = pipeline(project, tmp_path, provider)
    ci.all()
    assert set(ci.result.values()) == {"success"}, ci.log
    assert not list(ci.root.rglob("*.tar")) and "Run passed" in ci.log["one-3-ask"]
    assert "passed" in ci.log["one-end"]
