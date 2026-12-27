"""`skein image build` (T3.2, docs/commands.md · image build). No test builds an image: a fake
records what the container command is asked."""

from __future__ import annotations

import hashlib
import tarfile
from pathlib import Path

import pytest
from skein.cli import main
from skein.storage.project_archive import project_files

from skein_tools import runner
from skein_tools.image import lock_of, repository
from skein_tools.runner import Completed, FakeRunner

GOLDEN = Path(__file__).parent / "golden"
LOCK = 'version = 1\nrequires-python = ">=3.12"\n'
HASH = hashlib.sha256(LOCK.encode()).hexdigest()
SHORT = HASH[:12]
SECRET = "sk-do-not-write-me"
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
options = { image = "registry.example.com:5000/pets/shop:1.4" }
"""
REPOSITORY = "registry.example.com:5000/pets/shop"


@pytest.fixture
def shop(project: Path, fake_runner: FakeRunner, monkeypatch: pytest.MonkeyPatch) -> Path:
    (project / "skein.toml").write_text(TOML)
    (project / "pyproject.toml").write_text(
        '[project]\nname = "shop"\nversion = "0"\nrequires-python = ">=3.12"\n'
    )
    (project / "uv.lock").write_text(LOCK)
    (project / "flows").mkdir()
    (project / "flows/a.skein").write_text("FLOW: A\n")
    (project / ".gitignore").write_text("private/\n")
    (project / "private").mkdir()
    (project / "private/key").write_text(SECRET)
    (project / ".env").write_text(f"SKEIN_DRIVERS__MODEL__API_KEY={SECRET}\n")
    monkeypatch.setenv("SKEIN_DRIVERS__MODEL__API_KEY", SECRET)
    fake_runner.found.update(docker="/bin/docker", podman="/bin/podman")
    return project


def tag_of(fake: FakeRunner, call: int = 0) -> str:
    args = fake.commands[call]
    return args[args.index("--tag") + 1]


def test_the_dockerfile_and_the_call(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["image", "build"]) == 0
    assert (shop / ".skein/Dockerfile").read_text() == (GOLDEN / "Dockerfile").read_text()
    tag = f"{REPOSITORY}:{SHORT}"
    build = ["docker", "build", "--file", ".skein/Dockerfile", "--tag", tag, ".skein"]
    assert fake_runner.calls == [(build, shop)]
    assert fake_runner.shown == [build]
    out = capsys.readouterr().out
    assert "+ .skein/Dockerfile" in out
    assert f'image = "{tag}"' in out and "[executors.box]" in out


def test_the_context_has_only_what_the_dockerfile_copies(shop: Path) -> None:
    assert main(["image", "build", "--full"]) == 0
    names = {p.name for p in (shop / ".skein").iterdir()}
    assert names == {".gitignore", "Dockerfile", "pyproject.toml", "uv.lock", "project.tar"}
    assert (shop / ".skein/uv.lock").read_bytes() == (shop / "uv.lock").read_bytes()
    assert main(["image", "build"]) == 0
    assert not (shop / ".skein/project.tar").exists()
    assert not [p for p in project_files(shop) if ".skein" in p.parts]  # nor in a snapshot


def test_full_has_the_project_and_no_secret(shop: Path, fake_runner: FakeRunner) -> None:
    (shop / ".runs/one").mkdir(parents=True)
    (shop / ".runs/one/run.json").write_text("{}")
    assert main(["image", "build", "--full"]) == 0
    assert (shop / ".skein/Dockerfile").read_text() == (GOLDEN / "Dockerfile.full").read_text()
    with tarfile.open(shop / ".skein/project.tar") as tar:
        names = set(tar.getnames())
    assert names == {".gitignore", "flows/a.skein", "pyproject.toml", "skein.toml", "uv.lock"}
    for path in (shop / ".skein").iterdir():
        assert SECRET.encode() not in path.read_bytes(), path
    name, _, end = tag_of(fake_runner).rpartition(":")
    assert name == REPOSITORY
    assert end.startswith(f"{SHORT}-full-") and len(end) == 12 + len("-full-") + 12


def test_the_tag_of_full_follows_the_content(shop: Path, fake_runner: FakeRunner) -> None:
    assert main(["image", "build", "--full"]) == 0
    first = tag_of(fake_runner)
    # Writing the new name of the image into skein.toml, as the command asks, is no new content.
    toml = shop / "skein.toml"
    toml.write_text(toml.read_text().replace(f"{REPOSITORY}:1.4", first))
    assert main(["image", "build", "--full"]) == 0
    assert tag_of(fake_runner, 1) == first
    (shop / "flows/a.skein").write_text("FLOW: B\n")
    assert main(["image", "build", "--full"]) == 0
    assert tag_of(fake_runner, 2) != first


def test_print_writes_and_runs_nothing(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_runner.found.clear()
    assert main(["image", "build", "--print"]) == 0
    assert capsys.readouterr().out == (GOLDEN / "Dockerfile").read_text()
    assert main(["image", "build", "--print", "--full"]) == 0
    assert capsys.readouterr().out == (GOLDEN / "Dockerfile.full").read_text()
    assert not (shop / ".skein").exists() and not fake_runner.calls


@pytest.mark.parametrize(
    ("options", "extra", "program"),
    [
        ("", [], "docker"),
        (', command = "/opt/bin/podman"', [], "/opt/bin/podman"),
        (', command = "podman"', ["--command", "docker"], "docker"),
        ("", ["--command", "podman"], "podman"),
    ],
)
def test_the_command(
    shop: Path, fake_runner: FakeRunner, options: str, extra: list[str], program: str
) -> None:
    fake_runner.found["/opt/bin/podman"] = "/opt/bin/podman"
    toml = shop / "skein.toml"
    toml.write_text(toml.read_text().replace(':1.4"', f':1.4"{options}'))
    assert main(["image", "build", "--push", *extra]) == 0
    build, push = fake_runner.commands
    assert build[:2] == [program, "build"]
    assert push == [program, "push", f"{REPOSITORY}:{SHORT}"]


def test_a_failed_build_is_not_pushed(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    lock = LOCK + (
        '[[package]]\nname = "skein"\nversion = "1"\n'
        'source = { git = "https://github.com/iRavenIO/Skein?branch=main#abc" }\n'
    )
    (shop / "uv.lock").write_text(lock)
    fake_runner.answer(["docker", "build"], Completed(1))
    assert main(["image", "build", "--push"]) == 1
    assert len(fake_runner.calls) == 1
    err = capsys.readouterr().err
    assert "docker build" in err and "+ .skein/Dockerfile" in err
    assert "--secret id=netrc,src=" in err  # the lock names a git repository
    assert "--secret id=netrc,env=" in err


NETRC = "machine github.com login x-access-token password ghp_do-not-show-me"


@pytest.mark.parametrize("program", ["docker", "podman"])
@pytest.mark.parametrize("secret", ["id=netrc,env=SKEIN_NETRC", "id=netrc,src=/home/me/.netrc"])
def test_a_build_secret_goes_to_the_command_as_it_is(
    shop: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    program: str,
    secret: str,
) -> None:
    monkeypatch.setenv("SKEIN_NETRC", NETRC)
    command = ["image", "build", "--command", program, "--push", "--secret", secret]
    assert main(command) == 0
    build, push = fake_runner.commands
    tag = f"{REPOSITORY}:{SHORT}"
    file = ".skein/Dockerfile"
    assert build == [program, "build", "--file", file, "--tag", tag, "--secret", secret, ".skein"]
    assert push == [program, "push", tag]
    said = capsys.readouterr()
    assert "ghp_" not in said.out + said.err + str(fake_runner.calls)
    for path in (shop / ".skein").iterdir():
        assert b"ghp_" not in path.read_bytes(), path


def test_the_build_finds_the_secret_in_its_environment(
    shop: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With the real runner and a script in place of docker."""
    folder = tmp_path_factory.mktemp("bin")
    docker = folder / "docker"
    docker.write_text(f'#!/bin/sh\nprintf %s "$SKEIN_NETRC" > "{folder}/seen"\n')
    docker.chmod(0o755)
    toml = shop / "skein.toml"
    toml.write_text(toml.read_text().replace(':1.4"', f':1.4", command = "{docker}"'))
    monkeypatch.setattr(runner, "RUNNER", runner.SubprocessRunner())
    monkeypatch.setenv("SKEIN_NETRC", NETRC)
    assert main(["image", "build", "--secret", "id=netrc,env=SKEIN_NETRC"]) == 0
    assert (folder / "seen").read_text() == NETRC


