"""The cases: every command of this package in its usual states and in its failures."""

from __future__ import annotations

import hashlib
from typing import Any

from skein_tools.runner import Completed
from tests.answers import config_answer
from tests.look.capture import UV, Case

COMMANDS = ("init", "make", "add", "upgrade", "ci", "image", "doctor", "trigger")
NO_ANSWER = Completed(2, "", "error: No answer from github.com\n  Check the network.\n")

# What `uv run skein ...` of a project answers, as the core writes it where no terminal is.
CHECK = ("uv", "run", "skein", "check")
CHECKED = {CHECK: Completed(0, "no problems\n")}
NOT_CHECKED = {
    CHECK: Completed(
        2,
        "",
        "flows/hello.skein:4:3: no THEN step matches 'hello is said to Mira' (P002)\n"
        "  Each step line is the sentence of one step.\n"
        "  Correct the line, or write the step.\n",
    )
}
CONFIG = ("uv", "run", "skein", "config")
SHOWN = Completed(
    2,
    "drivers.model.api_key = <missing> (missing)\n"
    "drivers.model.model = <missing> (missing)\n"
    "drivers.model.max_tokens = 1024 (default)\n"
    "drivers.model.timeout_s = 60.0 (default)\n",
    "skein.toml:1:1: drivers.model.api_key is required and has no value (C003)\n"
    "  What it belongs to cannot start without it.\n"
    "  Set SKEIN_DRIVERS__MODEL__API_KEY in the environment.\n",
)


def config(binding: str, recorded: str) -> dict[Any, Completed]:
    """The settings of a binding, as `skein config --json` gives them."""
    return {(*CONFIG, f"drivers.{binding}", "--json"): config_answer(binding, recorded)}


UNREAD = {
    (*CONFIG, "drivers.model", "--json"): Completed(
        2, "", "skein.toml: use = skein_drivers_model:Nothing cannot be loaded"
    )
}
INIT: dict[Any, Completed] = {**config("files", "files"), **config("search", "search"), **CHECKED}
MODEL: dict[Any, Completed] = {**config("model", "anthropic"), (*CONFIG, "drivers.model"): SHOWN}

# A project with one flow and one step.
TOML = '[skein]\nflows = "flows/"\n\n[use]\nsteps = ["steps/"]\n'
PYPROJECT = '[project]\nname = "shop"\nrequires-python = ">=3.12"\ndependencies = ["pytest"]\n'
LOCK = "version = 1\n"
STEP = '''\
from skein import Result, given


@given("the text {text}")
def text(ctx, text: str) -> Result:
    """Give the text."""
    return Result(0, {"value": text})
'''
SHOP = {
    "skein.toml": TOML,
    "pyproject.toml": PYPROJECT,
    "uv.lock": LOCK,
    "steps/text.py": STEP,
    "flows/daily.skein": "FLOW: Daily\n\n  START every day at 07:30\n\n  GIVEN the text hello\n",
}
FAKE_MODEL = {
    **SHOP,
    "skein.toml": TOML + '\n[drivers.model]\nuse = "fake:fixtures/model.yaml"\n'
    'contract = "skein_drivers_model:Model"\n',
}


def with_toml(more: str) -> dict[str, str]:
    return {**SHOP, "skein.toml": TOML + more}


# `skein upgrade`
OLD, NEW = "1c5e8a40" * 5, "9d2f7b16" * 5
GIT = "https://github.com/iRavenIO"


def lock(version: str, commit: str) -> str:
    text = 'version = 1\n\n[[package]]\nname = "shop"\nsource = { virtual = "." }\n'
    for name, number, at in (
        ("skein-core", version, commit),
        ("skein-drivers-model", "0.4.0", commit),
        ("skein-tools", "0.4.2", OLD),
    ):
        text += f'\n[[package]]\nname = "{name}"\nversion = "{number}"\n'
        text += f'source = {{ git = "{GIT}/{name}?branch=main#{at}" }}\n'
    return text


