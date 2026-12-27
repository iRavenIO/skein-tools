"""`skein add driver` (T1.5, docs/commands.md · add driver)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
import yaml
from skein.cli import main

from skein_tools.runner import Completed, FakeRunner
from tests.answers import script_config

GH = "git+https://github.com/iRavenIO/"
SECRET = "SKEIN_DRIVERS__MODEL__API_KEY"
FAKE_MODEL = """\
[skein]
flows = "flows/"

[use]
steps = ["steps/"]

# The fake model.
[drivers.model]
use = "fake:fixtures/model.yaml"
contract = "skein_drivers_model:Model"
"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_runner: FakeRunner) -> Path:
    root = tmp_path / "demo"
    root.mkdir()
    (root / "skein.toml").write_text(FAKE_MODEL)
    (root / "pyproject.toml").write_text('[project]\nname = "demo"\ndependencies = []\n')
    monkeypatch.chdir(root)
    monkeypatch.delenv(SECRET, raising=False)
    script_config(fake_runner, "files", "files")
    fake_runner.answer(
        ["uv", "run", "skein", "config", "drivers.model"], Completed(0, "drivers.model.x = 1\n")
    )
    return root


def drivers(root: Path) -> dict[str, dict[str, str]]:
    data: dict[str, dict[str, str]] = tomllib.loads((root / "skein.toml").read_text())["drivers"]
    return data


def model_yaml(root: Path) -> Path:
    return root / "config/drivers/model.yaml"


@pytest.mark.parametrize(
    ("provider", "cls"),
    [
        ("anthropic", "skein_drivers_model.anthropic:AnthropicModel"),
        ("openai", "skein_drivers_model.openai:OpenAIModel"),
        ("minimax", "skein_drivers_model.minimax:MiniMaxModel"),
    ],
)
def test_replacing_a_fake_model_removes_the_contract_and_prints_the_old_use(
    project: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    provider: str,
    cls: str,
) -> None:
    script_config(fake_runner, "model", provider)
    assert main(["add", "driver", "model", "--use", provider]) == 0
    assert drivers(project)["model"] == {"use": cls}
    text = (project / "skein.toml").read_text()
    assert "# The fake model." in text
    model_req = f"skein-drivers-model[{provider}] @ {GH}skein-drivers@main"
    assert fake_runner.commands[0] == ["uv", "add", f"{model_req}#subdirectory=packages/model"]
    assert fake_runner.commands[-1] == ["uv", "run", "skein", "config", "drivers.model"]
    out = capsys.readouterr().out
    assert "drivers.model: use was fake:fixtures/model.yaml" in out
    assert "~ skein.toml" in out and "+ config/drivers/model.yaml" in out
    assert "drivers.model.x = 1" in out
    assert yaml.safe_load(model_yaml(project).read_text()) == {"model": None}


def test_model_name_is_written_and_other_keys_stay(project: Path, fake_runner: FakeRunner) -> None:
    script_config(fake_runner, "model", "anthropic")
    model_yaml(project).parent.mkdir(parents=True)
    model_yaml(project).write_text("# mine\nmodel: old-model\nmax_tokens: 2048\n")
    args = ["add", "driver", "model", "--use", "anthropic", "--model", "claude-sonnet-5-5"]
    assert main(args) == 0
    text = model_yaml(project).read_text()
    assert yaml.safe_load(text) == {"model": "claude-sonnet-5-5", "max_tokens": 2048}
    assert text.startswith("# mine\nmodel: claude-sonnet-5-5\nmax_tokens: 2048\n")


def test_model_name_in_a_new_file(project: Path, fake_runner: FakeRunner) -> None:
    script_config(fake_runner, "model", "openai")
    assert main(["add", "driver", "model", "--use", "openai", "--model", "gpt-5"]) == 0
    text = model_yaml(project).read_text()
    assert yaml.safe_load(text) == {"model": "gpt-5"}
    assert "# The model name." in text


def test_secrets_go_to_env_example_once_never_to_the_yaml(
    project: Path, fake_runner: FakeRunner
) -> None:
    script_config(fake_runner, "model", "anthropic")
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 0
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 0
    lines = (project / ".env.example").read_text().splitlines()
    assert lines.count(f"{SECRET}=") == 1
    assert "api_key" not in model_yaml(project).read_text()
    assert "SKEIN_DRIVERS" not in model_yaml(project).read_text()


