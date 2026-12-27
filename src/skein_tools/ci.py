"""`skein ci init github|gitlab`: a CI job that checks, runs and keeps the runs
(docs/commands.md · ci init)."""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path
from typing import Any

import tomlkit
import yaml
from skein import look

from skein_tools import ci_flows, shown
from skein_tools.project import Changes, find_project
from skein_tools.shown import NO_PROJECT, Refusal

TARGETS = {"github": ".github/workflows/skein.yml", "gitlab": ".gitlab/skein.yml"}
WHERE = {
    "github": "GitHub: Settings > Secrets and variables > Actions > New repository secret",
    "gitlab": "GitLab: Settings > CI/CD > Variables, masked",
}
GITLAB_CI = ".gitlab-ci.yml"
INCLUDE = f"local: {TARGETS['gitlab']}"
WRITTEN = re.compile(rf"^[^#\n]*local:\s*[\"']?/?{re.escape(TARGETS['gitlab'])}\b", re.M)

NAMES = {"github": "GitHub", "gitlab": "GitLab"}


def _file_anywhere(parser: argparse.ArgumentParser) -> None:
    """Python 3.11 takes the file directly behind the platform only, not behind an option."""
    read = parser.parse_known_args

    def known(args: Any = None, namespace: Any = None) -> tuple[Any, list[str]]:
        found, more = read(args, namespace)
        if found.file is None and more and not more[0].startswith("-"):
            found.file = more.pop(0)
        return found, more

    setattr(parser, "parse_known_args", known)  # noqa: B010


class CiCommand:
    help = "Write a CI job for GitHub or GitLab (ci init)."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        what = parser.add_subparsers(dest="what", required=True, metavar="init")
        new = what.add_parser(
            "init",
            help="Write a job that checks, runs and keeps the runs.",
            description="Write a job that checks, runs and keeps the runs.",
        )
        new.add_argument(
            "provider", choices=list(TARGETS), help="the service of the CI: github or gitlab"
        )
        new.add_argument("file", nargs="?", default=None, metavar="flow", help="one flow file")
        new.add_argument(
            "--flow", default=None, metavar="FILE", help="one flow file (default: every one)"
        )
        new.add_argument(
            "--level",
            type=int,
            choices=(1, 2),
            default=1,
            metavar="N",
            help="1, or 2: a job for each line",
        )
        new.add_argument("--force", action="store_true", help="replace the file of the job")
        _file_anywhere(new)

    def run(self, args: argparse.Namespace) -> int:
        if args.file is not None and args.flow is not None:
            return shown.fail(
                "ci init",
                Refusal(
                    "give one flow file, not two",
                    "--flow and the file after the platform are the same choice.",
                    "Leave one of them out.",
                ),
            )
        return ci_init(args.provider, args.flow or args.file, args.force, args.level)


def _feature(project: Path, given: str) -> str:
    """`given`, a path from the current folder, as a safe path from the project."""
    path = Path(os.path.normpath(Path.cwd().resolve() / given))
    if not path.is_relative_to(project):
        raise Refusal(
            f"{given!r} is outside the project {project}",
            "The job has only the files of the project.",
            "Give a flow file of the project after --flow.",
        )
    safe = ci_flows.safe(path.relative_to(project).as_posix(), "the path")
    if path.suffix != ".skein" or not path.is_file():
        raise Refusal(
            f"no flow file (.skein) at {given!r}",
            "--flow is a path from this folder to one flow file.",
            "Correct the path, or leave --flow out to run every flow.",
        )
    return safe


def _features_folder(project: Path) -> str:
    doc = tomlkit.parse((project / "skein.toml").read_text(encoding="utf-8")).unwrap()
    folder = str((doc.get("skein") or {}).get("flows", "flows/"))
    return ci_flows.safe(os.path.normpath(folder), "the flows folder")


class _Loader(yaml.SafeLoader):
    """Reads GitLab's own tags, such as `!reference`, as plain values."""


def _any_tag(loader: yaml.SafeLoader, suffix: str, node: yaml.Node) -> Any:
    if isinstance(node, yaml.SequenceNode):
        return [suffix, loader.construct_sequence(node, deep=True)]
    if isinstance(node, yaml.MappingNode):
        return [suffix, loader.construct_mapping(node, deep=True)]
    return [suffix, node.value]


_Loader.add_multi_constructor("!", _any_tag)


def _parse(text: str) -> dict[str, Any]:
    data = yaml.load(text, Loader=_Loader)  # a SafeLoader
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError("it is not a mapping")
    return data


def _includes(data: dict[str, Any]) -> list[Any]:
    value = data.get("include")
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _is_ours(item: Any) -> bool:
    path = item.get("local") if isinstance(item, dict) else item
    return isinstance(path, str) and path.lstrip("/") == TARGETS["gitlab"]


def add_include(text: str) -> str:
    """`.gitlab-ci.yml` with the include of our file; everything else keeps its text. Raises
    ValueError when that cannot be done safely."""
    try:
        before = _parse(text)
        if any(_is_ours(item) for item in _includes(before)):
            return text
        edited = _insert_include(text)
        after = _parse(edited)
    except yaml.YAMLError as error:
        if WRITTEN.search(text):  # a file we cannot read, with the include added by hand
            return text
        raise ValueError(str(error).splitlines()[0]) from error
    # Read it back: the edit must have added our include and nothing else.
    expected = {**before, "include": [{"local": TARGETS["gitlab"]}, *_includes(before)]}
    if after != expected:
        raise ValueError("its include cannot be edited safely")
    return edited


