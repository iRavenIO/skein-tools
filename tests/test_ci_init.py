"""`skein ci init` (T2.2, docs/commands.md · ci init). No test runs a workflow: the YAML is
parsed, and its shell lines run in bash with a stand-in for uv."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from skein.cli import main

from skein_tools.runner import FakeRunner
from tests.ci_project import SECRET, project_files

GITHUB, GITLAB = ".github/workflows/skein.yml", ".gitlab/skein.yml"
OURS = {"local": GITLAB}


@pytest.fixture(autouse=True)
def features(project: Path) -> Path:
    return project_files(project, 'FLOW: One\n  THEN ask "a"\n')


def load(path: Path) -> Any:
    return yaml.safe_load(path.read_text())


def github_steps(project: Path) -> dict[str, dict[str, Any]]:
    steps = load(project / GITHUB)["jobs"]["skein"]["steps"]
    return {step.get("name", step.get("uses")): step for step in steps}


def test_github_writes_a_workflow(
    project: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["ci", "init", "github"]) == 0
    data = load(project / GITHUB)
    assert set(data[True]) == {"push", "pull_request"}  # YAML 1.1 reads `on` as true
    assert data["permissions"] == {"contents": "read"}
    assert "permissions" not in data["jobs"]["skein"]
    steps = github_steps(project)
    assert steps["Install"]["run"] == "uv sync"
    assert steps["Check"]["run"] == "uv run skein check"
    assert "uv run skein run flows --all ||" in steps["Run"]["run"]
    assert steps["Run"]["env"] == {SECRET: f"${{{{ secrets.{SECRET} }}}}"}
    assert steps["Export the runs"]["if"] == steps["Keep the runs"]["if"] == "always()"
    assert steps["Keep the runs"]["with"]["path"] == "out/"
    assert (project / GITHUB).read_text().count("${{") == 1
    out = capsys.readouterr().out
    assert f"+ {GITHUB}" in out and SECRET in out and "Settings" in out
    assert fake_runner.calls == []


def test_gitlab_writes_a_job_and_the_include(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["ci", "init", "gitlab"]) == 0
    job = load(project / GITLAB)["skein"]
    assert job["script"] == ["uv sync", "uv run skein check", "uv run skein run flows --all"]
    assert job["allow_failure"] == {"exit_codes": [5]}
    assert job["artifacts"] == {"when": "always", "paths": ["out/"]}
    assert load(project / ".gitlab-ci.yml") == {"include": [OURS]}
    out = capsys.readouterr().out
    assert f"+ {GITLAB}" in out and "+ .gitlab-ci.yml" in out and SECRET in out


@pytest.mark.parametrize(("provider", "name"), [("github", GITHUB), ("gitlab", GITLAB)])
def test_one_feature(project: Path, provider: str, name: str) -> None:
    assert main(["ci", "init", provider, "--flow", "flows/one.skein"]) == 0
    text = (project / name).read_text()
    assert "uv run skein run flows/one.skein" in text and "--all" not in text


def test_a_feature_path_starts_at_the_current_folder(
    project: Path, features: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(features)
    assert main(["ci", "init", "github", "--flow", "one.skein"]) == 0
    assert "skein run flows/one.skein" in (project / GITHUB).read_text()


@pytest.mark.parametrize(
    "name",
    [
        "a b.skein",
        "a;id.skein",
        "$(id).skein",
        "`id`.skein",
        "a'b.skein",
        'a"b.skein',
        "a\nb.skein",
        "a.skein\n",
        "${{ github.token }}.skein",
        "a#b.skein",
        "a: b.skein",
        "a&b.skein",
        "a*.skein",
        "caf\u00e9.skein",
    ],
)
@pytest.mark.parametrize("provider", ["github", "gitlab"])
def test_a_path_with_other_characters_is_refused(
    project: Path,
    features: Path,
    capsys: pytest.CaptureFixture[str],
    provider: str,
    name: str,
) -> None:
    (features / name).write_text("FLOW: X\n")
    assert main(["ci", "init", provider, "--flow", f"flows/{name}"]) == 2
    assert "letters, digits" in capsys.readouterr().err
    assert not (project / ".github").exists() and not (project / ".gitlab").exists()
    assert not (project / ".gitlab-ci.yml").exists()


def test_a_path_that_looks_like_an_option_is_refused(project: Path) -> None:
    (project / "-x.skein").write_text("FLOW: X\n")
    assert main(["ci", "init", "github", "--flow=-x.skein"]) == 2


@pytest.mark.parametrize(
    ("feature", "message"),
    [
        ("flows/none.skein", "no flow file"),
        ("flows", "no flow file"),
        ("skein.toml", "no flow file"),
        ("../other.skein", "outside the project"),
    ],
)
def test_a_feature_that_is_none_is_refused(
    project: Path, capsys: pytest.CaptureFixture[str], feature: str, message: str
) -> None:
    (project.parent / "other.skein").write_text("FLOW: X\n")
    assert main(["ci", "init", "github", "--flow", feature]) == 2
    assert message in capsys.readouterr().err
    assert not (project / GITHUB).exists()


def test_the_features_folder_comes_from_skein_toml_and_is_checked_too(project: Path) -> None:
    (project / "skein.toml").write_text('[skein]\nflows = "flows/main/"\n')
    assert main(["ci", "init", "github"]) == 0
    assert "skein run flows/main --all" in (project / GITHUB).read_text()
    for bad in ("x; id", "../up", "-x"):
        (project / "skein.toml").write_text(f'[skein]\nflows = "{bad}"\n')
        assert main(["ci", "init", "github", "--force"]) == 2


@pytest.mark.parametrize(("provider", "name"), [("github", GITHUB), ("gitlab", GITLAB)])
def test_an_existing_file_needs_force(
    project: Path, capsys: pytest.CaptureFixture[str], provider: str, name: str
) -> None:
    path = project / name
    path.parent.mkdir(parents=True)
    path.write_text("# mine\n")
    assert main(["ci", "init", provider]) == 2
    assert "--force" in capsys.readouterr().err
    assert path.read_text() == "# mine\n"
    assert not (project / ".gitlab-ci.yml").exists()
    assert main(["ci", "init", provider, "--force"]) == 0
    assert "uv run skein check" in path.read_text()
    assert f"~ {name}" in capsys.readouterr().out


def test_the_include_is_added_once(project: Path) -> None:
    assert main(["ci", "init", "gitlab"]) == 0
    before = (project / ".gitlab-ci.yml").read_text()
    assert main(["ci", "init", "gitlab", "--force"]) == 0
    assert (project / ".gitlab-ci.yml").read_text() == before


JOB = "\n# my job\nbuild:\n  script:\n    - !reference [.setup, script]\n    - make   # all\n"


@pytest.mark.parametrize(
    ("include", "others"),
    [
        ("", []),
        ("include:\n  - local: a.yml  # first\n  - template: T.yml\n", 2),
        ("include:\n- local: a.yml\n", 1),
        ("include:\n  # why\n  - a.yml\n", 1),
        ("include:\n  local: a.yml\n  rules:\n    - if: $X\n", 1),
        ("include: a.yml  # one\n", 1),
        ("include: 'a.yml'\n", 1),
        ("include: [a.yml, {local: b.yml}]\n", 2),
        ("include: []\n", 0),
        ("include: {local: a.yml}\n", 1),
    ],
)
def test_an_existing_gitlab_file_is_edited_not_rewritten(
    project: Path, include: str, others: Any
) -> None:
    path = project / ".gitlab-ci.yml"
    path.write_text("stages: [test]\n" + include + JOB)
    assert main(["ci", "init", "gitlab"]) == 0
    text = path.read_text()
    assert text.startswith("stages: [test]\n") and JOB in text
    for comment in re.findall(r"# \w+", include):
        assert comment in text
    found = yaml.safe_load(text.replace("!reference ", ""))["include"]
    assert found.count(OURS) == 1
    assert len(found) == 1 + (others or 0)
    assert main(["ci", "init", "gitlab", "--force"]) == 0
    assert path.read_text() == text


@pytest.mark.parametrize("include", [GITLAB, f"/{GITLAB}", f"{{local: /{GITLAB}}}"])
def test_an_include_written_in_another_way_counts(project: Path, include: str) -> None:
    path = project / ".gitlab-ci.yml"
    path.write_text(f"include: {include}\n")
    assert main(["ci", "init", "gitlab"]) == 0
    assert path.read_text() == f"include: {include}\n"


@pytest.mark.parametrize("text", ["spec: {}\n---\nbuild: {}\n", "a: [\n", "- a\n", "{a: 1}\n"])
def test_a_gitlab_file_it_cannot_edit_is_exit_2_and_nothing_changes(
    project: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    path = project / ".gitlab-ci.yml"
    path.write_text(text)
    assert main(["ci", "init", "gitlab"]) == 2
    assert f"local: {GITLAB}" in capsys.readouterr().err
    assert path.read_text() == text
    assert not (project / GITLAB).exists()


def test_an_include_added_by_hand_to_such_a_file_counts(project: Path) -> None:
    path = project / ".gitlab-ci.yml"
    text = f"spec: {{}}\n---\ninclude:\n  - local: {GITLAB}\n"
    path.write_text(text)
    assert main(["ci", "init", "gitlab"]) == 0
    assert path.read_text() == text and (project / GITLAB).is_file()


def test_it_names_the_features_that_read_an_input(
    project: Path, features: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (features / "one.skein").write_text("FLOW: One\n\n  WHEN greet {input.name}\n")
    assert main(["ci", "init", "github"]) == 0
    out = capsys.readouterr().out
    assert "flows/one.skein" in out and "[inputs.env]" in out


def test_it_says_when_the_project_is_not_the_root_of_the_repository(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project.parent / ".git").mkdir()
    assert main(["ci", "init", "github"]) == 0
    assert "not the root of its git repository" in capsys.readouterr().out


def test_outside_a_project_is_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["ci", "init", "github"]) == 2
    assert "no skein.toml here or above" in capsys.readouterr().err


UV = """\
#!/bin/sh
echo "$@" >> "$CALLS"
case "$3" in
  run) exit "$RUN_STATUS" ;;
  runs) printf 'r1 | f.skein | passed\\nr2 | g.skein | failed\\n' ;;
  export) cat > /dev/null ;;