def test_the_hint_for_a_missing_secret(
    project: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script_config(fake_runner, "model", "anthropic")
    hint = f"set {SECRET} (in .env, or: read -s KEY && export {SECRET}=$KEY)"
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 0
    assert hint in capsys.readouterr().out
    (project / ".env").write_text(f"{SECRET}=sk-test\n")
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 0
    assert hint not in capsys.readouterr().out
    (project / ".env").unlink()
    monkeypatch.setenv(SECRET, "sk-test")
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 0
    assert hint not in capsys.readouterr().out


def test_a_package_that_is_a_dependency_is_not_added_again(
    project: Path, fake_runner: FakeRunner
) -> None:
    script_config(fake_runner, "model", "anthropic")
    (project / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = [\n'
        '  "skein-drivers-model[anthropic,openai] @ git+https://github.com/iRavenIO/'
        'skein-drivers@main#subdirectory=packages/model",\n]\n'
    )
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 0
    assert all(c[:2] != ["uv", "add"] for c in fake_runner.commands)
    assert main(["add", "driver", "model", "--use", "minimax"]) == 0
    assert ["uv", "add"] in [c[:2] for c in fake_runner.commands]


def test_files_has_no_setting_to_write(project: Path, fake_runner: FakeRunner) -> None:
    assert main(["add", "driver", "files", "--use", "local"]) == 0
    assert drivers(project)["files"] == {"use": "skein_drivers_files:LocalFiles"}
    files_yaml = project / "config/drivers/files.yaml"
    assert yaml.safe_load(files_yaml.read_text()) is None  # comments only
    assert not (project / ".env.example").exists()


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["video", "--use", "local"], "unknown binding and provider video --use local"),
        (["model", "--use", "local"], "unknown binding and provider model --use local"),
        (["video", "--use", "fake:x.yaml"], "no contract for a fake 'video'"),
    ],
)
def test_unknown_names_are_exit_2_with_the_known_ones(
    project: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    message: str,
) -> None:
    before = (project / "skein.toml").read_text()
    assert main(["add", "driver", *args]) == 2
    err = capsys.readouterr().err
    assert message in err
    assert "model --use anthropic" in err or "files, search, model, speech" in err
    assert (project / "skein.toml").read_text() == before
    assert fake_runner.calls == []


def test_a_fake_adds_the_contract(project: Path, fake_runner: FakeRunner) -> None:
    assert main(["add", "driver", "search", "--use", "fake:fixtures/x.yaml"]) == 0
    assert drivers(project)["search"] == {
        "use": "fake:fixtures/x.yaml",
        "contract": "skein_drivers_search:Search",
    }
    search = f"skein-drivers-search @ {GH}skein-drivers@main#subdirectory=packages/search"
    assert fake_runner.commands[0] == ["uv", "add", search]


def test_a_full_class_path_writes_only_the_binding(
    project: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["add", "driver", "model", "--use", "mypkg.mod:Thing"]) == 0
    assert drivers(project)["model"] == {"use": "mypkg.mod:Thing"}
    assert fake_runner.calls == []
    assert not (project / "config").exists() and not (project / ".env.example").exists()
    assert "use was fake:fixtures/model.yaml" in capsys.readouterr().out


