"""`skein init` (T1.4, docs/commands.md · init)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
import yaml
from skein import Skein
from skein.cli import main
from skein.testing import run_flow

from skein_tools import catalog
from skein_tools.requirements import requirement
from skein_tools.runner import Completed, FakeRunner
from tests.answers import script_config

GH = "git+https://github.com/iRavenIO/"
CORE = f"skein-core @ {GH}Skein@main"
DATA = f"skein-steps-data @ {GH}skein-steps@main#subdirectory=packages/data"
AI = f"skein-steps-ai @ {GH}skein-steps@main#subdirectory=packages/ai"
FILES = f"skein-drivers-files @ {GH}skein-drivers@main#subdirectory=packages/files"
SEARCH = f"skein-drivers-search @ {GH}skein-drivers@main#subdirectory=packages/search"
MODEL = f"skein-drivers-model @ {GH}skein-drivers@main#subdirectory=packages/model"
ANTHROPIC = f"skein-drivers-model[anthropic] @ {GH}skein-drivers@main#subdirectory=packages/model"
TOOLS = f"skein-tools @ {GH}skein-tools@main"
SECRET = "SKEIN_DRIVERS__MODEL__API_KEY"


@pytest.fixture
def where(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_runner: FakeRunner) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(SECRET, raising=False)
    script_config(fake_runner, "files", "files")
    script_config(fake_runner, "search", "search")
    script_config(fake_runner, "model", "anthropic")
    return tmp_path / "demo"


def toml(root: Path) -> dict[str, object]:
    return tomllib.loads((root / "skein.toml").read_text())


def adds(fake: FakeRunner) -> list[list[str]]:
    return [c for c in fake.commands if c[:2] == ["uv", "add"]]


def test_the_default_init_writes_every_file_and_adds_the_packages(
    where: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["init", "demo"]) == 0
    for name in (
        "skein.toml",
        "flows/hello.skein",
        "steps/hello.py",
        "steps/__init__.py",
        "fixtures/model.yaml",
        "config/drivers/files.yaml",
        "config/drivers/search.yaml",
        ".env.example",
        ".gitignore",
        "README.md",
    ):
        assert (where / name).is_file(), name
    data = toml(where)
    assert data["skein"] == {"flows": "flows/"}
    assert data["use"] == {"steps": ["steps/", "skein-steps-data", "skein-steps-ai"]}
    assert data["drivers"] == {
        "files": {"use": "skein_drivers_files:LocalFiles"},
        "search": {"use": "skein_drivers_search.local:LocalSearch"},
        "model": {"use": "fake:fixtures/model.yaml", "contract": "skein_drivers_model:Model"},
    }
    assert adds(fake_runner) == [
        ["uv", "add", CORE, DATA, AI, FILES, SEARCH, MODEL],
        ["uv", "add", "--dev", TOOLS, "pytest"],
    ]
    assert fake_runner.commands[0] == ["uv", "init", "--bare", "--python", "3.12", "--no-workspace"]
    assert fake_runner.commands[-1] == ["uv", "run", "skein", "check"]
    assert all(cwd == where for _, cwd in fake_runner.calls)
    feature = (where / "flows/hello.skein").read_text()
    assert "SCENARIO" not in feature  # the main flow sits at the root (core docs/20)
    assert "\n  WHEN hello is said to {input.name}\n    AS [greeting]\n" in feature
    hello = (where / "steps/hello.py").read_text()
    assert '"hello is said to {name}"' in hello and '"""Say hello to a name.' in hello
    assert (where / ".gitignore").read_text().splitlines() == [".env", ".runs/", "logs/", ".venv/"]
    assert "# demo" in (where / "README.md").read_text()
    out = capsys.readouterr().out
    assert "+ skein.toml" in out and "skein check: ok" in out
    assert "uv run skein run flows/hello.skein --input name=Mira" in out
    assert SECRET not in out


def test_a_new_project_uses_the_python_of_uv(where: Path) -> None:
    assert main(["init", "demo"]) == 0
    data = tomllib.loads((where / "pyproject.toml").read_text())
    assert data["tool"]["uv"]["python-preference"] == "only-managed"


