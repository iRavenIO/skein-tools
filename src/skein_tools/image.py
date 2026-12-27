"""`skein image build`: an image with the packages of `uv.lock` for the workers of an executor
instance (docs/commands.md · image build; core docs/16 · Project code)."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import tarfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from skein import Skein, look
from skein.env.config import ExecutorInstance, load_config
from skein.registry.settings import resolve_log_service
from skein.storage.project_archive import lock_hash, write_archive

from skein_tools import runner, shown
from skein_tools.project import Changes, find_project
from skein_tools.shown import NO_PROJECT, Refusal
from skein_tools.templates import render

FOLDER = ".skein"  # the build context: only what the Dockerfile copies
ARCHIVE = "project.tar"
COMMANDS = ("docker", "podman")
SHORT = 12  # of a SHA-256, in a tag
NOT_BUILT = "The words of the program that builds are above."
_IMAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@-]*")
_BUILT = re.compile(rf"([0-9a-f]{{{SHORT}}})(-full-[0-9a-f]{{{SHORT}}})?")
# The build secret of the Dockerfile. Docker and Podman take both forms.
_SECRET = re.compile(r"id=netrc,(?:env=([A-Za-z_][A-Za-z0-9_]*)|src=[^,]+)")
_REQUIRES = re.compile(r"(?:>=|==|~=)\s*3\.(\d+)")


class ImageCommand:
    help = "Build the image for the workers of an executor instance (image build)."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        what = parser.add_subparsers(dest="what", required=True, metavar="build")
        new = what.add_parser(
            "build", help="Build an image from uv.lock.", description="Build an image from uv.lock."
        )
        new.add_argument(
            "--instance", default=None, metavar="NAME", help="the executor instance it is for"
        )
        new.add_argument("--full", action="store_true", help="put the project into it too")
        new.add_argument("--push", action="store_true", help="push it after the build")
        # Not `command`: the parser of the core keeps the name of the `skein` command there.
        new.add_argument(
            "--command",
            dest="program",
            choices=COMMANDS,
            default=None,
            metavar="PROGRAM",
            help="what builds it",
        )
        new.add_argument(
            "--secret",
            default=None,
            metavar="id=netrc,env=<variable>",
            help="a login for private repositories, from a variable or from a file (src=<file>)",
        )
        new.add_argument(
            "--print", dest="show", action="store_true", help="print the Dockerfile, do nothing"
        )

    def run(self, args: argparse.Namespace) -> int:
        return image_build(
            args.instance, args.full, args.push, args.program, args.show, args.secret
        )


# The names of images


def _split(image: str) -> tuple[str, str]:
    """The repository and the tag. The port of a registry is no tag."""
    name = image.partition("@")[0]
    folder, slash, last = name.rpartition("/")
    base, _, tag = last.partition(":")
    return folder + slash + base, tag


def repository(image: str) -> str:
    return _split(image)[0]


def lock_of(image: str) -> str | None:
    """The start of the lock hash in a tag that this command made, else None."""
    found = _BUILT.fullmatch(_split(image)[1])
    return found[1] if found else None


def has_project(image: str) -> bool:
    """Whether the tag is one of `--full`."""
    found = _BUILT.fullmatch(_split(image)[1])
    return found is not None and found[2] is not None


# What the image is made from


@dataclass(frozen=True)
class Target:
    """The instance that the image is for."""

    instance: ExecutorInstance
    image: str
    command: str


def _target(project: Path, name: str | None, command: str | None) -> Target:
    instances = load_config(project).executors
    with_image = [n for n, found in instances.items() if "image" in found.options]
    if name is None:
        if not with_image:
            raise Refusal(
                "no executor instance of skein.toml has an image; run skein add executor docker",
                "The image is built for the workers of an executor instance.",
                "Add one, then run the command again: uv run skein add executor docker",
                seen=(
                    "no executor instance of skein.toml has an image",
                    "Add one, then run the command again: uv run skein add executor docker",
                ),
            )
        if len(with_image) > 1:
            raise Refusal(
                f"choose one with --instance: {', '.join(with_image)}",
                "Each of these executor instances has an image of its own.",
                f"Name one, such as: uv run skein image build --instance {with_image[0]}",
            )
        name = with_image[0]
    elif name not in with_image:
        known = ", ".join(with_image) or "none"
        raise Refusal(
            f"no executor instance {name!r} with an image; known: {known}",
            "An instance has an image when its options in skein.toml name one.",
            "Name a known one after --instance, or write image in the options of this one.",
        )
    options = instances[name].options
    image = options["image"]
    if not isinstance(image, str) or not _IMAGE.fullmatch(image):
        raise Refusal(
            f"executors.{name}.options.image is not the name of an image: {image!r}",
            "The tag of the new image is made from this name.",
            f'Correct it in skein.toml, such as: image = "{name}"',
        )
    program = command or options.get("command", COMMANDS[0])
    if not isinstance(program, str) or Path(program).name not in COMMANDS:
        raise Refusal(
            f"executors.{name}.options.command must be docker or podman",
            "The command builds with one of these two programs.",
            "Correct it in skein.toml, or name the program after --command.",
        )
    if runner.get().which(program) is None:
        raise Refusal(
            f"{program} is not installed, or not on the PATH",
            "It builds the image.",
            "Install it, or name the other program after --command: docker or podman.",
        )
    return Target(instances[name], image, program)


def _check_secret(secret: str) -> None:
    """The message never repeats the text: someone may have written the token itself there."""
    found = _SECRET.fullmatch(secret)
    if found is None:
        raise Refusal(
            "--secret must be id=netrc,env=<variable> or id=netrc,src=<a netrc file>; "
            "it names the login and does not hold it",
            "A command line is not a place for a token: other programs can read it there.",
            "Put the text of the netrc file into a variable, and give the name of the variable.",
        )
    if found[1] and not os.environ.get(found[1]):
        do = "Export the variable with the text of a netrc file, then run the command again."
        raise Refusal(
            "the variable of --secret id=netrc,env=<variable> is not set, or empty",
            "The build takes the login for private repositories from it.",
            do,
            seen=("the variable that --secret names is not set, or empty", do),
        )


def _python(project: Path) -> str:
    """The version of `.python-version`, else the lowest one that the project takes, else the
    one that runs this command."""
    file = project / ".python-version"
    if file.is_file() and (found := re.search(r"3\.\d+", file.read_text(encoding="utf-8"))):
        return found[0]
    data = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    requires = _REQUIRES.search(str(data.get("project", {}).get("requires-python", "")))
    return f"3.{requires[1]}" if requires else f"{sys.version_info[0]}.{sys.version_info[1]}"


def _dockerfile(project: Path, full: bool) -> str:
    if not (project / "pyproject.toml").is_file():
        raise Refusal(
            f"no pyproject.toml in {project}",
            "It names the packages that the image gets.",
            "Make one in the folder of the project, then run the command again: uv init --bare",
        )
    lock = lock_hash(project)
    if lock is None:
        raise Refusal(
            f"no uv.lock in {project}; run uv lock",
            "The image gets the versions of the packages that this file names.",
            "Make it, then run the command again: uv lock",
            seen=(f"no uv.lock in {project}", "Make it, then run the command again: uv lock"),
        )
    outside = _from_folders(project)
    if outside:
        raise Refusal(
            f"uv.lock takes {', '.join(outside)} from a folder, which an image cannot have; "
            "take it from an index or from git",
            "The build sees the files of the project only.",
            "Change its entry in [tool.uv.sources] of pyproject.toml, then run: uv lock",
        )
    text = render("Dockerfile", python=_python(project), lock_hash=lock)
    return text + (render("Dockerfile.full") if full else "")


def _sources(project: Path) -> dict[str, dict[str, str]]:
    lock = tomllib.loads((project / "uv.lock").read_text(encoding="utf-8"))
    return {str(p.get("name")): p.get("source", {}) for p in lock.get("package", [])}


def _from_folders(project: Path) -> list[str]:
    """The packages that uv takes from a folder. The project itself, `.`, is not installed."""
    kinds = ("directory", "editable", "virtual", "path")
    return [
        name
        for name, source in _sources(project).items()
        if any(source.get(kind, ".") != "." for kind in kinds)
    ]


def _archive(project: Path, target: Path) -> None:
    """The project as the snapshot of a run has it."""
    sk = Skein(project)
    log, _ = resolve_log_service(sk.registry, sk.environment)
    root = project.resolve()
    own = [sk.runs_dir().resolve(), (root / log.dir).resolve()]
    exclude = [p.relative_to(root).as_posix() for p in own if p != root and root in p.parents]
    write_archive(project, target, [FOLDER, *exclude])


def _content_hash(archive: Path, image: str) -> str:
    """The hash of the project in the archive. The name of the image in `skein.toml` does not
    count: it has this hash in it."""
    found = hashlib.sha256()
    with tarfile.open(archive) as tar:
        for entry in tar:
            stream = tar.extractfile(entry) if entry.isfile() else None
            data = stream.read() if stream else entry.linkname.encode()
            if entry.name == "skein.toml":
                data = data.replace(image.encode(), repository(image).encode())
            found.update(f"{entry.name}\0{entry.mode}\0{len(data)}\0".encode() + data)
    return found.hexdigest()


# The command


def _write_context(project: Path, dockerfile: str, full: bool, changes: Changes) -> None:
    folder = project / FOLDER
    folder.mkdir(exist_ok=True)
    files = {
        ".gitignore": b"*\n",  # the folder ignores itself, in git and in the snapshot of a run
        "Dockerfile": dockerfile.encode(),
        "pyproject.toml": (project / "pyproject.toml").read_bytes(),
        "uv.lock": (project / "uv.lock").read_bytes(),
    }
    for name, data in files.items():
        path = folder / name
        existed = path.exists()
        changed = not existed or path.read_bytes() != data
        path.write_bytes(data)
        changes.wrote(path, existed, changed)
    archive = folder / ARCHIVE
    existed = archive.exists()
    archive.unlink(missing_ok=True)
    if full:
        _archive(project, archive)
        changes.wrote(archive, existed)


def image_build(
    instance: str | None,
    full: bool,
    push: bool,
    command: str | None,
    show: bool,
    secret: str | None = None,
) -> int:
    project = find_project(Path.cwd())
    if project is None:
        return shown.fail("image build", NO_PROJECT)
    try:
        dockerfile = _dockerfile(project, full)
        if show:
            look.out().write(dockerfile.removesuffix("\n"))
            return 0
        if secret is not None:
            _check_secret(secret)
        target = _target(project, instance, command)
    except Refusal as refusal:
        return shown.fail("image build", refusal)

    changes = Changes(project)
    _write_context(project, dockerfile, full, changes)
    tag = f"{repository(target.image)}:{(lock_hash(project) or '')[:SHORT]}"
    if full:
        tag += f"-full-{_content_hash(project / FOLDER / ARCHIVE, target.image)[:SHORT]}"
    build = [target.command, "build", "--file", f"{FOLDER}/Dockerfile", "--tag", tag]
    build += [*(["--secret", secret] if secret else []), FOLDER]
    from_git = any("git" in source for source in _sources(project).values())
    ended = shown.show(build, project)
    changes.ran(build, ended.code)
    if ended.code != 0:
        why, do = _login_hint(secret) if from_git else (NOT_BUILT, shown.AGAIN)
        return shown.failed_run("image build", build, ended, changes, why, do)
    if push:
        sent = [target.command, "push", tag]
        ended = shown.show(sent, project)
        changes.ran(sent, ended.code)
        if ended.code != 0:
            why = "The image is built. A registry may refuse an image without a login."
            do = f"Log in to the registry first: {target.command} login"
            return shown.failed_run("image build", sent, ended, changes, why, do)
    shown.done(f"built and pushed {tag}" if push else f"built {tag}")
    shown.changes(changes)
    _next(target, tag, full)
    return 0


def _login_hint(secret: str | None) -> tuple[str, str]:
    """Why the build may have failed, and what to do."""
    why = "uv.lock takes packages from git."
    if secret:
        return why, (
            "When git was refused, check that the token of --secret may read each of these "
            "repositories."
        )
    return why, (
        "When a repository is private, run this again with "
        "--secret id=netrc,env=<a variable with the text of a netrc file>, "
        "or with --secret id=netrc,src=<a netrc file>."
    )


def _next(target: Target, tag: str, full: bool) -> None:
    name, mode = target.instance.name, target.instance.project
    if full and mode != "image":
        text = f'the project in it is used with project = "image" in [executors.{name}]'
        shown.gap()
        shown.tell(f"note: {text}", "note", text)
    if not full and mode == "image":
        text = f'[executors.{name}] has project = "image": build it with --full'
        shown.gap()
        shown.tell(f"note: {text}", "note", text)
    if target.image != tag:
        where = f"in the options of [executors.{name}] of skein.toml"
        line = f'image = "{tag}"'
        shown.next_step(f"\nnext: {where}, {line}", line, f"write this {where}")


command = ImageCommand()
