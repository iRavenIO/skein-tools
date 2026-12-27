"""`skein add service` (T3.5, docs/commands.md · add service)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
from skein import Skein
from skein.cli import main
from skein.sdk.settings import settings_defs
from skein_drivers_local import ModelServer
from skein_drivers_local.server import RUNNERS
from skein_drivers_local.timestral import INSTALL

from skein_tools import catalog
from skein_tools.runner import Completed, FakeRunner

LOCAL = "git+https://github.com/iRavenIO/skein-drivers@main#subdirectory=packages/local"
OLLAMA = ["uv", "add", f"skein-drivers-local[ollama] @ {LOCAL}"]
USE = "skein_drivers_local:ModelServer"
CORE_KEYS = {"use", "requires", "ready_timeout"}
ADD = ["add", "service"]


@pytest.fixture
def shop(project: Path) -> Path:
    (project / "pyproject.toml").write_text('[project]\nname = "shop"\ndependencies = []\n')
    (project / "steps").mkdir()
    return project


def services(root: Path) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = tomllib.loads((root / "skein.toml").read_text())["services"]
    return found


def test_a_service(shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([*ADD, "assistant", "--model", "gemma4"]) == 0
    assert fake_runner.commands[0] == OLLAMA
    assert services(shop) == {
        "assistant": {
            "use": USE,
            "ready_timeout": "30 min",
            "runner": "ollama",
            "model": "gemma4",
            "port": 18080,
        }
    }
    sk = Skein(shop)
    assert not sk.problems and not sk.config.problems
    ModelServer.Config(**sk.config.services["assistant"].settings)  # the service takes them
    out = capsys.readouterr().out
    assert "SERVE the model [assistant]" in out and "WITH the model [assistant]" in out
    assert "~ skein.toml" in out and "Timestral" not in out


def test_every_setting_is_there_with_a_comment(shop: Path) -> None:
    assert main([*ADD, "assistant", "--model", "gemma4"]) == 0
    path = shop / "skein.toml"
    text = path.read_text()
    known = {item.name for item in settings_defs(ModelServer.Config)} | CORE_KEYS
    path.write_text(re.sub(rf"^# (?=({'|'.join(known)}) = )", "", text, flags=re.M))
    assert set(services(shop)["assistant"]) == known
    assert not Skein(shop).problems
    for line in text.splitlines():
        if re.match(rf"(# )?({'|'.join(known - {'use'})}) = ", line):
            assert re.search(r"\S +# \w", line), line


def test_a_forecasting_model(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = [*ADD, "trend", "--runner", "transformers", "--model", "mistralai/Timestral-5M"]
    assert main(args) == 0
    assert services(shop)["trend"]["runner"] == "transformers"
    out = capsys.readouterr().out
    assert INSTALL in out  # the package of Mistral, at the commit that the runner knows
    assert "licence" in out and "20 million" in out


def test_two_services_have_two_ports(shop: Path, fake_runner: FakeRunner) -> None:
    with (shop / "skein.toml").open("a") as toml:
        toml.write('\n[services.old]\nuse = "m:C"\nport = 18081\n\n[services.log2]\nuse = "m:C"\n')
    assert main([*ADD, "one", "--model", "a"]) == 0
    assert main([*ADD, "two", "--model", "b"]) == 0
    assert services(shop)["one"]["port"] == 18080
    assert services(shop)["two"]["port"] == 18082


def test_a_service_that_is_there_is_kept(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([*ADD, "assistant", "--model", "gemma4"]) == 0
    before = (shop / "skein.toml").read_text()
    fake_runner.calls.clear()
    assert main([*ADD, "assistant", "--model", "other"]) == 2
    assert "[services.assistant]" in capsys.readouterr().err
    assert (shop / "skein.toml").read_text() == before and not fake_runner.calls


@pytest.mark.parametrize(
    ("args", "words"),
    [
        (["my-model", "--model", "a"], "letters, digits and _"),
        (["log", "--model", "a"], "service of the core"),
        (["tracing", "--model", "a"], "service of the core"),
        (["files", "--model", "a"], "[drivers.files]"),
        (["x", "--model", 'a"\nb = "c'], "the name of the model"),
        (["x", "--model", ""], "the name of the model"),
        (["x", "--model", "a", "--runner", "vllm"], "known: ollama, transformers"),
    ],
)
def test_what_is_refused(
    shop: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    words: str,
) -> None:
    with (shop / "skein.toml").open("a") as toml:
        toml.write('\n[drivers.files]\nuse = "skein_drivers_files:LocalFiles"\n')
    before = (shop / "skein.toml").read_text()
    assert main([*ADD, *args]) == 2
    assert words in capsys.readouterr().err
    assert (shop / "skein.toml").read_text() == before and not fake_runner.calls


def test_uv_fails(shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]) -> None:
    before = (shop / "skein.toml").read_text()
    fake_runner.answer(["uv", "add"], Completed(1, "", "no access"))
    assert main([*ADD, "assistant", "--model", "gemma4"]) == 1
    assert "no access" in capsys.readouterr().err
    assert (shop / "skein.toml").read_text() == before


def test_the_catalog_agrees_with_the_installed_package() -> None:
    assert [r.name for r in catalog.RUNNERS] == list(RUNNERS)
    assert catalog.SERVICE == USE
