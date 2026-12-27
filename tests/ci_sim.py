"""A stand-in for GitHub Actions and GitLab CI. It runs the jobs of the written file one after
the other, each in a fresh copy of the project, with only the artifacts, the outputs and the run
id carried on.

A real pipeline runs `uv run skein` as a program. The others hand the command to the test
process, which calls `skein.cli.main` in the folder and with the environment of the job; they
leave out `skein check` and `skein export`."""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import yaml
from skein.cli import main

from tests.ci_project import SECRET

GITHUB, GITLAB = ".github/workflows/skein.yml", ".gitlab/skein.yml"
NOT_COPIED = shutil.ignore_patterns(
    ".runs", "logs", "out", ".skein-state", "*.tar", "*.seen", "pwned"
)
# Nothing here may reach an account of this computer.
NO_ACCOUNT = {
    "AWS_EC2_METADATA_DISABLED": "true",
    "AWS_SHARED_CREDENTIALS_FILE": "/dev/null",
    "AWS_CONFIG_FILE": "/dev/null",
    "AWS_PROFILE": "",
    "AWS_ACCESS_KEY_ID": "test",
    "AWS_SECRET_ACCESS_KEY": "test",
}
REFUSED = '":<>|*?'  # upload-artifact refuses a file with one of these in its name

SYNC = '#!/bin/bash\n[ "$1" = sync ] && exit "${SYNC_FAILS:-0}"\nshift\n'
REAL = SYNC + 'exec "$@"\n'
ASKS = (
    SYNC
    + """\
at="$SERVE/$$"
mkfifo "$at.code"
env -0 > "$at.env"
printf '%s\\0' "$PWD" "$@" > "$at.tmp"
mv "$at.tmp" "$at.asked"
read -r code < "$at.code"
cat "$at.out"
cat "$at.err" >&2
exit "$code"
"""
)


def environment(bin_folder: Path, more: dict[str, str]) -> dict[str, str]:
    path = f"{bin_folder}:{Path(sys.executable).parent}:/usr/bin:/bin"
    return {"PATH": path, "HOME": str(bin_folder.parent), **NO_ACCOUNT, **more}


def inside(folder: Path, env: dict[str, str], args: list[str]) -> tuple[int, str, str]:
    """`skein <args>` in this process, as a program in `folder` with `env` would run it."""
    before, here = dict(os.environ), Path.cwd()
    out, err = io.StringIO(), io.StringIO()
    try:
        os.environ.clear()
        os.environ.update(env)
        os.chdir(folder)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(args)
    finally:
        os.chdir(here)
        os.environ.clear()
        os.environ.update(before)
    return code, out.getvalue(), err.getvalue()


def copy(source: Path, target: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, target, dirs_exist_ok=True)
    elif source.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, target)


