"""What `skein ci init` asks the core about the flows, and the two files it writes from the
answer: one job for all (level 1) or one job for each part of a flow (level 2).

No text of a flow goes into a file. Job names are built from the file name, the number of the
part and the line key, which are cut down to lower case letters, digits and '-'."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomlkit
import yaml
from skein.api import Skein
from skein.env.settings import env_name
from skein.model.plan import every_line
from skein.model.settings import leaves
from skein.sdk.stores import scheme_of
from skein.storage.once import RECORD_ONCE_ID
from skein.storage.store import is_folder

from skein_tools.shown import Refusal
from skein_tools.templates import render

IMAGE = "ghcr.io/astral-sh/uv:python3.12-bookworm"
LOGS = "logs"
TAR = "skein-state.tar"
KEPT = ".skein-state"  # GitLab: where each job leaves the state for the next one
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
TAG = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:-]*")
# A path or a key goes into YAML and into a shell line. Every character of this set means
# itself in both, so nothing needs quotes; anything else is refused.
_PART = r"[A-Za-z0-9_.][A-Za-z0-9_.-]*"
SAFE = re.compile(rf"{_PART}(?:/{_PART})*")
SAFE_TEXT = "use letters, digits, '_', '-', '.' and '/' only, and no '-' at the start of a name"
NEEDS = 50  # what GitLab takes in the needs of one job
MACHINE = (
    "what a job leaves on its machine is gone in the next one: a changed file of the checkout, "
    "an installed tool, a file in /tmp. Lines that need each other's files go into one job, with "
    'this setting in skein.toml:\n  [ci]\n  together = [["first key", "next key"]]'
)


def safe(text: str, what: str) -> str:
    """`text` when it can stand in the file as it is."""
    if ".." in text.split("/") or not SAFE.fullmatch(text):
        raise Refusal(
            f"{what} {text!r} cannot go into a CI file: {SAFE_TEXT}",
            "YAML and the shell both read it, and other characters mean something there.",
            "Rename the file, its folder or the line.",
        )
    return text


@dataclass
class Flow:
    path: str  # from the project
    parts: tuple[Any, ...] = ()
    whole: tuple[str, ...] = ()
    apart: tuple[str, ...] = ()
    problems: tuple[Any, ...] = ()
    once: bool = False


@dataclass
class Found:
    flows: list[Flow] = field(default_factory=list)
    store: str | None = None  # the folder of the run store; None when the store is remote
    store_secrets: tuple[str, ...] = ()
    error: str = ""  # why the project could not be read


@dataclass
class Written:
    text: str
    what: str = "job"
    secrets: tuple[str, ...] = ()
    unknown: bool = False  # the secrets of a flow are not known
    # (the line for a program, the short words and what to do for a person)
    notes: list[tuple[str, str, str]] = field(default_factory=list)


def note(written: Written, short: str, do: str) -> None:
    written.notes.append((f"{short}: {do}", short, do))


def read(project: Path, path: str) -> Found:
    """The parts, the secrets and the store of the flows at `path`, a file or a folder."""
    found = Found()
    try:
        sk = Skein(project)
        files = sk.flows(path)
        url = sk.store_url
        if is_folder(url):
            folder = Path(url.removeprefix("file://"))
            if folder.is_absolute() and folder.is_relative_to(sk.root):
                folder = folder.relative_to(sk.root)
            found.store = folder.as_posix()
        else:
            found.store_secrets = _store_secrets(sk, url)
        for file in files:
            name = file.relative_to(project).as_posix()
            answer = sk.parts(file)
            built = sk.plan(file).plan
            found.flows.append(
                Flow(
                    name,
                    answer.parts,
                    answer.whole,
                    answer.apart,
                    answer.problems,
                    built is not None and _has_once(built.lines),
                )
            )
    except (ValueError, OSError) as error:
        found.error = str(error)
    return found


def _has_once(lines: Iterable[Any]) -> bool:
    return any(
        bound.once is not None
        or bound.scenario_once is not None
        or bound.line.sublines.once
        or bound.step_id == RECORD_ONCE_ID
        for bound in every_line(lines)
    )


def _store_secrets(sk: Skein, url: str) -> tuple[str, ...]:
    name = sk.registry.config.store_binding or scheme_of(url)
    binding = sk.registry.config.drivers.get(name)
    names = [name] if binding is None or binding.extends is None else [name, binding.extends]
    return tuple(
        sorted(
            env_name(".".join(("drivers", at, *path)))
            for at in names
            for path, setting in leaves(sk.registry.settings.get(name, ()))
            if setting.secret
        )
    )


def refuse(project: Path, found: Found) -> None:
    """What level 2 cannot write."""
    if found.error:
        raise Refusal(
            f"the project cannot be read: {found.error}",
            "The jobs follow from the flows and the settings of the project.",
            "Run: uv run skein check",
        )
    for flow in found.flows:
        safe(flow.path, "the path")
        if flow.problems:
            first = flow.problems[0]
            raise Refusal(
                f"{flow.path} has problems, so it has no parts",
                f"{first.code}: {first.message}",
                "Run: uv run skein check",
            )
    once = next((flow.path for flow in found.flows if flow.once), None)
    if once is None:
        return
    doc = tomlkit.parse((project / "skein.toml").read_text(encoding="utf-8")).unwrap()
    if not (doc.get("project") or {}).get("name"):
        raise Refusal(
            f"{once} has ONCE, and the project has no name",
            "A record of ONCE holds the name of the project, by default that of the folder, "
            "which a job may have under another name.",
            f'Add to skein.toml:\n[project]\nname = "{_plain(project.name)}"',
        )


def _plain(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", name) or "project"


def write(provider: str, project: Path, path: str, found: Found, level: int, one: bool) -> Written:
    """The file of the CI. `one` says that a flow file was given."""
    unknown = [flow.path for flow in found.flows if flow.problems]
    secrets = _checked(
        sorted({name for flow in found.flows for part in flow.parts for name in part.secrets})
    )
    chains = level == 2 and any(len(flow.parts) > 1 for flow in found.flows)
    if chains:
        written = _Parts(provider, project, found).written()
    else:
        run = path if one else f"{path} --all"
        written = Written(_whole(provider, run, secrets))
        if level == 2:
            _one_job(written, found)
    written.secrets = secrets
    if found.error or unknown:
        written.unknown = True
        what = ", ".join(unknown) or "the flows"
        note(
            written,
            f"the secrets of {what} are not known, and the file does not have them",
            "run uv run skein check, correct what it says, then run this command with --force",
        )
    if level == 2:
        _says(written, found, chains)
    return written


def _one_job(written: Written, found: Found) -> None:
    for flow in found.flows:
        reason = "; ".join(flow.whole) or "it has one line to stop after"
        note(written, f"{flow.path} is one part, so it is one job (level 1)", reason)


def _says(written: Written, found: Found, chains: bool) -> None:
    for flow in found.flows:
        if chains and flow.whole:
            note(written, f"{flow.path} is one job", "; ".join(flow.whole))
        for reason in flow.apart:
            note(written, flow.path, reason)
    if not chains:
        return
    note(written, "each job has a machine of its own", MACHINE)
    needs = [f.path for f in found.flows if any(part.needs_store for part in f.parts)]
    if needs and found.store is not None:
        note(
            written,
            f"{', '.join(needs)}: ONCE … {{value}} and {{last.…}} need records that outlive "
            "the pipeline, and a folder store does not keep them",
            "set [store] url in skein.toml to a remote store",
        )


def _checked(names: Iterable[str]) -> tuple[str, ...]:
    names = tuple(names)
    for name in names:
        if not VARIABLE.fullmatch(name):
            raise Refusal(
                f"the secret {name!r} cannot go into a CI file: it is no variable name",
                "The name comes from a binding or a service in skein.toml.",
                "Use letters, digits and '_' in the names there.",
            )
    return names


def _whole(provider: str, run: str, secrets: tuple[str, ...]) -> str:
    """Level 1: the file of the templates."""
    env = reads = ""
    if secrets:
        values = "".join(f"          {name}: ${{{{ secrets.{name} }}}}\n" for name in secrets)
        env = (
            "        env:\n"
            "          # Set the value in the repository's settings, never here.\n" + values
        )
        reads = (
            f"# The job reads {', '.join(secrets)} from the project's CI/CD variables.\n"
            "# Set the value there, never here.\n"
        )
    if provider == "github":
        return render("github.yml", target=run, env=env)
    return render("gitlab.yml", target=run, reads=reads)


def _slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:30].strip("-")


def _stop(part: Any) -> str:
    """What `--to` takes: the key of the line, else its number."""
    if part.key == f"line-{part.line}" or part.key.isdigit():
        return safe(str(part.to), "the line")
    return safe(part.key, "the key")


class _Block(str):
    pass


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data: Any) -> bool:
        return True


_Dumper.add_representer(
    _Block,
    lambda dumper, data: dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|"),
)


def _dump(data: dict[str, Any]) -> str:
    text = yaml.dump(data, Dumper=_Dumper, sort_keys=False, width=1000, allow_unicode=True)
    return text.replace("\n'on':\n", "\non:\n")


@dataclass
class _Job:
    name: str
    command: str  # the `skein part` command
    part: Any


class _Parts:
    def __init__(self, provider: str, project: Path, found: Found) -> None:
        self.provider, self.found = provider, found
        self.folders = [found.store, LOGS] if found.store is not None else []
        for folder in self.folders:
            safe(folder, "the folder of the run store")

    def chains(self) -> list[tuple[str, str, Flow, list[_Job]]]:
        self.taken: set[str] = set()
        chains = []
        for flow in self.found.flows:
            base = _slug(Path(flow.path).stem) or "flow"
            if not base[0].isalpha():
                base = f"flow-{base}"
            name = self.unused(base)
            jobs = self.jobs(name, flow)
            chains.append((self.unused(f"{name}-end"), name, flow, jobs))
        return chains

    def unused(self, wanted: str) -> str:
        """`wanted`, or `wanted` with a number, that no job of the file has yet."""
        name, number = wanted, 1
        while name in self.taken:
            number += 1
            name = f"{wanted}-{number}"
        self.taken.add(name)
        return name

    def jobs(self, name: str, flow: Flow) -> list[_Job]:
        jobs: list[_Job] = []
        parts = flow.parts
        for number, part in enumerate(parts, 1):
            key = "" if part.key == f"line-{part.line}" else _slug(part.key)
            ident = self.unused(f"{name}-{number}-{key or f'line-{part.line}'}")
            to = "" if number == len(parts) else f" --to={_stop(part)}"
            if number == 1:
                command = f"uv run skein part start {flow.path}{to}"
            else:
                command = f'uv run skein part next "$SKEIN_RUN"{to}'
            for tag in part.requires:
                if not TAG.fullmatch(tag):
                    raise Refusal(
                        f"the tag {tag!r} of {flow.path} cannot go into a CI file",
                        "A tag names the machine that runs a job.",
                        "Use letters, digits, '_', '-', '.' and ':' only.",
                    )
            jobs.append(_Job(ident, command, part))
        return jobs

    def written(self) -> Written:
        chains = self.chains()
        text = self.github(chains) if self.provider == "github" else self.gitlab(chains)
        written = Written(text, what="jobs")
        note(
            written,
            "two pipelines do not mix their runs",
            "each has its own artifacts and its own run id",
        )
        return written

    def _head(self) -> str:
        name = "GitHub" if self.provider == "github" else "GitLab"
        level = f"`skein ci init {self.provider} --level 2`"
        head = f"# Runs the Skein flows of this project, a {name} job for each part of a flow.\n"
        return head + f"# Written by {level}. Secrets are names only; set the values in {name}.\n"

    # GitHub

    def github(self, chains: list[tuple[str, str, Flow, list[_Job]]]) -> str:
        jobs: dict[str, Any] = {}
        for end, _, _, steps in chains:
            for position, job in enumerate(steps):
                jobs[job.name] = self._github_job(steps, position, job)
            jobs[end] = self._github_end(end, steps)
        data = {
            "name": "skein",
            "on": {"push": None, "pull_request": None},
            "permissions": {"contents": "read"},
            "jobs": jobs,
        }
        return self._head() + _dump(data).replace(": null\n", ":\n")

    def _setup(self) -> list[dict[str, Any]]:
        return [
            {"uses": "actions/checkout@v4", "with": {"persist-credentials": False}},
            {"uses": "astral-sh/setup-uv@v6"},
            {"name": "Install", "run": "uv sync"},
        ]

    def _restore(self, name: str) -> list[dict[str, Any]]:
        if self.found.store is None:
            return []
        with_ = {"name": name, "path": "."}
        return [
            {"uses": "actions/download-artifact@v4", "with": with_},
            {"name": "Unpack the state", "run": f"tar -xf {TAR}"},
        ]

    def _env(self, secrets: tuple[str, ...], run: str | None) -> dict[str, str]:
        env = {} if run is None else {"SKEIN_RUN": run}
        return env | {name: f"${{{{ secrets.{name} }}}}" for name in secrets}

    def _pack(self, tar: str) -> str:
        """One file with the folders of the state: an artifact refuses some names of files
        and does not keep the executable bit."""
        return (
            f"set --; for folder in {' '.join(self.folders)}; do "
            'if [ -d "$folder" ]; then set -- "$@" "$folder"; fi; done; '
            f'if [ $# -gt 0 ]; then tar -cf "{tar}" "$@"; fi'
        )

    def _github_job(self, jobs: list[_Job], position: int, job: _Job) -> dict[str, Any]:
        out: dict[str, Any] = {}
        previous = jobs[position - 1].name if position else None
        if previous:
            out["needs"] = previous
            out["if"] = f"needs.{previous}.outputs.state == 'paused'"
        tags = job.part.requires
        out["runs-on"] = ["self-hosted", *tags] if tags else "ubuntu-latest"
        outputs = {
            "run": "${{ steps.part.outputs.run }}",
            "state": "${{ steps.part.outputs.state }}",
        }
        if self.found.store is not None:
            # Only a job whose upload gave an artifact has one that `end` can take.
            outputs["kept"] = (
                f"${{{{ steps.keep.outputs.artifact-id && 'skein-{job.name}' || '' }}}}"
            )
        out["outputs"] = outputs
        steps = self._setup()
        if not previous:
            steps.append({"name": "Check", "run": "uv run skein check"})
        else:
            steps += self._restore(f"skein-{previous}")
        run = f"${{{{ needs.{jobs[0].name}.outputs.run }}}}" if previous else None
        if previous and position > 1:
            out["needs"] = [jobs[0].name, previous]
        step: dict[str, Any] = {"name": "Run the part", "id": "part"}
        if env := self._env(job.part.secrets, run):
            step["env"] = env
        step["run"] = job.command
        steps.append(step)
        if self.found.store is not None:
            steps.append({"name": "Pack the state", "if": "always()", "run": self._pack(TAR)})
            steps.append(
                {
                    "name": "Keep the state",
                    "id": "keep",
                    "if": "always()",
                    "uses": "actions/upload-artifact@v4",
                    "with": {
                        "name": f"skein-{job.name}",
                        "path": TAR,
                        "overwrite": True,
                        "if-no-files-found": "ignore",
                    },
                }
            )
        out["steps"] = steps
        return out

    def _github_end(self, end: str, jobs: list[_Job]) -> dict[str, Any]:
        first = jobs[0].name
        steps = self._setup()
        if self.found.store is not None:
            latest = " || ".join(f"needs.{job.name}.outputs.kept" for job in reversed(jobs))
            # Without a name, the download would take every artifact.
            there = f"({latest}) != ''"
            for step in self._restore(f"${{{{ {latest} }}}}"):
                steps.append({"if": there, **step})
        run = f"${{{{ needs.{first}.outputs.run }}}}"
        steps.append(
            {
                "name": "End",
                "env": self._env(self.found.store_secrets, run),
                "run": _Block(
                    "status=0\n"
                    'uv run skein part end "$SKEIN_RUN" || status=$?\n'
                    'if [ "$status" -eq 5 ]; then\n'
                    '  echo "::warning::skein run passed with problems (exit status 5)"\n'
                    "  status=0\n"
                    "fi\n"
                    'exit "$status"\n'
                ),
            }
        )
        steps.append(
            {
                "name": "Export the run",
                "if": "always()",
                "env": self._env(self.found.store_secrets, run),
                "run": 'uv run skein export "$SKEIN_RUN" out --include all --archive',
            }
        )
        steps.append(
            {
                "name": "Keep the run",
                "if": "always()",
                "uses": "actions/upload-artifact@v4",
                "with": {
                    "name": f"skein-{end}",  # the name of the job, so no other artifact has it
                    "path": "out/",
                    "overwrite": True,
                    "if-no-files-found": "ignore",
                },
            }
        )
        return {
            "needs": [job.name for job in jobs],
            "if": f"always() && needs.{first}.outputs.run != ''",
            "runs-on": "ubuntu-latest",
            "steps": steps,
        }

    # GitLab

    def gitlab(self, chains: list[tuple[str, str, Flow, list[_Job]]]) -> str:
        data: dict[str, Any] = {}
        reads = []
        for end, _, flow, jobs in chains:
            for position, job in enumerate(jobs):
                data[job.name] = self._gitlab_job(jobs, position, job)
                if job.part.secrets:
                    reads.append(f"# {job.name} reads {', '.join(job.part.secrets)}\n")
            data[end] = self._gitlab_end(flow, jobs)
        if reads:
            reads.insert(0, "# GitLab gives every CI/CD variable to every job.\n")
        return self._head() + "".join(reads) + _dump(data)

    def _take(self, job: str) -> str:
        return f'tar -xf "{KEPT}/{job}.tar"'

    def _gitlab_job(self, jobs: list[_Job], position: int, job: _Job) -> dict[str, Any]:
        previous = jobs[position - 1].name if position else None
        needs = [previous] if previous else []
        # The run id of the first job comes with its dotenv report.
        if position > 1:
            needs.insert(0, jobs[0].name)
        out: dict[str, Any] = {"image": IMAGE, "needs": needs}
        if job.part.requires:
            out["tags"] = list(job.part.requires)
        script = ["uv sync"]
        if not previous:
            script.append("uv run skein check")
        elif self.found.store is not None:
            script.append(f'if [ -f "{KEPT}/{previous}.tar" ]; then {self._take(previous)}; fi')
        script.append(f"{job.command} --dotenv part.env")
        out["script"] = script
        artifacts: dict[str, Any] = {"when": "always"}
        if self.found.store is not None:
            to = f"{KEPT}/{job.name}.tar"
            out["after_script"] = [f"mkdir -p {KEPT}; {self._pack(to)}"]
            artifacts["paths"] = [to]
        artifacts["reports"] = {"dotenv": "part.env"}
        out["artifacts"] = artifacts
        return out

    def _gitlab_end(self, flow: Flow, jobs: list[_Job]) -> dict[str, Any]:
        needs = [job.name for job in jobs]
        if self.found.store is not None:
            # The state of the job that ran last is in its artifacts: `end` needs each job.
            if len(needs) > NEEDS:
                raise Refusal(
                    f"{flow.path} has {len(needs)} parts, and GitLab gives a job "
                    f"{NEEDS} needs at most",
                    "The job that ends the run takes the state of each job before it.",
                    "Join neighbouring lines in skein.toml with [ci] together, "
                    "or set [store] url to a remote store.",
                )
        elif len(needs) > 2:
            needs = [needs[0], needs[-1]]  # the run id, and the order
        script = ["uv sync"]
        if self.found.store is not None:
            latest = " ".join(job.name for job in reversed(jobs))
            script.append(
                f'for job in {latest}; do if [ -f "{KEPT}/$job.tar" ]; then '
                f"{self._take('$job')}; break; fi; done"
            )
        script.append('uv run skein part end "$SKEIN_RUN"')
        return {
            "image": IMAGE,
            "needs": needs,
            "when": "always",
            "script": script,
            "after_script": ['uv run skein export "$SKEIN_RUN" out --include all --archive'],
            "allow_failure": {"exit_codes": [5]},
            "artifacts": {"when": "always", "paths": ["out/"]},
        }
