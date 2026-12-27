"""What a person sees in a terminal: the word of a state or a change first, all that is said in one
column behind it, nothing wider than the terminal. The plain lines are in `test_before.py`."""

from __future__ import annotations

import re
import tempfile
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from skein_tools.shown import SETTING, SHELL, SHELL_WORD
from tests.look.capture import ROOT
from tests.look.cases import BY_NAME, CASES
from tests.look.picture import picture, plain
from tests.look.pictures import PICTURES, WIDTHS, contents, take
from tests.look.save import AT_ONCE

# The case, and what the lines of its picture have at 80 columns, in this order.
SEEN = {
    "init": (
        r"ok       made the project demo",
        r"new      skein\.toml",
        r"ran      uv add skein-core @ git\+.*…",
        r"ok       skein check: no problems",
        r"next     cd demo",
        r"         uv run skein run flows/hello\.skein --input name=Mira",
    ),
    "init-model": (r"missing  SKEIN_DRIVERS__MODEL__API_KEY", r"         set it in \.env, or:"),
    "init-check": (r"ok       made the project demo", r"failed   skein check"),
    "init-uv-failed": (
        r"uv       error: No answer from github\.com",
        r"ran      uv init .*",
        r"failed   uv add failed \(exit 2\)",
    ),
    "make-test": (
        r"ok       wrote the step write_answer",
        r"new      tests/test_write_answer\.py",
        r"flow     WHEN write answer some text",
        r'next     uv run skein describe "WHEN write answer some text"',
    ),
    "make-using": (
        r"flow     WHEN check answer some text",
        r"           AS \[check_answer\]",
        r"           WITH \[writer\] writes and \[judge\] checks",
    ),
    "make-otherwise": (r"flow     OTHERWISE the standard .*", r"next     uv run skein describe .*"),
    "make-problem": (
        r"new      steps/write_answer\.py",
        r"failed   steps/broken\.py:1:1  R002",
        r"         steps/write_answer\.py is written but: cannot import step file: .*",
    ),
    "make-exists": (r"failed   steps/text\.py exists",),
    "add-driver": (
        r"ok       model is bound to skein_drivers_model\.anthropic:AnthropicModel",
        r"         use was fake:fixtures/model\.yaml",
        r"changed  skein\.toml",
        r"missing  SKEIN_DRIVERS__MODEL__API_KEY",
        r"flow     WITH the model driver \[model\]",
        r"missing  the name of the model",
        r"         write model in config/drivers/model\.yaml",
        r"next     uv run skein config drivers\.model",
    ),
    "add-driver-contract": (
        r"failed   .*",
        r"next     the contract:",
        r"uv add \\",
        r'  "skein-drivers-sql @ [^ ]+"',
    ),
    "add-driver-uv-failed": (r"uv       error: .*", r"failed   uv add failed .*"),
    "add-driver-unknown": (
        r"failed   unknown binding and provider paint",
        r"known    files --use local",
        r"         paint --use module:Class",
    ),
    "add-driver-local": (
        r"failed   local is a service .*",
        r"         uv run skein add service .*",
    ),
    "doctor-setting": (r"failed   2 problems in 1 file",),
    "add-steps": (
        r"ok       the project uses skein-steps-ai",
        r"missing  a driver for model",
        r"         uv run skein add driver model --use anthropic",
        r"ok       skein check: no problems",
    ),
    "add-service": (
        r"ok       added the service assistant",
        r"flow     BACKGROUND:",
        r"           SERVE the model \[assistant\]",
        r"flow     WITH the model \[assistant\]",
        r"next     uv run skein config services\.assistant",
    ),
    "add-executor": (
        r"ok       added the executor docker",
        r"next     make the image of its workers:",
        r"         uv run skein image build",
    ),
    "add-store": (r"ok       added the store s3", r"next     write your bucket .*"),
    "add-tracer": (r"ok       added the tracer otlp", r"next     write the address .*"),
    "add-tracer-kept": (r"ok       skein\.toml has this tracer: it is kept",),
    "upgrade": (
        r"ok       upgraded 2 of 3 packages",
        r"package +before +now",
        r"skein-core +0\.6\.0 +1c5e8a40 +0\.9\.2 +9d2f7b16",
        r"skein-tools +0\.4\.2 +1c5e8a40 +unchanged",
        r"ran      uv run skein migrate with",
        r"changed  uv\.lock",
        r"next     uv run skein check",
    ),
    "upgrade-left": (
        r"failed   uv run skein migrate requires",
        r"failed   the packages .*",
    ),
    "upgrade-dry-run": (r"ok       this is a dry run: nothing is changed", r"plan     uv sync"),
    "upgrade-lock-failed": (
        r"uv       error: .*",
        r"failed",
        r"uv lock --upgrade-package skein-core --upgrade-package skein-drivers-model \\",
        r"  --upgrade-package skein-tools",
        r"failed   uv lock failed \(exit 2\)",
    ),
    "ci-gitlab": (
        r"ok       wrote the CI job for GitLab",
        r"changed  \.gitlab-ci\.yml",
        r"note     the flows need no secret",
        r"missing  an input for flows/hello\.skein",
        r"next     commit the files and push",
    ),
    "image": (
        r"ok       built shop:dbab12665d98",
        r"new      \.skein/Dockerfile",
        r"ran      docker build .*",
        r"next     write this in the options of \[executors\.box\] of skein\.toml:",
        r'         image = "shop:dbab12665d98"',
    ),
    "image-full": (r"ok       built and pushed shop:.*", r"note     the project in it is used .*"),
    "image-failed": (
        r"failed   docker build --file .*",
        r"failed   docker build failed \(exit 1\)",
    ),
    "image-push-failed": (r"         log in to the registry first: docker login",),
    "doctor": (
        r"ok       local",
        r"         type     local, installed",
        r"ok       box",
        r"         image    shop:dbab12665d98, built for this uv\.lock",
        r"ok       2 instances, nothing is missing",
    ),
    "doctor-wrong": (
        r"failed   box",
        r"wrong    image    shop:000000000000, built for another uv\.lock",
        r"         uv run skein image build",
        r"missing  secrets  SHOP_TOKEN",
        r"failed   2 of 2 instances",
    ),
    "doctor-unread": (
        r"ok       local",
        r"failed   flows/bad\.skein has problems.*",
        r"failed   1 flow with problems",
    ),
    "trigger": (
        r"ok       wrote the files that start the flows",
        r"new      deploy/skein\.crontab",
        r"next     read the first lines of each file, then commit them",
    ),
    "trigger-again": (r"ok       up to date", r"         deploy/skein\.crontab"),
    "trigger-print": (r"new      deploy/skein\.crontab", r"CRON_TZ=UTC"),
    "trigger-stale": (
        r"ok       nothing to write: .*",
        r"extra    deploy/skein\.crontab",
        r"         No START line asks for these files now\. .*",
    ),
    "trigger-some": (
        r"note     github-actions does not start:",
        r"           flows/often\.skein \(crontab, gitlab-ci do\)",
        r"next     read the first lines .*",
    ),
    "trigger-none": (
        r"failed   no writer that was asked starts flows/often\.skein",
        r"         Its START line is for crontab, gitlab-ci\.",
        r"         run the command for it too: uv run skein trigger init --writer crontab",
    ),
    "trigger-refused": (
        r"failed   flows/bell\.skein:3:3  R011",
        r"         no installed trigger writer accepts .*",
        r"failed   no installed writer starts these flows",
    ),
    "trigger-edited": (
        r"failed   these files were edited.*",
        r"           deploy/skein\.crontab",
    ),
    "ci-level2": (
        r"ok       wrote the CI jobs for GitHub",
        r"note     the flows need no secret",
        r"warning  two pipelines do not mix their runs",
        r"warning  each job has a machine of its own",
        r"next     commit the files and push",
    ),
    "ci-by-hand": (
        r"failed   cannot .*",
        r"           - local: \.gitlab/skein\.yml",
    ),
}
# Lines to copy into a file are written as they are.
COPIED = ("add-service-by-hand", "add-executor-by-hand", "image-print", "trigger-print")
# These lines of a flow stand on one line: only the line of a step goes on in the next one.
ONE_LINE = re.compile(r"(OTHERWISE|WITH) .*")
TABLES = ("upgrade-dry-run",)
COMMANDS = ("init", "make", "add", "upgrade", "ci", "image", "doctor", "trigger")
NARROW = [
    case.name
    for case in CASES
    if case.name.partition("-")[0] in COMMANDS and case.name not in COPIED
]