UPGRADE = {
    **SHOP,
    "pyproject.toml": '[project]\nname = "shop"\ndependencies = [\n'
    f'  "skein-core @ git+{GIT}/Skein@main",\n'
    f'  "skein-drivers-model @ git+{GIT}/skein-drivers@main#subdirectory=packages/model",\n'
    f'  "skein-tools @ git+{GIT}/skein-tools@main",\n]\n',
    "uv.lock": lock("0.6.0", OLD),
}
MIGRATE = ("uv", "run", "skein", "migrate")
MIGRATED = {
    (*MIGRATE, "with"): Completed(0, "changed flows/daily.skein: lines 5, 9\n"),
    (*MIGRATE, "requires"): Completed(0, "nothing to do: the project has the forms of today\n"),
}
LEFT = {
    **MIGRATED,
    (*MIGRATE, "requires"): Completed(
        2, "", "flows/daily.skein:9: the tag [gpu fast] is no word; change it by hand\n"
    ),
}

# `skein image build` and `skein doctor`
SHORT = hashlib.sha256(LOCK.encode()).hexdigest()[:12]
EXECUTORS = """
[executors]
order = ["local", "box"]

[executors.local]
type = "local"

[executors.box]
type = "docker"
offers = ["container"]
options = { image = "shop:IMAGE" }
"""
SECRET_STEP = '''\
from skein import when


@when("{text} is sent", env=["SHOP_TOKEN:secret"])
def send(ctx, text: str):
    """Send a text."""
'''
BOX_FLOW = """\
FLOW: Send
  WHEN "a" is sent
  WHEN "b" is sent
    REQUIRES a place of its own [container]
"""


def box(image: str) -> dict[str, str]:
    return {
        **with_toml(EXECUTORS.replace("shop:IMAGE", image)),
        "steps/send.py": SECRET_STEP,
        "flows/send.skein": BOX_FLOW,
    }


FROM_GIT = {
    **box("shop"),
    "uv.lock": f'version = 1\n\n[[package]]\nname = "skein"\nsource = {{ git = "{GIT}/Skein" }}\n',
}
FAILED = Completed(1)

# `skein trigger init`
WRITTEN = "deploy/skein.crontab"
OFTEN = {
    **SHOP,
    "flows/often.skein": "FLOW: Often\n\n  START every 2 minutes\n\n  GIVEN the text hello\n",
}
BELL = '''\
from skein import Result, Start


class Bell(Start):
    """The flow starts when the bell rings."""

    pattern = "when the bell rings"
    params = {}

    def run(self, ctx) -> Result:
        return Result(0)
'''
RINGS = {
    **SHOP,
    "steps/bell.py": BELL,
    "flows/bell.skein": "FLOW: Bell\n\n  START when the bell rings\n\n  GIVEN the text hello\n",
}

ADD_DRIVER = ("add", "driver")
DRIVER_USE = (*ADD_DRIVER, "model", "--use", "anthropic")
MAKE = ("make", "step")
OTHERWISE = "the standard answer for {label} is taken"

HELPS = (
    ("init",), ("make",), ("make", "step"), ("add",), ("add", "driver"), ("add", "steps"),
    ("add", "service"), ("add", "executor"), ("add", "store"), ("add", "tracer"), ("upgrade",),
    ("ci",), ("ci", "init"), ("image",), ("image", "build"), ("doctor",), ("trigger",),
    ("trigger", "init"),
)  # fmt: skip

