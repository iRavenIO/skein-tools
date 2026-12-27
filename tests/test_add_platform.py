"""`skein add executor`, `skein add store` and `skein add tracer` (T3.3, docs/commands.md)."""

from __future__ import annotations

import importlib
import re
import tomllib
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any

import pytest
from skein import Skein
from skein.cli import main
from skein.sdk.settings import settings_defs
from skein_executors_docker.options import KNOWN, RESOURCES
from skein_tracing_otlp import Otlp

from skein_tools import catalog
from skein_tools.runner import Completed, FakeRunner
from tests.answers import script_config

PLATFORM = "git+https://github.com/iRavenIO/skein-platform@main#subdirectory=packages/"
DOCKER = ["uv", "add", f"skein-executors-docker @ {PLATFORM}executors-docker"]
S3 = ["uv", "add", f"skein-stores-s3 @ {PLATFORM}stores-s3"]
OTLP = ["uv", "add", f"skein-tracing-otlp @ {PLATFORM}tracing-otlp"]
HEADERS = "SKEIN_SERVICES__TRACING__HEADERS"
KEY = "SKEIN_DRIVERS__STORAGE__ACCESS_KEY_ID"


@pytest.fixture
def shop(project: Path, fake_runner: FakeRunner, monkeypatch: pytest.MonkeyPatch) -> Path:
    (project / "pyproject.toml").write_text('[project]\nname = "My Shop"\ndependencies = []\n')
    (project / "steps").mkdir()
    script_config(fake_runner, "storage", "s3")
    monkeypatch.delenv(KEY, raising=False)
    return project


def toml(root: Path) -> dict[str, Any]:
    return tomllib.loads((root / "skein.toml").read_text())


@pytest.mark.parametrize("part", catalog.PLATFORM, ids=lambda p: p.package)
def test_the_catalog_agrees_with_the_installed_packages(part: catalog.Part) -> None:
    names = {e.name for e in entry_points(group=f"skein.{part.kind}s")}
    assert part.name in names
    importlib.import_module(part.package.replace("-", "_"))
    assert catalog.repository_of(part.package).name == "skein-platform"


# add executor


def test_an_executor_in_a_project_without_one(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["add", "executor", "docker"]) == 0
    assert fake_runner.commands == [DOCKER]
    executors = toml(shop)["executors"]
    assert executors["order"] == ["local", "docker"]
    assert executors["local"] == {"type": "local"}
    assert executors["docker"] == {
        "type": "docker",
        "offers": ["container"],
        "store": "direct",
        "project": "mounted",
        "options": {"image": "my-shop"},
    }
    assert not Skein(shop).problems
    out = capsys.readouterr().out
    assert "~ skein.toml" in out and "skein image build" in out
    before = (shop / "skein.toml").read_text()
    assert main(["add", "executor", "docker"]) == 0
    assert (shop / "skein.toml").read_text() == before


def test_every_setting_of_the_executor_is_there_with_a_comment(shop: Path) -> None:
    assert main(["add", "executor", "docker"]) == 0
    path = shop / "skein.toml"
    text = path.read_text()
    # The settings that are switched off: `# key = value  # what it is`, and the table of a tag.
    path.write_text(
        re.sub(r'^# (?=[a-z_]+ = |\[executors\.docker\.tags\."size:large"\])', "", text, flags=re.M)
    )
    docker = toml(shop)["executors"]["docker"]
    assert set(docker["options"]) == set(KNOWN)
    assert set(docker["tags"]["size:large"]) <= set(RESOURCES)
    assert not Skein(shop).problems
    for line in text.splitlines():
        if re.match(r"(# )?(offers|store|project|image|command|network|user|cpu|gpus) = ", line):
            assert re.search(r"\S +# \w", line), line


def test_an_executor_beside_others(shop: Path) -> None:
    path = shop / "skein.toml"
    path.write_text(
        '[use]\nsteps = ["steps/"]\n\n[executors]\norder = ["laptop"]  # mine\n\n'
        '[executors.laptop]\ntype = "local"\n\n[config]\na = 1\n'
    )
    assert main(["add", "executor", "docker"]) == 0
    assert toml(shop)["executors"]["order"] == ["laptop", "docker"]
    assert "# mine" in path.read_text() and toml(shop)["config"] == {"a": 1}
    assert "local" not in toml(shop)["executors"]