class Ci:
    """The jobs of one pipeline; a job can be run again."""

    def __init__(self, project: Path, root: Path, real: bool) -> None:
        self.project, self.root, self.real = project, root, real
        self.bin, self.serve = root / "bin", root / "serve"
        self.bin.mkdir(parents=True)
        self.serve.mkdir()
        (self.bin / "uv").write_text(REAL if real else ASKS)
        (self.bin / "uv").chmod(0o755)
        self.count = 0
        self.sync_fails: set[str] = set()
        self.jobs: dict[str, Any] = {}
        self.result: dict[str, str] = {}
        self.log: dict[str, str] = {}
        self.folder: dict[str, Path] = {}

    def fresh(self, name: str) -> Path:
        self.count += 1
        folder = self.root / f"{self.count}-{name}" / "checkout"
        shutil.copytree(self.project, folder, ignore=NOT_COPIED)
        self.folder[name] = folder
        self.log[name] = ""
        return folder

    def needs(self, name: str) -> list[str]:
        needs = self.jobs[name].get("needs", [])
        return [needs] if isinstance(needs, str) else list(needs)

    def environment(self, name: str, more: dict[str, str]) -> dict[str, str]:
        fails = {"SYNC_FAILS": "1"} if name in self.sync_fails else {}
        return environment(self.bin, {"SERVE": str(self.serve), **fails, **more})

    def shell(self, name: str, script: str, env: dict[str, str]) -> int:
        folder = self.folder[name]
        said = folder.parent / "said"
        with said.open("w") as stream:
            program = subprocess.Popen(
                ["bash", "-e", "-o", "pipefail", "-c", script],
                cwd=folder,
                env=env,
                stdout=stream,
                stderr=subprocess.STDOUT,
            )
            end = time.monotonic() + 120
            while program.poll() is None:
                assert time.monotonic() < end, f"{name} does not end"
                self.answer(name)
                time.sleep(0.01)
        self.log[name] += said.read_text()
        return program.returncode

    def answer(self, name: str) -> None:
        for asked in self.serve.glob("*.asked"):
            at = asked.with_suffix("")
            folder, *command = asked.read_text().split("\0")[:-1]
            asked.unlink()
            pairs = at.with_suffix(".env").read_text().split("\0")[:-1]
            env = dict(pair.split("=", 1) for pair in pairs)
            assert command[0] == "skein", command
            code, out, err = 0, "", ""
            if command[1] not in ("check", "export"):
                code, out, err = inside(Path(folder), env, command[1:])
            at.with_suffix(".out").write_text(out)
            at.with_suffix(".err").write_text(err)
            at.with_suffix(".code").write_text(f"{code}\n")

    def all(self) -> None:
        for name in self.jobs:
            self.run(name)

    def run(self, name: str) -> None:
        raise NotImplementedError


class GitHub(Ci):
    def __init__(self, project: Path, root: Path, real: bool) -> None:
        super().__init__(project, root, real)
        self.jobs = yaml.safe_load((project / GITHUB).read_text(encoding="utf-8"))["jobs"]
        self.outputs: dict[str, dict[str, str]] = {}
        self.artifacts = root / "artifacts"

    def term(self, text: str, steps: dict[str, dict[str, str]]) -> str:
        """An expression with `||`, `&&`, brackets around it all, and `!= ''`."""
        text = text.strip()
        if found := re.fullmatch(r"\((.*)\) != ''", text):
            return "true" if self.term(found[1], steps) else ""
        for choice in text.split("||"):
            answer = ""
            for part in choice.split("&&"):
                answer = self.atom(part.strip(), steps)
                if not answer:
                    break
            if answer:
                return answer
        return ""

    def atom(self, text: str, steps: dict[str, dict[str, str]]) -> str:
        if text.startswith("'"):
            return text.strip("'")
        kind, name, *rest = text.split(".")
        if kind == "secrets":
            return "a-key"
        found = steps if kind == "steps" else self.outputs
        assert kind in ("steps", "needs"), text
        return found.get(name, {}).get(rest[-1], "")

    def value(self, text: str, steps: dict[str, dict[str, str]]) -> str:
        return re.sub(r"\$\{\{(.*?)\}\}", lambda m: self.term(m[1], steps), text)

    def wanted(self, name: str) -> bool:
        condition = self.jobs[name].get("if", "")
        passed = all(self.result[n] == "success" for n in self.needs(name))
        if found := re.fullmatch(r"needs\.([\w-]+)\.outputs\.state == 'paused'", condition):
            return passed and self.outputs[found[1]].get("state") == "paused"
        if found := re.fullmatch(r"always\(\) && needs\.([\w-]+)\.outputs\.run != ''", condition):
            return bool(self.outputs.get(found[1], {}).get("run"))
        assert condition == ""
        return passed

    def run(self, name: str) -> None:
        self.outputs.pop(name, None)
        if not self.wanted(name):
            self.result[name] = "skipped"
            return
        folder = self.fresh(name)
        steps: dict[str, dict[str, str]] = {}
        failed = False
        for step in self.jobs[name]["steps"]:
            condition = step.get("if", "")
            always = condition == "always()"
            if failed and not always:
                continue
            if condition and not always and not self.term(condition, steps):
                continue
            uses, given = step.get("uses", ""), step.get("with", {})
            if "download-artifact" in uses:
                kept = self.artifacts / self.value(given["name"], steps)
                if kept == self.artifacts or not kept.is_dir():
                    self.log[name] += f"download: no artifact {kept.name}\n"
                    failed = True
                else:
                    copy(kept, folder / given["path"])
            elif "upload-artifact" in uses:
                steps[step.get("id", "upload")] = self.upload(folder, given)
            elif "run" in step:
                output = folder.parent / f"output-{step.get('id', 'step')}"
                output.write_text("")
                env = {k: self.value(v, steps) for k, v in step.get("env", {}).items()}
                env["GITHUB_OUTPUT"] = str(output)
                if self.shell(name, step["run"], self.environment(name, env)):
                    failed = True
                if "id" in step:
                    lines = output.read_text().splitlines()
                    steps[step["id"]] = dict(line.split("=", 1) for line in lines)
        self.result[name] = "failure" if failed else "success"
        outputs = self.jobs[name].get("outputs", {})
        self.outputs[name] = {k: self.value(v, steps) for k, v in outputs.items()}

    def upload(self, folder: Path, given: dict[str, Any]) -> dict[str, str]:
        paths = [folder / path for path in given["path"].split()]
        there = [path for path in paths if path.exists()]
        if not there:
            return {}
        files = [f for p in there for f in ([p] if p.is_file() else p.rglob("*"))]
        for file in files:
            assert not set(file.name) & set(REFUSED), f"upload-artifact refuses {file.name}"
        kept = self.artifacts / given["name"]
        shutil.rmtree(kept, ignore_errors=True)
        for path in there:
            alone = len(paths) == 1
            copy(path, kept / path.name if alone and path.is_file() else kept)
        for file in kept.rglob("*"):
            if file.is_file():
                file.chmod(0o644)  # an artifact does not keep the executable bit
        return {"artifact-id": "1"}