def pictures(names: Iterable[str], width: int) -> dict[str, list[str]]:
    """The lines of each case with their colours, several at the same time."""

    def one(name: str) -> tuple[str, list[str]]:
        with tempfile.TemporaryDirectory(prefix="look-") as folder:
            return name, picture(BY_NAME[name], Path(folder).resolve(), width).splitlines()

    with ThreadPoolExecutor(AT_ONCE) as pool:
        return dict(pool.map(one, names))


@pytest.fixture(scope="module")
def coloured() -> dict[str, list[str]]:
    return pictures((*NARROW, *COPIED), 80)


@pytest.fixture(scope="module")
def usual(coloured: dict[str, list[str]]) -> dict[str, list[str]]:
    return {name: [plain(line) for line in lines] for name, lines in coloured.items()}


@pytest.fixture(scope="module")
def narrow() -> dict[str, list[str]]:
    found = pictures(NARROW, 40)
    return {name: [plain(line) for line in lines] for name, lines in found.items()}


@pytest.mark.parametrize("name", SEEN)
def test_a_person_sees_the_result_first_and_the_columns(
    name: str, usual: dict[str, list[str]]
) -> None:
    lines = iter(usual[name])
    for wanted in SEEN[name]:
        assert any(re.fullmatch(wanted, line) for line in lines), wanted