esac
"""


def shell(project: Path, script: str, status: int) -> tuple[int, str, list[str]]:
    folder = project / "bin"
    folder.mkdir(exist_ok=True)
    (folder / "uv").write_text(UV)
    (folder / "uv").chmod(0o755)
    calls = project / "calls"
    calls.write_text("")
    done = subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=project,
        env={
            "PATH": f"{folder}:{os.environ['PATH']}",
            "CALLS": str(calls),
            "RUN_STATUS": str(status),
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    return done.returncode, done.stdout, calls.read_text().splitlines()


@pytest.mark.parametrize(("status", "expected"), [(0, 0), (1, 1), (2, 2), (3, 3), (5, 0)])
def test_the_run_step_of_github_turns_5_into_a_warning(
    project: Path, status: int, expected: int
) -> None:
    assert main(["ci", "init", "github"]) == 0
    code, out, calls = shell(project, github_steps(project)["Run"]["run"], status)
    assert code == expected
    assert ("::warning::" in out) is (status == 5)
    assert calls == ["run skein run flows --all"]


@pytest.mark.parametrize("provider", ["github", "gitlab"])
def test_every_run_is_exported(project: Path, provider: str) -> None:
    assert main(["ci", "init", provider]) == 0
    if provider == "github":
        script = github_steps(project)["Export the runs"]["run"]
    else:
        script = load(project / GITLAB)["skein"]["after_script"][0]
    code, _, calls = shell(project, script, 0)
    assert code == 0
    assert calls == [
        "run skein runs",
        "run skein export r1 out --include all --archive",
        "run skein export r2 out --include all --archive",
    ]


def test_the_docs_show_both_files_as_written(project: Path) -> None:
    docs = (Path(__file__).resolve().parents[1] / "docs/commands.md").read_text()
    for provider, name in (("github", GITHUB), ("gitlab", GITLAB)):
        assert main(["ci", "init", provider]) == 0
        assert f"```yaml\n{(project / name).read_text()}```" in docs


@pytest.mark.parametrize(("provider", "name"), [("github", GITHUB), ("gitlab", GITLAB)])
def test_a_project_that_needs_no_secret_gets_none(
    project: Path, features: Path, capsys: pytest.CaptureFixture[str], provider: str, name: str
) -> None:
    (features / "one.skein").write_text('FLOW: One\n  GIVEN note "a"\n')
    assert main(["ci", "init", provider]) == 0
    written = (project / name).read_text()
    assert "SKEIN_" not in written and "secrets" not in written
    out = capsys.readouterr().out
    assert "need no secret" in out and SECRET not in out
    load(project / name)


@pytest.mark.parametrize(("provider", "name"), [("github", GITHUB), ("gitlab", GITLAB)])
def test_the_secrets_are_those_of_every_flow_and_no_value_is_written(
    project: Path,
    features: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    name: str,
) -> None:
    monkeypatch.setenv(SECRET, "value-of-the-key")
    monkeypatch.setenv("SKEIN_DRIVERS__STORAGE__SECRET_KEY", "value-of-the-store")
    (project / "skein.toml").write_text(
        (project / "skein.toml").read_text()
        + '\n[drivers.other]\nuse = "skein_drivers_model.openai:OpenAIModel"\n'
    )
    (features / "two.skein").write_text('FLOW: Two\n  GIVEN note "a"\n')
    assert main(["ci", "init", provider]) == 0
    written = (project / name).read_text()
    assert SECRET in written and "OTHER" not in written
    captured = capsys.readouterr()
    assert "value-of" not in written + captured.out + captured.err


@pytest.mark.parametrize(("provider", "name"), [("github", GITHUB), ("gitlab", GITLAB)])
def test_a_flow_with_problems_is_named_and_its_secrets_are_not_guessed(
    project: Path, features: Path, capsys: pytest.CaptureFixture[str], provider: str, name: str
) -> None:
    (features / "one.skein").write_text("FLOW: One\n  THEN nothing matches this\n")
    assert main(["ci", "init", provider]) == 0
    assert SECRET not in (project / name).read_text()
    out = capsys.readouterr().out
    assert "flows/one.skein" in out and "not known" in out