def test_steps_none_binds_nothing_and_adds_the_core_and_tools(
    where: Path, fake_runner: FakeRunner
) -> None:
    assert main(["init", "demo", "--steps", "none"]) == 0
    data = toml(where)
    assert "drivers" not in data
    assert data["use"] == {"steps": ["steps/"]}
    assert adds(fake_runner) == [["uv", "add", CORE], ["uv", "add", "--dev", TOOLS, "pytest"]]
    assert not (where / "fixtures").exists()


def test_steps_data_binds_files_only(where: Path, fake_runner: FakeRunner) -> None:
    assert main(["init", "demo", "--steps", "data"]) == 0
    assert list(toml(where)["drivers"]) == ["files"]  # type: ignore[call-overload]
    assert adds(fake_runner)[0] == ["uv", "add", CORE, DATA, FILES]


def test_model_anthropic_binds_it_and_writes_the_secret_name(
    where: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["init", "demo", "--model", "anthropic"]) == 0
    drivers = toml(where)["drivers"]
    assert drivers["model"] == {  # type: ignore[index]
        "use": "skein_drivers_model.anthropic:AnthropicModel"
    }
    assert (where / ".env.example").read_text().splitlines()[-1] == f"{SECRET}="
    assert "model:" in (where / "config/drivers/model.yaml").read_text().splitlines()
    assert "api_key" not in (where / "config/drivers/model.yaml").read_text()
    assert adds(fake_runner)[0] == ["uv", "add", CORE, DATA, AI, FILES, SEARCH, ANTHROPIC]
    assert not (where / "fixtures").exists()
    out = capsys.readouterr().out
    assert f"set {SECRET} (in .env, or: read -s KEY && export {SECRET}=$KEY)" in out


def test_an_existing_pyproject_is_kept_and_uv_init_is_not_called(
    where: Path, fake_runner: FakeRunner
) -> None:
    where.mkdir()
    (where / "pyproject.toml").write_text('[project]\nname = "mine"\n')
    assert main(["init", "demo"]) == 0
    assert (where / "pyproject.toml").read_text() == '[project]\nname = "mine"\n'
    assert all(c[:2] != ["uv", "init"] for c in fake_runner.commands)


def test_an_existing_gitignore_gets_the_missing_lines_only(where: Path) -> None:
    where.mkdir()
    (where / ".gitignore").write_text("# mine\n.env\n*.log\n")
    assert main(["init", "demo"]) == 0
    assert (where / ".gitignore").read_text() == "# mine\n.env\n*.log\n.runs/\nlogs/\n.venv/\n"


def snapshot(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): p.read_text() for p in sorted(root.rglob("*")) if p.is_file()}


def test_a_folder_with_skein_toml_is_exit_2_and_nothing_changes(
    where: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    where.mkdir()
    (where / "skein.toml").write_text("[skein]\n")
    before = snapshot(where)
    assert main(["init", "demo"]) == 2
    assert snapshot(where) == before
    assert fake_runner.calls == []
    assert "this is a project already" in capsys.readouterr().err


def test_no_uv_is_exit_2(
    where: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_runner.found = {}
    assert main(["init", "demo"]) == 2
    assert not where.exists()
    assert "skein-tools needs uv: https://docs.astral.sh/uv/" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--steps", "data,video"], "unknown step package 'video'"),
        (["--model", "llama"], "unknown model provider 'llama'"),
    ],
)
def test_unknown_names_are_exit_2(
    where: Path, args: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["init", "demo", *args]) == 2
    assert not where.exists()
    assert message in capsys.readouterr().err