@pytest.mark.parametrize(
    "secret",
    [
        NETRC,
        "",
        "id=netrc",
        "id=netrc,env=",
        "id=netrc,env=ghp_not-a-name",
        "id=netrc,src=",
        "id=netrc,src=a,env=SKEIN_NETRC",
        "id=other,env=SKEIN_NETRC",
        "id=netrc,env=ghp_a_token_and_no_name",  # not set
        "id=netrc,env=EMPTY",
    ],
)
def test_a_build_secret_that_cannot_work(
    shop: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    secret: str,
) -> None:
    monkeypatch.setenv("SKEIN_NETRC", NETRC)
    monkeypatch.setenv("EMPTY", "")
    assert main(["image", "build", "--secret", secret]) == 2
    err = capsys.readouterr().err
    assert "--secret" in err and "id=netrc,env=" in err
    assert "ghp_" not in err  # it may be the token itself
    assert not fake_runner.calls and not (shop / ".skein").exists()


def test_a_failed_build_with_a_secret_asks_for_its_rights(
    shop: Path,
    fake_runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (shop / "uv.lock").write_text(
        LOCK + '[[package]]\nname = "skein"\nversion = "1"\nsource = { git = "https://a/b#c" }\n'
    )
    monkeypatch.setenv("SKEIN_NETRC", NETRC)
    fake_runner.answer(["docker", "build"], Completed(1))
    assert main(["image", "build", "--secret", "id=netrc,env=SKEIN_NETRC"]) == 1
    err = capsys.readouterr().err
    assert "may read" in err and "ghp_" not in err


def test_a_failed_push(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_runner.answer(["docker", "push"], Completed(1))
    assert main(["image", "build", "--push"]) == 1
    assert "docker login" in capsys.readouterr().err


def test_without_a_lock_it_says_uv_lock(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    (shop / "uv.lock").unlink()
    for extra in ([], ["--print"]):
        assert main(["image", "build", *extra]) == 2
        assert "uv lock" in capsys.readouterr().err
    assert not fake_runner.calls and not (shop / ".skein").exists()


@pytest.mark.parametrize("source", ['directory = "../own"', 'editable = "libs/own"'])
def test_a_package_from_a_folder_is_refused(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str], source: str
) -> None:
    (shop / "uv.lock").write_text(
        LOCK
        + '[[package]]\nname = "shop"\nversion = "0"\nsource = { virtual = "." }\n'
        + f'[[package]]\nname = "own"\nversion = "0"\nsource = {{ {source} }}\n'
    )
    assert main(["image", "build"]) == 2
    err = capsys.readouterr().err
    assert "own" in err and "shop" not in err.replace(str(shop), "")
    assert not fake_runner.calls


def test_which_instance(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    toml = shop / "skein.toml"
    toml.write_text(TOML + '\n[executors.gpu]\ntype = "docker"\noptions = { image = "cuda" }\n')
    assert main(["image", "build"]) == 2
    err = capsys.readouterr().err
    assert "--instance" in err and "box, gpu" in err
    assert main(["image", "build", "--instance", "gpu"]) == 0
    assert tag_of(fake_runner) == f"cuda:{SHORT}"
    assert main(["image", "build", "--instance", "nope"]) == 2
    assert main(["image", "build", "--instance", "local"]) == 2
    assert "image" in capsys.readouterr().err


def test_no_instance_with_an_image(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (shop / "skein.toml").write_text('[use]\nsteps = ["steps/"]\n')
    assert main(["image", "build"]) == 2
    assert "skein add executor docker" in capsys.readouterr().err


def test_the_command_is_not_installed(
    shop: Path, fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_runner.found["docker"] = None
    assert main(["image", "build"]) == 2
    assert "docker" in capsys.readouterr().err
    assert not (shop / ".skein").exists()


@pytest.mark.parametrize("image", ["--privileged", "a b", "a;b", ""])
def test_a_name_that_is_no_image(shop: Path, fake_runner: FakeRunner, image: str) -> None:
    toml = shop / "skein.toml"
    toml.write_text(toml.read_text().replace(f"{REPOSITORY}:1.4", image))
    assert main(["image", "build"]) == 2
    assert not fake_runner.calls


@pytest.mark.parametrize(
    ("place", "extra", "said"),
    [
        ('store = "direct"\nproject = "image"', [], "--full"),
        ('store = "direct"\nproject = "image"', ["--full"], None),
        ("", ["--full"], 'project = "image"'),
    ],
)
def test_an_image_that_does_not_fit_the_instance(
    shop: Path,
    capsys: pytest.CaptureFixture[str],
    place: str,
    extra: list[str],
    said: str | None,
) -> None:
    toml = shop / "skein.toml"
    toml.write_text(toml.read_text().replace('offers = ["container"]', place))
    assert main(["image", "build", *extra]) == 0
    out = capsys.readouterr().out
    assert ("note:" in out) is (said is not None)
    assert said is None or said in out


@pytest.mark.parametrize(
    ("requires", "file", "version"),
    [
        (">=3.11,<3.14", None, "3.11"),
        ("~=3.13.0", None, "3.13"),
        (">=3.11", "3.13\n", "3.13"),
        (">=3.11", "cpython-3.14.1\n", "3.14"),
    ],
)
def test_the_python_of_the_project(
    shop: Path,
    capsys: pytest.CaptureFixture[str],
    requires: str,
    file: str | None,
    version: str,
) -> None:
    (shop / "pyproject.toml").write_text(f'[project]\nname="a"\nrequires-python="{requires}"\n')
    if file is not None:
        (shop / ".python-version").write_text(file)
    assert main(["image", "build", "--print"]) == 0
    assert f"python:{version}-slim-bookworm\n" in capsys.readouterr().out


def test_names_of_images() -> None:
    assert repository("shop") == repository("shop:1") == "shop"
    assert repository("host:5000/shop") == "host:5000/shop"
    assert repository("host:5000/shop:1@sha256:" + "a" * 64) == "host:5000/shop"
    assert lock_of(f"host:5000/shop:{SHORT}") == SHORT
    assert lock_of(f"shop:{SHORT}-full-{SHORT}") == SHORT
    assert lock_of("shop:1.4") is lock_of("shop") is None


def test_outside_a_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["image", "build"]) == 2