@pytest.mark.parametrize("name", (*NARROW, *COPIED))
def test_one_empty_line_stands_between_two_groups(name: str, usual: dict[str, list[str]]) -> None:
    lines = usual[name]
    assert lines[0] and lines[-1]
    assert not any(a == b == "" for a, b in zip(lines, lines[1:], strict=False))


def one_word(line: str) -> bool:
    """Whether nothing in the line can go to another line: one word of a shell, with its quotes,
    beside the word of the first column."""
    text = line[9:] if re.match(r"[a-z]+ +$| {9}", line[:9]) else line
    return len(SHELL_WORD.findall(text.removesuffix(" \\"))) == 1


def goes_on_well(above: str, line: str) -> bool:
    """Whether a command is broken at the right place: before an option, and before another word
    only where that word had no room in the line above."""
    word = SHELL_WORD.findall(line)[0]
    return line.startswith("  --") or len(above.removesuffix("\\") + word) + 2 > 40


@pytest.mark.parametrize("name", NARROW)
def test_a_narrow_terminal_has_no_line_that_is_too_wide(
    name: str, narrow: dict[str, list[str]]
) -> None:
    """Only one word that is longer than the line goes past its end, and a line of a flow that the
    language does not let go on in the next one. All lines begin in one of two columns, but for
    what a person copies and has no room in the second: it stands at the first, below an empty
    line, and a command goes on behind a `\\`."""
    before = ""
    for line in narrow[name]:
        above, before = before, line
        if ONE_LINE.fullmatch(line[9:].strip()):
            continue
        assert len(line) <= 40 or one_word(line), line
        if above.endswith(" \\"):
            assert re.match(r"  \S", line) and goes_on_well(above, line), line
        elif SHELL.fullmatch(line) or SETTING.fullmatch(line):
            assert above == "" and (line.endswith(" \\") or len(line) > 40 - 9), line
        else:
            table = name in TABLES and re.search(r"\S {2,}\S", line)
            assert not line or table or re.fullmatch(r"[a-z]+ *| {9}", line[:9]), line


@pytest.mark.parametrize(
    "line",
    [
        "uv run skein trigger init --writer crontab --flows flows/a.skein",
        "uv run skein trigger init --writer crontab \\",
        "         uv run skein add driver files --use local",
        "next     uv run skein config drivers.forecast",
        "ran      a sentence that has a-word-at-its-end-with-no-room",
    ],
)
def test_a_line_that_could_be_broken_is_not_one_word(line: str) -> None:
    assert len(line) > 40 and not one_word(line)


