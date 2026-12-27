"""`skein ci init --level 2`: the jobs that are written. `test_ci_proof.py` runs them."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from skein.cli import main

from tests.ci_project import SECRET, project_files
from tests.ci_sim import NO_ACCOUNT

GITHUB, GITLAB = ".github/workflows/skein.yml", ".gitlab/skein.yml"
BOTH = [("github", GITHUB), ("gitlab", GITLAB)]
THREE = 'FLOW: One\n  GIVEN note "a"\n    AS [first]\n  WHEN note "b"\n  THEN ask "c"\n'
ONCE = (
    'FLOW: One\n  GIVEN note "a"\n    AS [first]\n'
    '  WHEN note "b"\n    ONCE PER {first.value}\n    AS [second]\n'
)


@pytest.fixture(autouse=True)
def flows(project: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name, value in NO_ACCOUNT.items():
        monkeypatch.setenv(name, value)
    return project_files(project, THREE)


def written(project: Path, provider: str, *more: str) -> Any:
    assert main(["ci", "init", provider, "--level", "2", "--force", *more]) == 0
    name = GITHUB if provider == "github" else GITLAB
    return yaml.safe_load((project / name).read_text(encoding="utf-8"))


def jobs(project: Path, provider: str, *more: str) -> dict[str, Any]:
    data = written(project, provider, *more)
    found: dict[str, Any] = data["jobs"] if provider == "github" else data
    return found


def commands(job: dict[str, Any]) -> list[str]:
    steps = job.get("steps")
    lines = job["script"] if steps is None else [s["run"] for s in steps if "run" in s]
    return [c for line in lines for c in re.findall(r"uv run skein part [^\n|]+", line)]


@pytest.mark.parametrize(("provider", "name"), BOTH)
def test_a_job_for_each_part_and_one_that_ends_the_run(
    project: Path, provider: str, name: str
) -> None:
    found = jobs(project, provider)
    assert list(found) == ["one-1-first", "one-2-note", "one-3-ask", "one-end"]
    said = [commands(job)[0].strip().removesuffix(" --dotenv part.env") for job in found.values()]
    assert said == [
        "uv run skein part start flows/one.skein --to=first",
        'uv run skein part next "$SKEIN_RUN" --to=note',
        'uv run skein part next "$SKEIN_RUN"',
        'uv run skein part end "$SKEIN_RUN"',
    ]


def test_the_flow_can_be_given_behind_the_platform(project: Path, flows: Path) -> None:
    (flows / "two.skein").write_text(THREE.replace("One", "Two"))
    found = jobs(project, "github", "flows/two.skein")
    assert [name for name in found if name.startswith("one")] == []
    assert len(found) == 4


def test_github_gives_each_job_only_its_secrets(project: Path) -> None:
    found = jobs(project, "github")
    env = {
        name: sorted(k for step in job["steps"] for k in step.get("env", {}) if k != "SKEIN_RUN")
        for name, job in found.items()
    }
    assert env == {"one-1-first": [], "one-2-note": [], "one-3-ask": [SECRET], "one-end": []}
    assert found["one-end"]["if"] == "always() && needs.one-1-first.outputs.run != ''"
    assert found["one-3-ask"]["if"] == "needs.one-2-note.outputs.state == 'paused'"
    assert set(written(project, "github")[True]) == {"push", "pull_request"}


def test_github_carries_the_whole_run_folder_and_a_job_can_upload_again(project: Path) -> None:
    for name, job in jobs(project, "github").items():
        kept = [s for s in job["steps"] if s.get("name") == "Keep the state"]
        if name == "one-end":
            continue
        (step,) = kept
        assert step["if"] == "always()"
        assert step["with"]["path"] == "skein-state.tar" and step["with"]["overwrite"] is True
        assert step["id"] == "keep"
        said = f"${{{{ steps.keep.outputs.artifact-id && 'skein-{name}' || '' }}}}"
        assert job["outputs"]["kept"] == said


def test_gitlab_carries_the_state_also_after_a_failed_job(project: Path) -> None:
    found = jobs(project, "gitlab")
    for name, job in found.items():
        if name != "one-end":
            assert job["artifacts"]["when"] == "always"
            assert job["artifacts"]["paths"] == [f".skein-state/{name}.tar"]
    assert found["one-end"]["when"] == "always"
    assert found["one-end"]["allow_failure"] == {"exit_codes": [5]}
    assert f"one-3-ask reads {SECRET}" in (project / GITLAB).read_text()
    assert (project / ".gitlab-ci.yml").is_file()


@pytest.mark.parametrize(("provider", "name"), BOTH)
def test_with_a_remote_store_nothing_is_carried(
    project: Path, flows: Path, capsys: pytest.CaptureFixture[str], provider: str, name: str
) -> None:
    (project / "skein.toml").write_text(
        (project / "skein.toml").read_text()
        + '\n[store]\nurl = "memory://parts"\nbinding = "storage"\n'
        + '\n[drivers.storage]\nuse = "skein_drivers_s3:S3Files"\n'
        + 'contract = "skein_drivers_files:Files"\n'
    )
    (flows / "one.skein").write_text(ONCE)
    found = jobs(project, provider)
    text = (project / name).read_text()
    assert "artifact@v4\n        with:\n          name: skein-one-1" not in text
    assert ".skein-state" not in text and ".runs" not in text
    assert "SKEIN_DRIVERS__STORAGE__" in text
    assert "outlive" not in capsys.readouterr().out
    assert found


@pytest.mark.parametrize(("provider", "name"), BOTH)
def test_no_job_waits_for_a_job_of_another_pipeline(
    project: Path, flows: Path, capsys: pytest.CaptureFixture[str], provider: str, name: str
) -> None:
    (flows / "one.skein").write_text(ONCE)
    jobs(project, provider)
    text = (project / name).read_text()
    assert "concurrency" not in text and "resource_group" not in text
    out = capsys.readouterr().out
    assert "outlive" in out and "[store] url" in out


@pytest.mark.parametrize("provider", ["github", "gitlab"])
def test_once_without_a_name_of_the_project_is_refused(
    project: Path, flows: Path, capsys: pytest.CaptureFixture[str], provider: str
) -> None:
    (flows / "one.skein").write_text(ONCE)
    toml = project / "skein.toml"
    toml.write_text(toml.read_text().replace('[project]\nname = "demo"\n', ""))
    assert main(["ci", "init", provider, "--level", "2"]) == 2
    assert '[project]\nname = "demo"' in capsys.readouterr().err.replace("  ", "")
    assert not (project / GITHUB).exists() and not (project / GITLAB).exists()


@pytest.mark.parametrize("provider", ["github", "gitlab"])
def test_what_is_gone_with_a_job_is_said_once(
    project: Path, flows: Path, capsys: pytest.CaptureFixture[str], provider: str
) -> None:
    (flows / "two.skein").write_text(THREE.replace("One", "Two"))
    jobs(project, provider)
    out = capsys.readouterr().out
    assert out.count("[ci]") == 1 and out.count("together = ") == 1


@pytest.mark.parametrize(("provider", "name"), BOTH)
def test_a_flow_of_one_part_is_one_job_and_says_why(
    project: Path, flows: Path, capsys: pytest.CaptureFixture[str], provider: str, name: str
) -> None:
    (flows / "one.skein").write_text('FLOW: One\n  THEN ask "a"\n')
    jobs(project, provider)
    one = (project / name).read_text()
    assert "level 1" in capsys.readouterr().out
    assert main(["ci", "init", provider, "--force"]) == 0
    assert (project / name).read_text() == one


def test_lines_that_are_joined_share_a_job(project: Path) -> None:
    toml = project / "skein.toml"
    (project / "flows/one.skein").write_text(
        THREE.replace('note "b"\n', 'note "b"\n    AS [next]\n')
    )
    toml.write_text(toml.read_text() + '\n[ci]\ntogether = [["first", "next"]]\n')
    assert list(jobs(project, "github")) == ["one-1-next", "one-2-ask", "one-end"]


def test_a_tag_is_the_runner_of_its_job_only(project: Path, flows: Path) -> None:
    toml = project / "skein.toml"
    toml.write_text(
        toml.read_text()
        + '\n[executors.local]\ntype = "local"\n'
        + '\n[executors.big]\ntype = "local"\noffers = ["gpu"]\n'
    )
    (flows / "one.skein").write_text(
        THREE.replace('  THEN ask "c"\n', '  THEN ask "c"\n    REQUIRES [gpu]\n')
    )
    found = jobs(project, "github")
    assert found["one-3-ask"]["runs-on"] == ["self-hosted", "gpu"]
    assert found["one-1-first"]["runs-on"] == found["one-end"]["runs-on"] == "ubuntu-latest"
    lab = jobs(project, "gitlab")
    assert lab["one-3-ask"]["tags"] == ["gpu"] and "tags" not in lab["one-1-first"]


HOSTILE = (
    'FLOW: ${{ secrets.X }} "; id #\n  GIVEN note "$(id) github.token"\n'
    '  WHEN note "`id`\': x"\n    AS [other]\n  THEN ask "c"\n'
)


@pytest.mark.parametrize(("provider", "name"), BOTH)
def test_no_text_of_a_flow_is_in_the_file(
    project: Path, flows: Path, provider: str, name: str
) -> None:
    (flows / "one.skein").write_text(HOSTILE)
    found = jobs(project, provider)
    text = (project / name).read_text()
    for hostile in ("$(id)", "`id`", "github.token", "secrets.X", "; id"):
        assert hostile not in text
    assert list(found) == ["one-1-note", "one-2-other", "one-3-ask", "one-end"]


def test_two_files_of_one_name_get_jobs_of_two_names(project: Path, flows: Path) -> None:
    (flows / "more").mkdir()
    (flows / "more/one.skein").write_text(THREE.replace("One", "Other"))
    found = jobs(project, "gitlab")
    assert len(found) == 8
    assert all(re.fullmatch(r"[a-z][a-z0-9-]*", name) for name in found)


@pytest.mark.parametrize(("provider", "name"), BOTH)
def test_a_file_that_is_there_needs_force(project: Path, provider: str, name: str) -> None:
    path = project / name
    path.parent.mkdir(parents=True)
    path.write_text("# mine\n")
    assert main(["ci", "init", provider, "--level", "2"]) == 2
    assert path.read_text() == "# mine\n"


def test_a_flow_with_problems_is_refused(
    project: Path, flows: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (flows / "one.skein").write_text("FLOW: One\n  THEN nothing matches this\n")
    assert main(["ci", "init", "github", "--level", "2"]) == 2
    assert "flows/one.skein" in capsys.readouterr().err
    assert not (project / GITHUB).exists()


def test_two_flow_files_are_refused(project: Path) -> None:
    assert main(["ci", "init", "github", "flows/one.skein", "--flow", "flows/one.skein"]) == 2


HOSTILE_NAMES = ["x$(touch pwned);y.skein", "a b.skein", "a'b.skein", "-x.skein", "`id`.skein"]


@pytest.mark.parametrize("file", HOSTILE_NAMES)
@pytest.mark.parametrize("provider", ["github", "gitlab"])
def test_a_file_name_that_a_shell_reads_is_refused(
    project: Path, flows: Path, capsys: pytest.CaptureFixture[str], provider: str, file: str
) -> None:
    (flows / file).write_text(THREE.replace("One", "Other"))
    assert main(["ci", "init", provider, "--level", "2"]) == 2
    said = " ".join(capsys.readouterr().err.split())
    assert "letters, digits" in said and "no '-' at the start of a name" in said
    assert not (project / GITHUB).exists() and not (project / GITLAB).exists()


@pytest.mark.parametrize("provider", ["github", "gitlab"])
def test_every_job_of_the_file_has_a_name_of_its_own(
    project: Path, flows: Path, provider: str
) -> None:
    ends = 'FLOW: One\n  GIVEN note "a"\n  WHEN note "b"\n    AS [end]\n'
    (flows / "one.skein").write_text(ends)
    (flows / "one-2.skein").write_text(THREE.replace("One", "Two"))
    found = jobs(project, provider)
    assert len(found) == 3 + 4  # one job for each part and one that ends each flow
    if provider == "github":
        kept = [
            s["with"]["name"]
            for j in found.values()
            for s in j["steps"]
            if "with" in s and s.get("uses", "").startswith("actions/upload")
        ]
        assert len(kept) == len(set(kept))


def test_the_run_of_two_flows_of_one_name_is_kept_twice(project: Path, flows: Path) -> None:
    text = 'FLOW: One\n  GIVEN note "a"\n  WHEN note "b"\n    AS [run_]\n'
    for folder in ("a", "b"):
        (flows / folder).mkdir()
        (flows / folder / "one.skein").write_text(text.replace("One", folder.upper()))
    (flows / "one.skein").unlink()
    kept = [
        s["with"]["name"]
        for j in jobs(project, "github").values()
        for s in j["steps"]
        if s.get("uses", "").startswith("actions/upload")
    ]
    assert len(kept) == 6 and len(set(kept)) == 6


def long_flow(lines: int) -> str:
    return "FLOW: One\n" + "".join(f'  GIVEN note "a"\n    AS [p{n}]\n' for n in range(lines))


def test_gitlab_takes_50_needs_and_a_longer_flow_is_refused(
    project: Path, flows: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (flows / "one.skein").write_text(long_flow(50))
    assert len(jobs(project, "gitlab")["one-end"]["needs"]) == 50
    (flows / "one.skein").write_text(long_flow(51))
    (project / GITLAB).unlink()
    assert main(["ci", "init", "gitlab", "--level", "2"]) == 2
    err = capsys.readouterr().err
    assert "50" in err and "[ci] together" in err and not (project / GITLAB).exists()
    assert len(jobs(project, "github")) == 52


def test_with_a_remote_store_the_end_needs_only_the_first_and_the_last_job(
    project: Path, flows: Path
) -> None:
    (flows / "one.skein").write_text(long_flow(51))
    toml = project / "skein.toml"
    toml.write_text(toml.read_text() + '\n[store]\nurl = "memory://long"\n')
    end = jobs(project, "gitlab")["one-end"]
    assert end["needs"] == ["one-1-p0", "one-51-p50"]
