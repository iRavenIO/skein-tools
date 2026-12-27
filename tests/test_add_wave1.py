"""The drivers of development tools and their step packages (T3.5, docs/commands.md · add driver
and add steps). The settings come from the installed packages, not from a recording."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml
from skein import Skein
from skein.cli import main

from skein_tools import catalog
from skein_tools.runner import Completed, FakeRunner
from tests.answers import installed_config
from tests.test_add_steps import CATALOG, installed_catalog

GH = "git+https://github.com/iRavenIO/"
# binding -> its class, the settings that need a value, the secrets
WAVE = {
    "http": ("HttpApi", {"base_url"}, {"TOKEN", "CLIENT_KEY"}),
    "graphql": ("GraphQLApi", {"base_url"}, {"TOKEN", "CLIENT_KEY"}),
    "shell": ("LocalShell", set(), set()),
    "email": ("SmtpEmail", {"host", "from_address"}, {"PASSWORD"}),
    "github": ("GitHubApi", set(), {"TOKEN", "PRIVATE_KEY", "CLIENT_KEY"}),
    "gitlab": ("GitLabApi", set(), {"TOKEN", "CLIENT_KEY"}),
    "jira": ("JiraApi", {"base_url"}, {"TOKEN", "CLIENT_KEY"}),
    "slack": ("SlackApi", set(), {"TOKEN", "CLIENT_KEY"}),
    "mcp": ("McpClient", set(), {"HEADERS"}),
}
STEPS = ("http", "email", "github", "gitlab", "jira", "slack", "mcp")


@pytest.fixture
def shop(project: Path) -> Path:
    (project / "pyproject.toml").write_text('[project]\nname = "shop"\ndependencies = []\n')
    (project / "steps").mkdir()
    return project


def answer(shop: Path, fake: FakeRunner, binding: str) -> list[dict[str, Any]]:
    """Script the settings of the driver; gives them."""
    use = f"skein_drivers_{binding}:{WAVE[binding][0]}"
    done = installed_config(shop, f"drivers.{binding}", use)
    fake.answer(["uv", "run", "skein", "config", f"drivers.{binding}", "--json"], done)
    found: list[dict[str, Any]] = json.loads(done.stdout)["settings"]
    return found


@pytest.mark.parametrize("binding", WAVE)
def test_a_driver_with_every_setting_named(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str], binding: str
) -> None:
    name, needed, secrets = WAVE[binding]
    settings = answer(shop, fake_runner, binding)
    assert main(["add", "driver", binding]) == 0  # it has one provider, so --use is not needed
    package = f"skein-drivers-{binding}"
    assert fake_runner.commands[0] == [
        "uv",
        "add",
        f"{package} @ {GH}skein-drivers@main#subdirectory=packages/{binding}",
    ]
    data = tomllib.loads((shop / "skein.toml").read_text())
    assert data["drivers"] == {binding: {"use": f"skein_drivers_{binding}:{name}"}}
    assert not Skein(shop).problems

    path = shop / f"config/drivers/{binding}.yaml"
    text = path.read_text()
    assert (yaml.safe_load(text) or {}) == dict.fromkeys(needed)
    plain = {s["address"].split(".")[-1]: s["value"] for s in settings if not s["secret"]}
    names = "|".join(plain)
    everything = yaml.safe_load(re.sub(rf"^# (?=({names}):)", "", text, flags=re.M))
    assert everything == plain
    for s in settings:
        if s["secret"]:
            assert not re.search(rf"^(# )?{s['address'].split('.')[-1]}:", text, flags=re.M)

    wanted = {f"SKEIN_DRIVERS__{binding.upper()}__{secret}=" for secret in secrets}
    example = shop / ".env.example"
    assert set(example.read_text().splitlines() if example.exists() else []) == wanted
    assert f"WITH the {binding} driver [{binding}]" in capsys.readouterr().out

    before = path.read_text(), (shop / "skein.toml").read_text()
    assert main(["add", "driver", binding]) == 0
    assert (path.read_text(), (shop / "skein.toml").read_text()) == before


def test_a_value_from_the_environment_is_not_written(
    shop: Path, fake_runner: FakeRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SKEIN_DRIVERS__HTTP__USER_AGENT", "from-the-environment")
    answer(shop, fake_runner, "http")
    assert main(["add", "driver", "http"]) == 0
    text = (shop / "config/drivers/http.yaml").read_text()
    assert "from-the-environment" not in text and "\n# user_agent:\n" in text


def test_a_value_of_the_project_is_kept(shop: Path, fake_runner: FakeRunner) -> None:
    path = shop / "config/drivers/http.yaml"
    path.parent.mkdir(parents=True)
    path.write_text("base_url: https://api.example.com\ntimeout: 5\n")
    answer(shop, fake_runner, "http")
    assert main(["add", "driver", "http"]) == 0
    text = path.read_text()
    assert yaml.safe_load(text) == {"base_url": "https://api.example.com", "timeout": 5}
    assert "# timeout:" not in text and "# auth: bearer\n" in text


@pytest.mark.parametrize(
    ("binding", "words"),
    [
        ("shell", "allow_run"),
        ("mcp", "command or url"),
        ("jira", "email"),
        ("github", "SKEIN_DRIVERS__GITHUB__PRIVATE_KEY"),
    ],
)
def test_what_a_driver_needs_besides(
    shop: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    binding: str,
    words: str,
) -> None:
    answer(shop, fake_runner, binding)
    assert main(["add", "driver", binding]) == 0
    notes = [x for x in capsys.readouterr().out.splitlines() if x.startswith("note: ")]
    assert len(notes) == 1 and words in notes[0]


@pytest.mark.parametrize("args", [["local"], ["local", "--use", "ollama"]])
def test_local_is_a_service(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str], args: list[str]
) -> None:
    assert main(["add", "driver", *args]) == 2
    assert "uv run skein add service " in capsys.readouterr().err
    assert not fake_runner.calls


# add steps


@pytest.mark.parametrize("installed", [True, False])
@pytest.mark.parametrize("key", STEPS)
def test_a_step_package(
    shop: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    key: str,
    installed: bool,
) -> None:
    package = f"skein-steps-{key}"
    if installed:
        fake_runner.answer(CATALOG, installed_catalog(shop, package))
    assert main(["add", "steps", key]) == 0
    assert fake_runner.commands[0] == [
        "uv",
        "add",
        f"{package} @ {GH}skein-steps@main#subdirectory=packages/{key}",
    ]
    assert tomllib.loads((shop / "skein.toml").read_text())["use"]["steps"] == ["steps/", package]
    out = capsys.readouterr().out
    provider = catalog.default_driver(key).provider
    assert f"uv run skein add driver {key} --use {provider}\n" in out
    assert ("[inputs.env]" in out) is (key in ("github", "gitlab"))


@pytest.mark.parametrize("key", ["shell", "graphql", "local"])
def test_a_driver_without_a_step_package(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str], key: str
) -> None:
    assert main(["add", "steps", key]) == 2
    err = capsys.readouterr().err
    assert "no step package" in err and "skein make step" in err
    assert not fake_runner.calls


def test_a_new_project_with_these_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_runner: FakeRunner
) -> None:
    monkeypatch.chdir(tmp_path)
    for binding in ("github", "jira"):
        answer(tmp_path, fake_runner, binding)
    fake_runner.answer(["uv", "run", "skein", "check"], Completed(0))
    assert main(["init", "demo", "--steps", "data,github,jira"]) == 0
    root = tmp_path / "demo"
    data = tomllib.loads((root / "skein.toml").read_text())
    assert data["drivers"]["github"] == {"use": "skein_drivers_github:GitHubApi"}
    assert yaml.safe_load((root / "config/drivers/jira.yaml").read_text()) == {"base_url": None}
    assert Skein(root).check() == []