ENDS = (".ansi", ".txt")
BOLD = re.compile(r"\x1b\[1m\x1b\[3[123]m(ok|failed)\x1b\[0m")
PROGRAM = re.compile(r"(uv|skein|cd|docker|podman|read -s) \S.*[^.]")  # no sentence


@pytest.mark.parametrize("name", (*NARROW, *COPIED))
def test_one_word_at_most_is_bold_and_says_how_it_ended(
    name: str, coloured: dict[str, list[str]], usual: dict[str, list[str]]
) -> None:
    words = [found[1] for line in coloured[name] if (found := BOLD.match(line))]
    assert len(words) <= 1
    failures = [
        line
        for line in usual[name]
        if line.startswith("failed ") and line != "failed   skein check"
    ]
    if words == ["ok"]:
        assert not failures
    elif not words:  # then a failure of the command itself stands at the end
        assert failures or name.endswith("-print")


@pytest.mark.parametrize("name", NARROW)
def test_a_command_to_copy_is_plain_and_alone(
    name: str, coloured: dict[str, list[str]], usual: dict[str, list[str]]
) -> None:
    for line, seen in zip(coloured[name], usual[name], strict=True):
        if seen[:9].strip() in ("", "next") and PROGRAM.fullmatch(seen[9:]):
            assert line.endswith(seen[9:]), line  # no colour, neither bold nor dim
        elif SHELL.fullmatch(seen) or seen.startswith("  --"):
            assert line == seen
        elif seen[:9].strip() == "next":
            assert "uv run" not in seen, seen
    if any(line.startswith("next ") for line in usual[name]):
        last = " ".join(usual[name]).rpartition("next ")[2]
        assert not re.search(r" (ok|new|changed|ran|missing|note|flow) {3,}", last), last


def test_a_version_of_a_sentence_for_a_person_keeps_that_of_a_program(
    usual: dict[str, list[str]],
) -> None:
    """A command inside the sentence ends the failure, once: behind the words that say what it is
    for, or below them when they leave no room."""
    for name, *last in (
        ("make-no-project", "go to the folder of the project, or make one: uv run skein init demo"),
        (
            "image-no-instance",
            "add one, then run the command again: uv run skein add executor docker",
        ),
        ("image-no-lock", "make it, then run the command again: uv lock"),
        ("ci-exists", "look at it first, then run: uv run skein ci init github --force"),
        (
            "add-driver-local",
            "add a service, with a name of your own and the name of the model:",
            "uv run skein add service <name> --model <model>",
        ),
        (
            "add-steps-own",
            "choose a known one, or write a step of your own:",
            "uv run skein make step <name>",
        ),
        (
            "upgrade-sync-failed",
            "the installed packages may be changed; to install those of uv.lock:",
            "uv sync",
        ),
    ):
        assert usual[name][-len(last) :] == [f"         {line}" for line in last], name


def test_the_page_of_the_pictures_is_that_of_today() -> None:
    folder = ROOT / "tests/look/after"
    assert (folder / "README.md").read_text(encoding="utf-8") == contents()
    files = {f"{name}-{width}{end}" for name in PICTURES for width in WIDTHS for end in ENDS}
    assert {path.name for path in folder.iterdir()} == {"README.md", *files}


def test_no_picture_has_a_folder_of_this_computer(narrow: dict[str, list[str]]) -> None:
    """A path of the project stands as one from the folder where the command runs, so no view
    depends on where the run is."""
    said = " ".join(line.strip() for line in narrow["init-again"])
    assert said.startswith("failed   skein.toml exists: this is a project already")
    for path in (ROOT / "tests/look/after").iterdir():
        assert "look-" not in path.read_text(encoding="utf-8"), path.name


@pytest.mark.parametrize("width", [40, 80])
def test_the_length_of_the_folder_of_the_run_changes_no_picture(
    width: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = []
    for folder in (tmp_path / "a", tmp_path / ("b" * 120) / ("c" * 120)):
        folder.mkdir(parents=True)
        monkeypatch.setenv("TMPDIR", str(folder))
        monkeypatch.setattr(tempfile, "tempdir", str(folder))
        found.append(take("init-again", width))
    assert found[0] == found[1]
    assert "skein.toml" in plain(found[0])