def test_an_instance_of_the_type_is_kept(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    text = '[executors.box]\ntype = "docker"\noptions = { image = "a:1" }\n'
    (shop / "skein.toml").write_text(text)
    assert main(["add", "executor", "docker"]) == 0
    assert (shop / "skein.toml").read_text() == text
    assert fake_runner.commands == [DOCKER]
    assert "[executors.box]" in capsys.readouterr().out


@pytest.mark.parametrize(
    "text",
    ['executors = { box = { type = "local" } }\n', '[executors.docker]\ntype = "local"\n'],
)
def test_a_file_that_cannot_be_edited(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    (shop / "skein.toml").write_text(text)
    assert main(["add", "executor", "docker"]) == 2
    assert (shop / "skein.toml").read_text() == text and not fake_runner.calls
    assert "skein.toml" in capsys.readouterr().err


def test_uv_fails(shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]) -> None:
    before = (shop / "skein.toml").read_text()
    fake_runner.answer(["uv", "add"], Completed(1, "", "no access"))
    for args in (["executor", "docker"], ["store", "s3"]):
        assert main(["add", *args]) == 1
        assert "no access" in capsys.readouterr().err
    assert (shop / "skein.toml").read_text() == before


# add store


def test_a_store(shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["add", "store", "s3"]) == 0
    assert fake_runner.commands[0] == S3
    data = toml(shop)
    assert data["store"] == {"url": "s3://my-bucket/my-shop", "binding": "storage"}
    assert data["drivers"]["storage"] == {"use": "skein_drivers_s3:S3Files"}
    assert not Skein(shop).problems
    assert f"{KEY}=" in (shop / ".env.example").read_text().splitlines()
    assert (shop / "config/drivers/storage.yaml").is_file()
    out = capsys.readouterr().out
    assert f"set {KEY}" in out and "my-bucket" in out
    before = (shop / "skein.toml").read_text()
    assert main(["add", "store", "s3"]) == 0
    assert (shop / "skein.toml").read_text() == before


def test_every_setting_of_the_store_is_there(shop: Path) -> None:
    assert main(["add", "store", "s3"]) == 0
    path = shop / "skein.toml"
    path.write_text(path.read_text().replace("# cache =", "cache ="))
    assert set(toml(shop)["store"]) == {"url", "binding", "cache"}
    assert not Skein(shop).problems


@pytest.mark.parametrize(
    "text",
    [
        '[store]\nurl = "file://runs"\n',
        '[drivers.storage]\nuse = "skein_drivers_files:LocalFiles"\n',
    ],
)
def test_another_store_or_binding_is_not_replaced(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    (shop / "skein.toml").write_text(text)
    assert main(["add", "store", "s3"]) == 2
    assert (shop / "skein.toml").read_text() == text and not fake_runner.calls
    assert "skein.toml" in capsys.readouterr().err


def test_a_store_of_the_same_kind_is_kept(shop: Path, fake_runner: FakeRunner) -> None:
    text = '[store]\nurl = "s3://ours/x"\nbinding = "b"\n\n[drivers.b]\nuse = "m:C"\n'
    (shop / "skein.toml").write_text(text)
    assert main(["add", "store", "s3"]) == 0
    assert (shop / "skein.toml").read_text() == text and fake_runner.commands == [S3]


# add tracer, and what the catalog does not have


def test_a_tracer(
    shop: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(HEADERS, raising=False)
    assert main(["add", "tracer", "otlp"]) == 0
    assert fake_runner.commands == [OTLP]
    assert toml(shop)["tracing"] == {
        "use": "otlp",
        "endpoint": "http://localhost:4318",
        "service_name": "my-shop",
    }
    assert not Skein(shop).problems and Skein(shop).config.tracing.use == "otlp"
    assert (shop / ".env.example").read_text() == f"{HEADERS}=\n"
    out = capsys.readouterr().out
    assert "~ skein.toml" in out and "+ .env.example" in out and HEADERS in out
    before = (shop / "skein.toml").read_text()
    assert main(["add", "tracer", "otlp"]) == 0
    assert (shop / "skein.toml").read_text() == before
    assert "it is kept" in capsys.readouterr().out


def test_every_setting_of_the_tracer_is_there_with_a_comment(shop: Path) -> None:
    assert main(["add", "tracer", "otlp"]) == 0
    path = shop / "skein.toml"
    text = path.read_text()
    path.write_text(re.sub(r"^# (?=[a-z_]+ = )", "", text, flags=re.M))
    known = {s.name for s in settings_defs(Otlp.Config) if not s.secret} | {
        "use",
        "max_capture_bytes",
    }
    assert set(toml(shop)["tracing"]) == known
    assert not Skein(shop).problems
    for line in text[text.index("[tracing]") :].splitlines()[1:]:
        assert re.search(r"\S +# \w", line), line


def test_another_tracer_is_not_replaced(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    text = '[tracing]\nuse = "file"\n'
    (shop / "skein.toml").write_text(text)
    assert main(["add", "tracer", "otlp"]) == 2
    assert (shop / "skein.toml").read_text() == text and not fake_runner.calls
    assert "[tracing]" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("args", "known"),
    [(["executor", "kubernetes"], "docker"), (["store", "gcs"], "s3"), (["tracer", "x"], "otlp")],
)
def test_an_unknown_part(
    shop: Path, capsys: pytest.CaptureFixture[str], args: list[str], known: str
) -> None:
    assert main(["add", *args]) == 2
    assert f"known: {known}" in capsys.readouterr().err


def test_outside_a_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["add", "executor", "docker"]) == 2