def _insert_include(text: str) -> str:
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    pairs = root.value if isinstance(root, yaml.MappingNode) else []
    node = next((value for key, value in pairs if key.value == "include"), None)
    if node is None:
        gap = "" if not text or text.endswith("\n") else "\n"
        return f"{text}{gap}include:\n  - {INCLUDE}\n"
    start, end = node.start_mark.index, node.end_mark.index
    block = isinstance(node, yaml.CollectionNode) and not node.flow_style
    margin = " " * node.start_mark.column
    if isinstance(node, yaml.SequenceNode):
        if block:
            return f"{text[:start]}- {INCLUDE}\n{margin}{text[start:]}"
        comma = ", " if node.value else ""
        return f"{text[: start + 1]}{{{INCLUDE}}}{comma}{text[start + 1 :]}"
    if block:  # one mapping: it becomes the second item of a list
        lines = text[start:end].splitlines(keepends=True)
        # The node ends at the next key: comments at the margin before it stay where they are.
        moved = lines[0] + "".join(f"  {x}" if x.startswith(" ") else x for x in lines[1:])
        return f"{text[:start]}- {INCLUDE}\n{margin}- {moved}{text[end:]}"
    return f"{text[:start]}[{{{INCLUDE}}}, {text[start:end]}]{text[end:]}"


def _reads_an_input(project: Path, target: str) -> list[str]:
    """The flows of the job that read an input, which a CI job does not give."""
    path = project / target
    files = sorted(path.rglob("*.skein")) if path.is_dir() else [path]
    return [
        str(f.relative_to(project))
        for f in files
        if f.is_file() and "{input." in f.read_text(encoding="utf-8", errors="replace")
    ]


def _write(changes: Changes, path: Path, text: str) -> None:
    existed = path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    changes.wrote(path, existed)


def ci_init(provider: str, feature: str | None, force: bool, level: int = 1) -> int:
    project = find_project(Path.cwd())
    if project is None:
        return shown.fail("ci init", NO_PROJECT)
    target = project / TARGETS[provider]
    if target.exists() and not force:
        return shown.fail(
            "ci init",
            Refusal(
                f"{TARGETS[provider]} exists; add --force to replace it",
                "The file may have changes of your own.",
                f"Look at it first, then run: uv run skein ci init {provider} --force",
                seen=(
                    f"{TARGETS[provider]} exists",
                    f"Look at it first, then run: uv run skein ci init {provider} --force",
                ),
            ),
        )
    try:
        path = _features_folder(project) if feature is None else _feature(project, feature)
    except Refusal as refusal:
        return shown.fail("ci init", refusal)

    # Everything that can be refused is known before the first file is written.
    main_file = project / GITLAB_CI
    old = new = ""
    if provider == "gitlab":
        old = main_file.read_text(encoding="utf-8") if main_file.is_file() else ""
        try:
            new = add_include(old)
        except ValueError as error:
            shown.fail_with_lines(
                "ci init",
                Refusal(
                    f"cannot edit {GITLAB_CI} ({error}); add this to its include list yourself, "
                    "then run the command again",
                    "The command changes the file only when the rest of it stays the same.",
                    "Copy this line into the list include: of the file:",
                ),
            )
            shown.said(f"  - {INCLUDE}", look.err(), style=None)
            return 2

    try:
        found = ci_flows.read(project, path)
        if level == 2:
            ci_flows.refuse(project, found)
        written = ci_flows.write(provider, project, path, found, level, feature is not None)
    except Refusal as refusal:
        return shown.fail("ci init", refusal)
    changes = Changes(project)
    _write(changes, target, written.text)
    if new != old:
        _write(changes, main_file, new)

    shown.done(f"wrote the CI {written.what} for {NAMES[provider]}")
    shown.changes(changes)
    shown.gap()
    for name in written.secrets:
        shown.tell(
            f"\nset {name} (no value is in the files)\n  {WHERE[provider]}",
            "missing",
            name,
            WHERE[provider],
        )
    if not written.secrets and not written.unknown:
        shown.tell("\nthe flows need no secret", "note", "the flows need no secret")
    for message, short, do in written.notes:
        shown.gap()
        shown.tell(f"\n{message}", "warning", short, do)
    needs = _reads_an_input(project, path)
    if needs:
        gives = "the job gives none; name a variable for it in [inputs.env] of skein.toml"
        listed = "\n".join(f"  {name}" for name in needs)
        shown.plain(f"\nthese flows read an input, and {gives}:\n{listed}")
        if shown.person():
            shown.tell("", "missing", f"an input for {', '.join(needs)}", gives)
    root = next((f for f in (project, *project.parents) if (f / ".git").exists()), project)
    if root != project:
        said = f"the project is not the root of its git repository ({root})"
        do = "CI reads these files at the root only, so move them and set the working folder"
        shown.gap()
        shown.tell(f"\n{said}: {do}", "warning", said, do)
    commit = "commit the files and push"
    shown.next_step(f"\nnext: {commit}", commit)
    return 0


command = CiCommand()