def test_a_failing_uv_add_lists_what_changed(
    where: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_runner.answer(["uv", "add"], Completed(1, "", "network down"))
    assert main(["init", "demo"]) == 1
    err = capsys.readouterr().err
    assert "network down" in err
    assert "+ skein.toml" in err and f"ran: uv add {CORE}" in err
    # What the failure tells the person to do works.
    assert "remove skein.toml" in err
    (where / "skein.toml").unlink()
    fake_runner.answers.pop(("uv", "add"))
    assert main(["init", "demo"]) == 0


def test_the_written_project_checks_and_runs(where: Path) -> None:
    """The packages are installed in this repository's environment, so the project plans
    with the core and hello.skein runs, though `uv add` was not run for real."""
    assert main(["init", "demo"]) == 0
    assert Skein(where).check() == []
    run = run_flow(where / "flows/hello.skein", {"name": "Mira"})
    assert run.status == "passed", run.explain()
    assert run.outputs("greeting") == {"value": "Hello, Mira!"}
    described = Skein(where).describe("hello")
    assert described.step is not None
    assert described.step["description"] == "Say hello to a name."
    assert described.step["params"][0]["name"] == "name"


def test_the_steps_of_the_packages_run_on_the_fake_model(where: Path) -> None:
    """A step of each default package; `complete` is what the fake answers (TR2)."""
    assert main(["init", "demo"]) == 0
    (where / "names.csv").write_text("name\nMira\nGrace\n")
    flow = where / "flows" / "ask.skein"
    flow.write_text(
        "FLOW: Ask about the names\n\n"
        "  GIVEN the rows read from names.csv\n    AS [names]\n"
        "  WHEN the model is asked Which of {names.rows} is the oldest?\n    AS [reply]\n"
    )
    assert Skein(where).check() == []
    run = run_flow(flow, {})
    assert run.status == "passed", run.explain()
    assert run.outputs("names") == {"rows": [{"name": "Mira"}, {"name": "Grace"}]}
    assert run.outputs("reply") == {"answer": "A scripted answer of the fake model."}


def test_the_requirements_come_from_the_catalog() -> None:
    assert requirement("skein-drivers-model", ["anthropic"]) == ANTHROPIC


def test_model_deepseek_binds_the_openai_class_with_the_profile(
    where: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    script_config(fake_runner, "model", "openai")
    assert main(["init", "demo", "--model", "deepseek"]) == 0
    drivers = toml(where)["drivers"]
    assert drivers["model"] == {  # type: ignore[index]
        "use": "skein_drivers_model.openai:OpenAIModel"
    }
    settings = yaml.safe_load((where / "config/drivers/model.yaml").read_text())
    assert settings == {"model": None, "profile": "deepseek"}
    assert any("skein-drivers-model[openai]" in item for item in adds(fake_runner)[0])
    assert f"{SECRET}=" in (where / ".env.example").read_text().splitlines()
    assert "has no address" not in capsys.readouterr().out


def test_the_profile_is_written_when_the_settings_cannot_be_read(
    where: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_runner.answer(
        ["uv", "run", "skein", "config", "drivers.model", "--json"], Completed(4, "", "broken")
    )
    assert main(["init", "demo", "--model", "qwen"]) == 0
    settings = yaml.safe_load((where / "config/drivers/model.yaml").read_text())
    assert settings == {"profile": "qwen"}
    assert "the profile qwen has no address: set base_url" in capsys.readouterr().out


def test_an_unknown_model_names_the_profiles(
    where: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["init", "demo", "--model", "nothing"]) == 2
    assert "gemini, deepseek" in capsys.readouterr().err
    monkeypatch.setattr(catalog, "PROFILE_PACKAGE", "no_such_package")
    assert main(["init", "demo", "--model", "deepseek"]) == 2
    err = capsys.readouterr().err
    assert "openai, anthropic" in err and "--profile <name>" in err
    assert not where.exists()


def test_the_flow_in_the_readme_of_a_project_plans(where: Path) -> None:
    """It shows the free text of RUN, ON and GO, and WITH and REQUIRES."""
    assert main(["init", "demo"]) == 0
    readme = (where / "README.md").read_text()
    shown = readme.split("```skein\n")[1].split("```")[0]
    assert shown == (where / "flows/hello.skein").read_text()
    text = readme.split("```gherkin\n")[1].split("```")[0]
    for part in (
        "RUN the ",
        "ON the ",
        "GO and ",
        "WITH the model driver [model]",
        "REQUIRES the ",
    ):
        assert part in text
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(where)
        assert main(["make", "step", "write_answer", "--model"]) == 0
    with (where / "skein.toml").open("a") as toml:
        toml.write('[executors.here]\ntype = "local"\noffers = ["network:internal"]\n')
    flow = where / "flows" / "answers.skein"
    flow.write_text(text)
    assert Skein(where).check() == []