class GitLab(Ci):
    def __init__(self, project: Path, root: Path, real: bool) -> None:
        super().__init__(project, root, real)
        self.jobs = yaml.safe_load((project / GITLAB).read_text(encoding="utf-8"))
        self.dotenv: dict[str, dict[str, str]] = {}

    def run(self, name: str) -> None:
        job, needs = self.jobs[name], self.needs(name)
        assert len(needs) <= 50, f"GitLab takes 50 needs, not {len(needs)}"
        passed = all(self.result[n] in ("success", "warning") for n in needs)
        if job.get("when") != "always" and not passed:
            self.result[name] = "skipped"
            return
        folder = self.fresh(name)
        env = {SECRET: "a-key"}  # GitLab gives every variable to every job
        for need in needs:
            env |= self.dotenv.get(need, {})
            for path in self.jobs[need]["artifacts"].get("paths", []):
                if need in self.folder and self.result[need] != "skipped":
                    copy(self.folder[need] / path, folder / path)
        full = self.environment(name, env)
        code = self.shell(name, "\n".join(job["script"]), full)
        if "after_script" in job:
            said = self.log[name]
            assert self.shell(name, "\n".join(job["after_script"]), full) == 0, self.log[name]
            assert self.log[name].startswith(said)
        if (report := folder / "part.env").is_file():
            self.dotenv[name] = dict(line.split("=", 1) for line in report.read_text().splitlines())
        allowed = job.get("allow_failure", {}).get("exit_codes", [])
        self.result[name] = "success" if code == 0 else "warning" if code in allowed else "failure"


PLATFORMS: dict[str, type[GitHub] | type[GitLab]] = {"github": GitHub, "gitlab": GitLab}