CASES = (
    *(Case(f"help-{'-'.join(words)}", (*words, "--help")) for words in HELPS),
    # skein init
    Case("init", ("init", "demo"), answers=INIT),
    Case("init-none", ("init", "demo", "--steps", "none"), answers=CHECKED),
    Case(
        "init-model",
        ("init", "demo", "--steps", "ai", "--model", "anthropic"),
        answers={**INIT, **MODEL},
    ),
    Case(
        "init-profile",
        ("init", "demo", "--steps", "none", "--model", "qwen"),
        answers={**CHECKED, **MODEL},
    ),
    Case(
        "init-unread",
        ("init", "demo", "--steps", "none", "--model", "anthropic"),
        answers={**CHECKED, **UNREAD},
    ),
    Case("init-check", ("init", "demo", "--steps", "none"), answers=NOT_CHECKED),
    Case("init-uv-failed", ("init", "demo"), answers={("uv", "add"): NO_ANSWER}),
    Case("init-again", ("init",), files=SHOP),
    Case("init-unknown-steps", ("init", "demo", "--steps", "data,nothing")),
    Case("init-unknown-model", ("init", "demo", "--model", "nothing")),
    Case("init-no-uv", ("init", "demo"), found={}),
    # skein make step
    Case("make", (*MAKE, "write_answer"), files=SHOP),
    Case("make-test", (*MAKE, "write_answer", "--model", "--test"), files=SHOP),
    Case(
        "make-no-pytest",
        (*MAKE, "write_answer", "--test"),
        files={**SHOP, "pyproject.toml": PYPROJECT.replace('"pytest"', "")},
    ),
    Case(
        "make-using",
        (*MAKE, "check_answer", "--using", "[writer] writes and [judge] checks"),
        files=SHOP,
    ),
    Case("make-once", (*MAKE, "send_reply", "--then", "--once", "{text}"), files=SHOP),
    Case("make-otherwise", (*MAKE, "standard_answer", "--otherwise", OTHERWISE), files=SHOP),
    Case(
        "make-problem",
        (*MAKE, "write_answer"),
        files={**SHOP, "steps/broken.py": "import nothing_of_this_name\n"},
    ),
    Case(
        "make-same",
        (*MAKE, "write_answer"),
        files={
            **SHOP,
            "steps/other.py": STEP.replace("given", "when").replace(
                "the text {text}", "write answer {text}"
            ),
        },
    ),
    Case("make-exists", (*MAKE, "text"), files=SHOP),
    Case("make-name", (*MAKE, "Write-Answer"), files=SHOP),
    Case("make-bad-using", (*MAKE, "write_answer", "--using", "[My Writer] writes"), files=SHOP),
    Case("make-bad-once", (*MAKE, "write_answer", "--once", "{nothing}"), files=SHOP),
    Case("make-bad-otherwise", (*MAKE, "take", "--otherwise", "the {a:row} is taken"), files=SHOP),
    Case(
        "make-otherwise-model",
        (*MAKE, "take", "--otherwise", "it is taken", "--model"),
        files=SHOP,
    ),
    Case("make-no-project", (*MAKE, "write_answer")),
    # skein add driver
    Case("add-driver", DRIVER_USE, files=FAKE_MODEL, answers=MODEL),
    Case(
        "add-driver-profile",
        (*ADD_DRIVER, "model", "--profile", "qwen"),
        files=FAKE_MODEL,
        answers=MODEL,
    ),
    Case(
        "add-driver-note",
        (*ADD_DRIVER, "files", "--use", "local", "--model", "gemma4"),
        files=SHOP,
        answers=config("files", "files"),
    ),
    Case("add-driver-class", (*ADD_DRIVER, "sql", "--use", "shop.db:Db"), files=SHOP),
    Case("add-driver-unread", DRIVER_USE, files=SHOP, answers=UNREAD),
    Case("add-driver-no-use", (*ADD_DRIVER, "model"), files=SHOP),
    Case("add-driver-unknown", (*ADD_DRIVER, "paint"), files=SHOP),
    Case("add-driver-local", (*ADD_DRIVER, "local"), files=SHOP),
    Case("add-driver-contract", (*ADD_DRIVER, "sql", "--use", "any"), files=SHOP),
    Case(
        "add-driver-local-plain",
        (*ADD_DRIVER, "local"),
        files=SHOP,
        env={"UV_RUN_RECURSION_DEPTH": ""},  # started without `uv run`
    ),
    Case("add-driver-fake", (*ADD_DRIVER, "paint", "--use", "fake:a.yaml"), files=SHOP),
    Case("add-driver-bad-profile", (*ADD_DRIVER, "model", "--profile", "nothing"), files=SHOP),
    Case("add-driver-profile-of", (*ADD_DRIVER, "files", "--profile", "qwen"), files=SHOP),
    Case(
        "add-driver-profile-use",
        (*ADD_DRIVER, "model", "--use", "gemini", "--profile", "qwen"),
        files=SHOP,
    ),
    Case(
        "add-driver-uv-failed",
        DRIVER_USE,
        files=SHOP,
        answers={("uv", "add"): NO_ANSWER},
    ),
    Case("add-driver-no-uv", DRIVER_USE, files=SHOP, found={}),
    Case("add-driver-no-project", DRIVER_USE),
    # skein add steps
    Case("add-steps", ("add", "steps", "ai"), files=SHOP, answers=CHECKED),
    Case("add-steps-note", ("add", "steps", "gitlab"), files=SHOP, answers=CHECKED),
    Case(
        "add-steps-again",
        ("add", "steps", "data"),
        files={
            **SHOP,
            "skein.toml": '[use]\nsteps = ["steps/", "skein-steps-data"]\n\n[drivers.files]\n'
            'use = "skein_drivers_files:LocalFiles"\n',
            "pyproject.toml": PYPROJECT.replace('"pytest"', '"skein-steps-data"'),
        },
        answers=CHECKED,
    ),
    Case("add-steps-check", ("add", "steps", "data"), files=SHOP, answers=NOT_CHECKED),
    Case("add-steps-unknown", ("add", "steps", "nothing"), files=SHOP),
    Case("add-steps-own", ("add", "steps", "shell"), files=SHOP),
    Case("add-steps-requirement", ("add", "steps", "what is this?"), files=SHOP),
    Case("add-steps-uv-failed", ("add", "steps", "ai"), SHOP, {("uv", "add"): NO_ANSWER}),
    # skein add editor
    Case("add-editor", ("add", "editor"), files=SHOP),
    # skein add service
    Case("add-service", ("add", "service", "assistant", "--model", "gemma4"), files=SHOP),
    Case(
        "add-service-transformers",
        (
            "add",
            "service",
            "trend",
            "--runner",
            "transformers",
            "--model",
            "mistralai/Timestral-5M",
        ),
        files=SHOP,
    ),
    Case(
        "add-service-taken",
        ("add", "service", "assistant", "--model", "gemma4"),
        files=with_toml('\n[services.assistant]\nuse = "shop.serve:Serve"\n'),
    ),
    Case(
        "add-service-driver",
        ("add", "service", "model", "--model", "gemma4"),
        files=FAKE_MODEL,
    ),
    Case("add-service-name", ("add", "service", "my-model", "--model", "gemma4"), files=SHOP),
    Case("add-service-core", ("add", "service", "log", "--model", "gemma4"), files=SHOP),
    Case("add-service-model", ("add", "service", "a", "--model="), files=SHOP),
    Case("add-service-runner", ("add", "service", "a", "--model", "b", "--runner", "c"), SHOP),
    Case(
        "add-service-by-hand",
        ("add", "service", "assistant", "--model", "gemma4"),
        files={**SHOP, "skein.toml": 'services = { other = { use = "a:B" } }\n'},
    ),
    # skein add executor, store and tracer
    Case("add-executor", ("add", "executor", "docker"), files=SHOP),
    Case("add-executor-kept", ("add", "executor", "docker"), files=box("shop")),
    Case("add-executor-unknown", ("add", "executor", "kubernetes"), files=SHOP),
    Case(
        "add-executor-by-hand",
        ("add", "executor", "docker"),
        files={**SHOP, "skein.toml": 'executors = { local = { type = "local" } }\n'},
    ),
    Case("add-store", ("add", "store", "s3"), files=SHOP, answers=config("storage", "s3")),
    Case(
        "add-store-kept",
        ("add", "store", "s3"),
        files=with_toml('\n[store]\nurl = "s3://runs/shop"\nbinding = "storage"\n'),
    ),
    Case(
        "add-store-other",
        ("add", "store", "s3"),
        files=with_toml('\n[store]\nurl = "file:///runs"\n'),
    ),
    Case(
        "add-store-binding",
        ("add", "store", "s3"),
        files=with_toml('\n[drivers.storage]\nuse = "shop.disk:Disk"\n'),
    ),
    Case("add-tracer", ("add", "tracer", "otlp"), files=SHOP),
    Case("add-tracer-kept", ("add", "tracer", "otlp"), with_toml('\n[tracing]\nuse = "otlp"\n')),
    Case("add-tracer-other", ("add", "tracer", "otlp"), with_toml('\n[tracing]\nuse = "file"\n')),
    Case("add-nothing", ("add",), files=SHOP),
    # skein upgrade
    Case("upgrade", ("upgrade",), UPGRADE, MIGRATED, lock=lock("0.9.2", NEW)),
    Case("upgrade-left", ("upgrade",), UPGRADE, LEFT, lock=lock("0.9.2", NEW)),
    Case("upgrade-dry-run", ("upgrade", "--dry-run"), UPGRADE),
    Case("upgrade-lock-failed", ("upgrade",), UPGRADE, {("uv", "lock"): NO_ANSWER}),
    Case("upgrade-sync-failed", ("upgrade",), UPGRADE, {("uv", "sync"): NO_ANSWER}),
    Case("upgrade-nothing", ("upgrade",), files=SHOP),
    Case("upgrade-no-pyproject", ("upgrade",), files={"skein.toml": TOML}),
    Case("upgrade-no-uv", ("upgrade",), files=UPGRADE, found={}),
    Case("upgrade-no-project", ("upgrade",)),
    # skein ci init
    Case("ci-github", ("ci", "init", "github"), files=SHOP),
    Case(
        "ci-gitlab",
        ("ci", "init", "gitlab", "--flow", "flows/hello.skein"),
        files={
            **SHOP,
            ".gitlab-ci.yml": "stages: [test]\n",
            "flows/hello.skein": "FLOW: Hello\n\n  GIVEN the text {input.name}\n",
        },
    ),
    Case(
        "ci-not-the-root",
        ("ci", "init", "github"),
        files={".git/HEAD": "", **{f"app/{name}": text for name, text in SHOP.items()}},
        folder="app",
    ),
    Case(
        "ci-exists",
        ("ci", "init", "github"),
        files={**SHOP, ".github/workflows/skein.yml": "name: skein\n"},
    ),
    Case(
        "ci-by-hand",
        ("ci", "init", "gitlab"),
        files={**SHOP, ".gitlab-ci.yml": "include: &a [one.yml]\nother: *a\n"},
    ),
    Case(
        "ci-level2",
        ("ci", "init", "github", "--level", "2"),
        files={
            **SHOP,
            "flows/daily.skein": "FLOW: Daily\n\n  GIVEN the text hello\n    AS [first]\n"
            "  GIVEN the text again\n",
        },
    ),
    Case("ci-no-flow", ("ci", "init", "github", "--flow", "flows/no.skein"), files=SHOP),
    Case("ci-outside", ("ci", "init", "github", "--flow", "../no.skein"), files=SHOP),
    Case("ci-path", ("ci", "init", "github", "--flow", "flows/$HOME.skein"), files=SHOP),
    Case("ci-no-project", ("ci", "init", "github")),
    # skein image build
    Case("image", ("image", "build"), files=box("shop")),
    Case("image-full", ("image", "build", "--full", "--push"), files=box("shop")),
    Case("image-same", ("image", "build"), files=box(f"shop:{SHORT}")),
    Case("image-print", ("image", "build", "--print"), files=SHOP),
    Case("image-failed", ("image", "build"), FROM_GIT, {("docker", "build"): FAILED}),
    Case(
        "image-secret-failed",
        ("image", "build", "--secret", "id=netrc,src=netrc"),
        FROM_GIT,
        {("docker", "build"): FAILED},
    ),
    Case(
        "image-push-failed",
        ("image", "build", "--push"),
        box("registry.example.com/shop"),
        {("docker", "push"): FAILED},
    ),
    Case("image-no-instance", ("image", "build"), files=SHOP),
    Case("image-unknown", ("image", "build", "--instance", "gpu"), files=box("shop")),
    Case("image-bad-secret", ("image", "build", "--secret", "token"), files=box("shop")),
    Case(
        "image-unset-secret",
        ("image", "build", "--secret", "id=netrc,env=NOT_SET_HERE"),
        files=box("shop"),
    ),
    Case("image-no-docker", ("image", "build"), files=box("shop"), found={"uv": UV}),
    Case(
        "image-no-lock",
        ("image", "build"),
        files={name: text for name, text in box("shop").items() if name != "uv.lock"},
    ),
    Case(
        "image-folder",
        ("image", "build"),
        files={
            **box("shop"),
            "uv.lock": 'version = 1\n\n[[package]]\nname = "own"\nsource = { directory = "own" }\n',
        },
    ),
    Case("image-no-project", ("image", "build")),
    # skein doctor
    Case("doctor", ("doctor",), files=box(f"shop:{SHORT}"), env={"SHOP_TOKEN": "a"}),
    Case("doctor-wrong", ("doctor",), files=box("shop:000000000000")),
    Case(
        "doctor-type",
        ("doctor",),
        files=with_toml('\n[executors.far]\ntype = "kubernetes"\n'),
    ),
    Case(
        "doctor-unread",
        ("doctor",),
        files={**SHOP, "flows/bad.skein": "FLOW: Bad\n\n  WHEN nobody has this step\n"},
    ),
    Case("doctor-toml", ("doctor",), files={"skein.toml": "[use\n"}),
    Case("doctor-setting", ("doctor",), files=with_toml("\n[executors]\norder = 5\n")),
    Case("doctor-env", ("doctor", "--env", "no.env"), files=SHOP),
    Case("doctor-no-project", ("doctor",)),
    # skein trigger init
    Case("trigger", ("trigger", "init"), files=SHOP),
    Case("trigger-again", ("trigger", "init"), files=SHOP, before=(("trigger", "init"),)),
    Case("trigger-print", ("trigger", "init", "--print", "--writer", "crontab"), files=SHOP),
    Case(
        "trigger-nothing",
        ("trigger", "init"),
        files={**SHOP, "flows/daily.skein": "FLOW: Daily\n\n  GIVEN the text hello\n"},
    ),
    Case(
        "trigger-stale",
        ("trigger", "init"),
        files=SHOP,
        before=(("trigger", "init"),),
        then={"flows/daily.skein": "FLOW: Daily\n\n  GIVEN the text hello\n"},
    ),
    Case("trigger-some", ("trigger", "init"), files=OFTEN),
    Case("trigger-none", ("trigger", "init", "--writer", "github-actions"), files=OFTEN),
    Case("trigger-refused", ("trigger", "init"), files=RINGS),
    Case("trigger-edited", ("trigger", "init"), files={**SHOP, WRITTEN: "0 0 * * * backup\n"}),
    Case(
        "trigger-broken",
        ("trigger", "init"),
        files={**SHOP, "flows/bad.skein": "FLOW: Bad\n\n  START when nobody knows this step\n"},
    ),
    Case("trigger-unknown", ("trigger", "init", "--writer", "nothing"), files=SHOP),
    Case("trigger-record", ("trigger", "init"), files={**SHOP, ".skein-triggers.json": "[]"}),
    Case("trigger-toml", ("trigger", "init"), files=with_toml("\n[executors]\norder = 5\n")),
    Case("trigger-no-project", ("trigger", "init")),
)
BY_NAME = {case.name: case for case in CASES}