def test_outside_a_project_and_without_uv(
    project: Path,
    fake_runner: FakeRunner,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_runner.found = {}
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 2
    assert "skein-tools needs uv" in capsys.readouterr().err
    monkeypatch.chdir(tmp_path)
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 2
    assert "no skein.toml" in capsys.readouterr().err


def test_a_failing_uv_add_is_exit_1_and_changes_nothing(
    project: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_runner.answer(["uv", "add"], Completed(1, "", "no network"))
    before = (project / "skein.toml").read_text()
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 1
    assert "no network" in capsys.readouterr().err
    assert (project / "skein.toml").read_text() == before


def req(name: str) -> str:
    package = name.partition("[")[0].removeprefix("skein-drivers-")
    return f"{name} @ {GH}skein-drivers@main#subdirectory=packages/{package}"


@pytest.mark.parametrize(
    ("binding", "provider", "recorded", "package", "use", "settings", "secrets"),
    [
        (
            "model",
            "gemini",
            "gemini",
            "skein-drivers-model[gemini]",
            "skein_drivers_model.gemini:GeminiModel",
            {"model": None},
            ["API_KEY"],
        ),
        (
            "decide",
            "typesafe",
            "typesafe",
            "skein-drivers-decide",
            "skein_drivers_decide.typesafe:TypeSafeDecide",
            {"model": None},
            ["API_KEY"],
        ),
        (
            "files",
            "s3",
            "s3",
            "skein-drivers-s3",
            "skein_drivers_s3:S3Files",
            None,
            ["ACCESS_KEY_ID", "SECRET_ACCESS_KEY"],
        ),
        (
            "vectors",
            "sqlite",
            "sqlite",
            "skein-drivers-vectors",
            "skein_drivers_vectors.sqlite:SqliteVectors",
            None,
            [],
        ),
    ],
    ids=["gemini", "decide", "s3", "vectors"],
)
def test_the_new_drivers(
    project: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    binding: str,
    provider: str,
    recorded: str,
    package: str,
    use: str,
    settings: dict[str, None] | None,
    secrets: list[str],
) -> None:
    script_config(fake_runner, binding, recorded)
    assert main(["add", "driver", binding, "--use", provider]) == 0
    assert fake_runner.commands[0] == ["uv", "add", req(package)]
    assert drivers(project)[binding] == {"use": use}
    text = (project / f"config/drivers/{binding}.yaml").read_text()
    assert yaml.safe_load(text) == settings
    names = [f"SKEIN_DRIVERS__{binding.upper()}__{name}=" for name in secrets]
    env_example = project / ".env.example"
    assert (env_example.read_text().splitlines() if env_example.exists() else []) == names
    assert ("needs a C compiler" in capsys.readouterr().out) is (binding == "vectors")


def test_a_profile_chooses_the_class_and_is_written(
    project: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    script_config(fake_runner, "model", "openai")
    args = ["add", "driver", "model", "--profile", "deepseek", "--model", "deepseek-chat"]
    assert main(args) == 0
    assert fake_runner.commands[0] == ["uv", "add", req("skein-drivers-model[openai]")]
    assert drivers(project)["model"] == {"use": "skein_drivers_model.openai:OpenAIModel"}
    settings = {"model": "deepseek-chat", "profile": "deepseek"}
    assert yaml.safe_load(model_yaml(project).read_text()) == settings
    capsys.readouterr()
    assert main(["add", "driver", "model", "--use", "openai", "--profile", "qwen"]) == 0
    assert yaml.safe_load(model_yaml(project).read_text()) == {**settings, "profile": "qwen"}
    assert "the profile qwen has no address: set base_url" in capsys.readouterr().out
    assert main(["add", "driver", "model", "--use", "openai"]) == 0
    assert "still has the profile qwen" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["model", "--profile", "nothing"], "unknown profile 'nothing'; known: deepseek"),
        (["model", "--use", "anthropic", "--profile", "deepseek"], "goes with --use openai"),
        (["model", "--use", "fake:x.yaml", "--profile", "deepseek"], "goes with --use openai"),
        (["search", "--use", "local", "--profile", "deepseek"], "is for the binding model"),
        (["model"], "--use is missing"),
        (["sql", "--use", "mistral"], "has the contract of sql and no provider yet"),
    ],
)
def test_what_cannot_be_added_is_exit_2(
    project: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    message: str,
) -> None:
    before = (project / "skein.toml").read_text()
    assert main(["add", "driver", *args]) == 2
    assert message in capsys.readouterr().err
    assert (project / "skein.toml").read_text() == before
    assert fake_runner.calls == []


def test_a_contract_alone_takes_a_fake_or_a_class_of_the_project(
    project: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    package = req("skein-drivers-sql")
    assert main(["add", "driver", "sql", "--use", "drivers.memory:Memory"]) == 0
    assert drivers(project)["sql"] == {"use": "drivers.memory:Memory"}
    assert fake_runner.calls == []
    assert f'uv add "{package}"' in capsys.readouterr().out
    assert main(["add", "driver", "sql", "--use", "fake:fixtures/f.yaml"]) == 0
    assert fake_runner.commands[0] == ["uv", "add", package]
    assert drivers(project)["sql"] == {
        "use": "fake:fixtures/f.yaml",
        "contract": "skein_drivers_sql:Sql",
    }


def test_it_says_how_a_line_names_the_driver(
    project: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    script_config(fake_runner, "model", "anthropic")
    assert main(["add", "driver", "model", "--use", "anthropic"]) == 0
    assert "under a step line of a flow: WITH the model driver [model]" in capsys.readouterr().out
