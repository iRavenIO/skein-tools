"""`skein doctor` (T3.3, docs/commands.md · doctor). No container command is run."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from skein.cli import main

from skein_tools.runner import FakeRunner

LOCK = "version = 1\n"
SHORT = hashlib.sha256(LOCK.encode()).hexdigest()[:12]
OTHER = "0" * 12
STEP = '''\
from skein import when


@when("{text} is sent", env=["SHOP_TOKEN:secret"])
def send(ctx, text: str):
    """Send a text."""
'''
FLOW = """\
FLOW: Send
  WHEN "a" is sent
  WHEN "b" is sent
    REQUIRES a place of its own [container]
"""
TOML = """\
[use]
steps = ["steps/"]

[executors]
order = ["local", "box"]

[executors.local]
type = "local"

[executors.box]
type = "docker"
offers = ["container"]
options = { image = "shop:IMAGE" }
"""


@pytest.fixture
def shop(project: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    write(project, f"shop:{SHORT}")
    (project / "uv.lock").write_text(LOCK)
    (project / "steps").mkdir()
    (project / "steps/send.py").write_text(STEP)
    (project / "flows").mkdir()
    (project / "flows/send.skein").write_text(FLOW)
    monkeypatch.setenv("SHOP_TOKEN", "sk-never-show-me")
    return project


def write(root: Path, image: str, more: str = "", old: str = "", new: str = "") -> None:
    text = TOML.replace("shop:IMAGE", image)
    (root / "skein.toml").write_text((text.replace(old, new) if old else text) + more)


def parts(text: str) -> dict[str, dict[str, str]]:
    """instance -> what is printed under it -> its text"""
    found: dict[str, dict[str, str]] = {}
    name = ""
    for line in text.splitlines():
        if line and not line.startswith(" "):
            name = line
            found[name] = {}
        elif line.strip():
            key, _, value = line.strip().partition(" ")
            found[name][key] = value.strip()
    return found


def test_all_is_well(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    said = parts(out)
    assert list(said) == ["local", "box"]
    assert said["local"] == {
        "type": "local, installed",
        "store": "direct",
        "project": "mounted",
        "secrets": "none missing (1 needed)",
    }
    assert said["box"]["type"] == "docker, installed"
    assert said["box"]["image"] == f"shop:{SHORT}, built for this uv.lock"
    assert said["box"]["secrets"] == "none missing (1 needed)"
    assert "sk-never-show-me" not in out and not fake_runner.calls


def test_a_missing_secret(
    shop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("SHOP_TOKEN")
    assert main(["doctor"]) == 2
    said = parts(capsys.readouterr().out)
    assert said["local"]["secrets"] == said["box"]["secrets"] == "missing: SHOP_TOKEN"
    (shop / "my.env").write_text("SHOP_TOKEN=x\n")
    assert main(["doctor", "--env", "my.env"]) == 0
    assert main(["doctor", "--env", "nope.env"]) == 2


def test_the_secrets_of_drivers_and_of_the_store(
    shop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("ACCESS_KEY_ID", "SECRET_ACCESS_KEY"):
        monkeypatch.delenv(f"SKEIN_DRIVERS__STORAGE__{name}", raising=False)
    monkeypatch.delenv("SKEIN_DRIVERS__MODEL__API_KEY", raising=False)
    more = (
        '\n[store]\nurl = "s3://b/x"\nbinding = "storage"\n'
        '\n[drivers.storage]\nuse = "skein_drivers_s3:S3Files"\n'
        '\n[drivers.model]\nuse = "skein_drivers_model.anthropic:AnthropicModel"\n'
    )
    write(
        shop,
        f"shop:{SHORT}",
        more,
        'offers = ["container"]',
        'offers = ["container"]\nstore = "sync"',
    )
    step = shop / "steps/send.py"
    step.write_text(step.read_text().replace("env=[", 'drivers={"model": ["structured"]}, env=['))
    assert main(["doctor"]) == 2
    said = parts(capsys.readouterr().out)
    assert said["box"]["store"] == "sync" and said["box"]["project"] == "snapshot"
    model = "SKEIN_DRIVERS__MODEL__API_KEY"
    assert said["local"]["secrets"] == f"missing: {model}"
    missing = said["box"]["secrets"].removeprefix("missing: ").split(", ")
    assert set(missing) == {
        model,
        "SKEIN_DRIVERS__STORAGE__ACCESS_KEY_ID",
        "SKEIN_DRIVERS__STORAGE__SECRET_ACCESS_KEY",
    }


INSTEAD = '''

@otherwise("a person is told", env=["PERSON_TOKEN:secret"], needs=["container"])
def tell(ctx):
    """Tell a person."""
'''


@pytest.mark.parametrize(
    "flow",
    [
        'FLOW: Send\n  WHEN "a" is sent\n    OTHERWISE a person is told\n',
        'FLOW: Send\n  RUN [Mail]\n\n  SCENARIO: Mail\n    WHEN "a" is sent\n'
        "    OTHERWISE a person is told\n",
    ],
    ids=["of a line", "of a scenario"],
)
def test_an_otherwise_needs_its_secrets_on_its_own_instance(
    shop: Path, flow: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("PERSON_TOKEN", raising=False)
    step = STEP.replace("import when", "import otherwise, when")
    (shop / "steps/send.py").write_text(step + INSTEAD)
    (shop / "flows/send.skein").write_text(flow)
    assert main(["doctor"]) == 2
    said = parts(capsys.readouterr().out)
    assert said["local"]["secrets"] == "none missing (1 needed)"
    assert said["box"]["secrets"] == "missing: PERSON_TOKEN"


@pytest.mark.parametrize(
    ("image", "said", "status"),
    [
        (f"shop:{OTHER}", "built for another uv.lock", 2),
        (f"shop:{OTHER}-full-{OTHER}", "built for another uv.lock", 2),
        ("shop:1.4", "its tag does not say for which uv.lock", 0),
    ],
)
def test_the_image(
    shop: Path, capsys: pytest.CaptureFixture[str], image: str, said: str, status: int
) -> None:
    write(shop, image)
    assert main(["doctor"]) == status
    text = parts(capsys.readouterr().out)["box"]["image"]
    assert text.startswith(f"{image}, {said}") and "skein image build" in text


def test_an_image_without_the_project(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    offers = 'offers = ["container"]'
    write(shop, f"shop:{SHORT}", "", offers, f'{offers}\nproject = "image"')
    assert main(["doctor"]) == 2
    assert "skein image build --full" in parts(capsys.readouterr().out)["box"]["image"]
    write(shop, f"shop:{SHORT}-full-{OTHER}", "", offers, f'{offers}\nproject = "image"')
    assert main(["doctor"]) == 0


def test_no_lock(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (shop / "uv.lock").unlink()
    assert main(["doctor"]) == 2
    assert "no uv.lock" in parts(capsys.readouterr().out)["box"]["image"]


def test_a_type_that_is_not_installed(
    shop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from skein.executors.local import LocalExecutor

    monkeypatch.setattr("skein.registry.load_executors", lambda problems: {"local": LocalExecutor})
    assert main(["doctor"]) == 2
    said = parts(capsys.readouterr().out)
    assert said["local"]["type"] == "local, installed"
    assert said["box"]["type"] == "docker, not installed: uv run skein add executor docker"
    assert said["box"]["secrets"].startswith("not asked")


def test_an_option_that_the_type_refuses(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(shop, f"shop:{SHORT}", "", " }", ", colour = 1 }")
    assert main(["doctor"]) == 2
    assert "colour" in parts(capsys.readouterr().out)["box"]["type"]


def test_a_type_that_cannot_say(
    shop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def silent(self: object, names: object) -> list[str]:
        raise RuntimeError("no answer")

    monkeypatch.setattr("skein_executors_docker.DockerExecutor.check_secrets", silent)
    assert main(["doctor"]) == 2
    assert "no answer" in parts(capsys.readouterr().out)["box"]["secrets"]


def test_a_flow_that_cannot_be_planned(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (shop / "flows/bad.skein").write_text("FLOW: Bad\n  WHEN\n")
    assert main(["doctor"]) == 2
    err = capsys.readouterr().err
    assert "flows/bad.skein" in err and "skein check" in err


def test_a_broken_configuration(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (shop / "skein.toml").write_text("[use\n")
    assert main(["doctor"]) == 2
    assert "cannot load skein.toml" in capsys.readouterr().err


def test_outside_a_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["doctor"]) == 2
