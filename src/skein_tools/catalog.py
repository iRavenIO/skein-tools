"""The packages skein-tools knows: docs/catalog.md as data."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import yaml

from skein_tools import __version__

GITHUB = "https://github.com/iRavenIO/"


@dataclass(frozen=True)
class Repository:
    key: str
    name: str  # the repository under GITHUB
    packages: bool  # its packages live in packages/<name>

    @property
    def url(self) -> str:
        return GITHUB + self.name


@dataclass(frozen=True)
class Driver:
    binding: str
    provider: str
    package: str
    extra: str | None
    use: str
    default: bool = False  # the provider the hints name for this binding
    note: str = ""  # what `add driver` says about it


@dataclass(frozen=True)
class StepPackage:
    key: str
    package: str
    needs: tuple[str, ...]  # the bindings init binds and add steps hints
    optional: tuple[tuple[str, tuple[str, ...]], ...] = ()  # (binding, the steps that need it)
    note: str = ""  # what `add steps` says about it


@dataclass(frozen=True)
class ModelRunner:
    """A runner of the model server, which is also the extra of its package."""

    name: str
    needs: str  # what the package does not install


@dataclass(frozen=True)
class Part:
    """A package of Platform."""

    kind: str  # executor, store or tracer: its entry point group is `skein.<kind>s`
    name: str  # of the entry point: the type, the scheme
    package: str


@dataclass(frozen=True)
class Writer:
    """A trigger writer of a package: an entry point of `skein.triggers`."""

    name: str
    package: str
    steps: str  # the module of the step package whose START steps it accepts


REPOSITORIES = (
    Repository("core", "Skein", packages=False),
    Repository("drivers", "skein-drivers", packages=True),
    Repository("editor", "skein-editor", packages=False),
    Repository("platform", "skein-platform", packages=True),
    Repository("steps", "skein-steps", packages=True),
    Repository("tools", "skein-tools", packages=False),
)

DRIVERS = (
    Driver("files", "local", "skein-drivers-files", None, "skein_drivers_files:LocalFiles", True),
    Driver("files", "s3", "skein-drivers-s3", None, "skein_drivers_s3:S3Files"),
    Driver(
        "search",
        "local",
        "skein-drivers-search",
        None,
        "skein_drivers_search.local:LocalSearch",
        True,
    ),
    Driver(
        "model", "openai", "skein-drivers-model", "openai", "skein_drivers_model.openai:OpenAIModel"
    ),
    Driver(
        "model",
        "anthropic",
        "skein-drivers-model",
        "anthropic",
        "skein_drivers_model.anthropic:AnthropicModel",
        True,
    ),
    Driver(
        "model",
        "minimax",
        "skein-drivers-model",
        "minimax",
        "skein_drivers_model.minimax:MiniMaxModel",
    ),
    Driver(
        "model", "gemini", "skein-drivers-model", "gemini", "skein_drivers_model.gemini:GeminiModel"
    ),
    Driver(
        "speech",
        "openai",
        "skein-drivers-model",
        "openai",
        "skein_drivers_model.openai:OpenAISpeech",
        True,
    ),
    Driver(
        "speech",
        "minimax",
        "skein-drivers-model",
        "minimax",
        "skein_drivers_model.minimax:MiniMaxSpeech",
    ),
    Driver(
        "decide",
        "typesafe",
        "skein-drivers-decide",
        None,
        "skein_drivers_decide.typesafe:TypeSafeDecide",
        True,
    ),
    Driver(
        "decide",
        "openrouter",
        "skein-drivers-decide",
        None,
        "skein_drivers_decide.typesafe:OpenRouterDecide",
    ),
    Driver(
        "decide",
        "perplexity",
        "skein-drivers-decide",
        None,
        "skein_drivers_decide.typesafe:PerplexityDecide",
    ),
    Driver(
        "decide",
        "openai",
        "skein-drivers-decide",
        None,
        "skein_drivers_decide.openai:OpenAIDecide",
    ),
    Driver(
        "vectors",
        "sqlite",
        "skein-drivers-vectors",
        None,
        "skein_drivers_vectors.sqlite:SqliteVectors",
        True,
        note="skein-drivers-vectors compiles a C file when it is installed: it needs a C compiler",
    ),
    Driver(
        "forecast",
        "local",
        "skein-drivers-forecast",
        None,
        "skein_drivers_forecast:LocalForecast",
        True,
        note="base_url is the address of the model server; one that starts with a run: "
        "uv run skein add service trend --runner transformers --model mistralai/Timestral-5M",
    ),
    Driver("http", "api", "skein-drivers-http", None, "skein_drivers_http:HttpApi", True),
    Driver(
        "graphql", "api", "skein-drivers-graphql", None, "skein_drivers_graphql:GraphQLApi", True
    ),
    Driver(
        "shell",
        "local",
        "skein-drivers-shell",
        None,
        "skein_drivers_shell:LocalShell",
        True,
        note="no command is allowed until allow_run or allow_read in the settings file names it",
    ),
    Driver("email", "smtp", "skein-drivers-email", None, "skein_drivers_email:SmtpEmail", True),
    Driver(
        "github",
        "api",
        "skein-drivers-github",
        None,
        "skein_drivers_github:GitHubApi",
        True,
        note="set the token. SKEIN_DRIVERS__GITHUB__PRIVATE_KEY is only for a GitHub App, which "
        "also needs the extra app of the package",
    ),
    Driver("gitlab", "api", "skein-drivers-gitlab", None, "skein_drivers_gitlab:GitLabApi", True),
    Driver(
        "jira",
        "api",
        "skein-drivers-jira",
        None,
        "skein_drivers_jira:JiraApi",
        True,
        note="set email in the settings file too: the account that the token belongs to",
    ),
    Driver("slack", "api", "skein-drivers-slack", None, "skein_drivers_slack:SlackApi", True),
    Driver(
        "mcp",
        "client",
        "skein-drivers-mcp",
        None,
        "skein_drivers_mcp:McpClient",
        True,
        note="set command or url in the settings file: the server to start, or its address",
    ),
    Driver(
        "argo_cd",
        "api",
        "skein-drivers-argo-cd",
        None,
        "skein_drivers_argo_cd:ArgoCdApi",
        True,
    ),
    Driver(
        "argo_workflows",
        "api",
        "skein-drivers-argo-workflows",
        None,
        "skein_drivers_argo_workflows:ArgoWorkflowsApi",
        True,
    ),
    Driver(
        "artifactory",
        "api",
        "skein-drivers-artifactory",
        None,
        "skein_drivers_artifactory:ArtifactoryApi",
        True,
    ),
    Driver(
        "azure_devops",
        "api",
        "skein-drivers-azure-devops",
        None,
        "skein_drivers_azure_devops:AzureDevopsApi",
        True,
    ),
    Driver(
        "bitbucket",
        "api",
        "skein-drivers-bitbucket",
        None,
        "skein_drivers_bitbucket:BitbucketApi",
        True,
    ),
    Driver(
        "confluence",
        "api",
        "skein-drivers-confluence",
        None,
        "skein_drivers_confluence:ConfluenceApi",
        True,
    ),
    Driver(
        "discord",
        "api",
        "skein-drivers-discord",
        None,
        "skein_drivers_discord:DiscordApi",
        True,
    ),
    Driver(
        "gitea",
        "api",
        "skein-drivers-gitea",
        None,
        "skein_drivers_gitea:GiteaApi",
        True,
    ),
    Driver(
        "jenkins",
        "api",
        "skein-drivers-jenkins",
        None,
        "skein_drivers_jenkins:JenkinsApi",
        True,
    ),
    Driver(
        "linear",
        "api",
        "skein-drivers-linear",
        None,
        "skein_drivers_linear:LinearApi",
        True,
    ),
    Driver(
        "mattermost",
        "api",
        "skein-drivers-mattermost",
        None,
        "skein_drivers_mattermost:MattermostApi",
        True,
    ),
    Driver(
        "nexus",
        "api",
        "skein-drivers-nexus",
        None,
        "skein_drivers_nexus:NexusApi",
        True,
    ),
    Driver(
        "notion",
        "api",
        "skein-drivers-notion",
        None,
        "skein_drivers_notion:NotionApi",
        True,
    ),
    Driver(
        "oci",
        "api",
        "skein-drivers-oci",
        None,
        "skein_drivers_oci:OciApi",
        True,
    ),
    Driver(
        "sentry",
        "api",
        "skein-drivers-sentry",
        None,
        "skein_drivers_sentry:SentryApi",
        True,
    ),
    Driver(
        "snyk",
        "api",
        "skein-drivers-snyk",
        None,
        "skein_drivers_snyk:SnykApi",
        True,
    ),
    Driver(
        "sonarqube",
        "api",
        "skein-drivers-sonarqube",
        None,
        "skein_drivers_sonarqube:SonarQubeApi",
        True,
    ),
    Driver(
        "teams",
        "api",
        "skein-drivers-teams",
        None,
        "skein_drivers_teams:TeamsApi",
        True,
    ),
    Driver(
        "telegram",
        "api",
        "skein-drivers-telegram",
        None,
        "skein_drivers_telegram:TelegramApi",
        True,
    ),
    Driver(
        "youtrack",
        "api",
        "skein-drivers-youtrack",
        None,
        "skein_drivers_youtrack:YouTrackApi",
        True,
    ),
)

CONTRACTS = {
    "files": "skein_drivers_files:Files",
    "search": "skein_drivers_search:Search",
    "model": "skein_drivers_model:Model",
    "speech": "skein_drivers_model:Speech",
    "decide": "skein_drivers_decide:Decide",
    "vectors": "skein_drivers_vectors:Vectors",
    "forecast": "skein_drivers_forecast:Forecast",
    "http": "skein_drivers_http:Http",
    "graphql": "skein_drivers_graphql:GraphQL",
    "shell": "skein_drivers_shell:Shell",
    "email": "skein_drivers_email:Email",
    "github": "skein_drivers_github:GitHub",
    "gitlab": "skein_drivers_gitlab:GitLab",
    "jira": "skein_drivers_jira:Jira",
    "slack": "skein_drivers_slack:Slack",
    "mcp": "skein_drivers_mcp:Mcp",
    "argo_cd": "skein_drivers_argo_cd:ArgoCd",
    "argo_workflows": "skein_drivers_argo_workflows:ArgoWorkflows",
    "artifactory": "skein_drivers_artifactory:Artifactory",
    "azure_devops": "skein_drivers_azure_devops:AzureDevops",
    "bitbucket": "skein_drivers_bitbucket:Bitbucket",
    "confluence": "skein_drivers_confluence:Confluence",
    "discord": "skein_drivers_discord:Discord",
    "gitea": "skein_drivers_gitea:Gitea",
    "jenkins": "skein_drivers_jenkins:Jenkins",
    "linear": "skein_drivers_linear:Linear",
    "mattermost": "skein_drivers_mattermost:Mattermost",
    "nexus": "skein_drivers_nexus:Nexus",
    "notion": "skein_drivers_notion:Notion",
    "oci": "skein_drivers_oci:Oci",
    "sentry": "skein_drivers_sentry:Sentry",
    "snyk": "skein_drivers_snyk:Snyk",
    "sonarqube": "skein_drivers_sonarqube:SonarQube",
    "teams": "skein_drivers_teams:Teams",
    "telegram": "skein_drivers_telegram:Telegram",
    "youtrack": "skein_drivers_youtrack:YouTrack",
    "queue": "skein_drivers_queue:Queue",
    "sql": "skein_drivers_sql:Sql",
}

# Packages with a contract and no provider: the project brings its own class.
CONTRACT_ONLY = {
    "queue": "skein-drivers-queue",
    "sql": "skein-drivers-sql",
}

# The provider that speaks the API of a model profile (`api` in profiles.yaml).
PROFILE_PACKAGE = "skein_drivers_model"
PROFILE_APIS = ("openai", "anthropic")

START_NOTE = (
    "its START steps read their inputs from [inputs.env] of skein.toml: copy the table from the "
    "README of the package, then run skein trigger init"
)

STEP_PACKAGES = (
    StepPackage("data", "skein-steps-data", ("files",)),
    StepPackage(
        "ai",
        "skein-steps-ai",
        ("files", "model", "search"),
        optional=(
            ("speech", ("transcribe", "transcribe_with_timings", "speak")),
            ("decide", ("classify", "classify_at", "screen_text_at")),
            ("forecast", ("forecast",)),
            ("vectors", ("index_vectors", "retrieve_similar")),
        ),
    ),
    StepPackage("http", "skein-steps-http", ("http",)),
    StepPackage("email", "skein-steps-email", ("email",)),
    StepPackage("github", "skein-steps-github", ("github",), note=START_NOTE),
    StepPackage("gitlab", "skein-steps-gitlab", ("gitlab",), note=START_NOTE),
    StepPackage("jira", "skein-steps-jira", ("jira",)),
    StepPackage("slack", "skein-steps-slack", ("slack",)),
    StepPackage("mcp", "skein-steps-mcp", ("mcp",)),
)

# What `[services.<name>]` names: a model server with a runner for each kind of model.
SERVICE = "skein_drivers_local:ModelServer"
SERVICE_PACKAGE = "skein-drivers-local"
RUNNERS = (
    ModelRunner("ollama", needs="Ollama itself has to be on the machine: https://ollama.com"),
    ModelRunner(
        "transformers",
        needs="The models of Timestral need Mistral's package too:\n"
        '  uv add "timestral @ git+https://github.com/mistralai/timestral'
        '@a534bdbd244d64f3d9d743f46c7bf6fc330ed4ff"\n'
        "The licence of these models gives no rights to a company whose group had a revenue of "
        "more than 20 million US dollars in the month before. Read it beside the model.",
    ),
)

PLATFORM = (
    Part("executor", "docker", "skein-executors-docker"),
    Part("store", "s3", "skein-stores-s3"),
    Part("tracer", "otlp", "skein-tracing-otlp"),
)

WRITERS = (
    Writer("gitlab-ci", "skein-drivers-gitlab", "skein_steps_gitlab"),
    Writer("github-actions", "skein-drivers-github", "skein_steps_github"),
)

CORE = "skein-core"
TOOLS = "skein-tools"
EDITOR = "skein-editor"
# The oldest version that a requirement asks for, where the commands need one. The core: as in
# the dependencies of this package.
VERSIONS = {CORE: "0.11.1", TOOLS: __version__}


def repository_of(package: str) -> Repository:
    """The repository a package comes from: the core, the tools, the editor, or a package
    repository."""
    if package == CORE:
        return _repository("core")
    if package == TOOLS:
        return _repository("tools")
    if package == EDITOR:
        return _repository("editor")
    if package.startswith("skein-drivers-"):
        return _repository("drivers")
    if package.startswith("skein-steps-"):
        return _repository("steps")
    if any(package == part.package for part in PLATFORM):
        return _repository("platform")
    raise KeyError(f"{package} is not a package of the catalog")


def _repository(key: str) -> Repository:
    return next(r for r in REPOSITORIES if r.key == key)


def folder_of(package: str) -> str:
    """Its folder under `packages/`: skein-drivers-model -> model, but in Platform
    skein-stores-s3 -> stores-s3."""
    if repository_of(package).key == "platform":
        return package.removeprefix("skein-")
    return package.split("-", 2)[2].replace("-", "_")  # the folders of the drivers have `_`


def part(kind: str, name: str) -> Part | None:
    return next((p for p in PLATFORM if (p.kind, p.name) == (kind, name)), None)


def bindings() -> tuple[str, ...]:
    """Every binding the catalog has a driver for, in the catalog's order."""
    return tuple(dict.fromkeys(d.binding for d in DRIVERS))


def providers(binding: str) -> tuple[str, ...]:
    return tuple(d.provider for d in DRIVERS if d.binding == binding)


def driver(binding: str, provider: str) -> Driver | None:
    return next((d for d in DRIVERS if d.binding == binding and d.provider == provider), None)


def default_driver(binding: str) -> Driver:
    return next(d for d in DRIVERS if d.binding == binding and d.default)


def contract_package(binding: str) -> str:
    """The package that has the contract of `binding`."""
    return CONTRACT_ONLY.get(binding) or default_driver(binding).package


@dataclass(frozen=True)
class Profile:
    name: str
    provider: str  # the model provider whose class takes it
    has_address: bool  # without one, the project must set base_url


def profiles() -> tuple[Profile, ...]:
    """The model profiles of the installed `skein-drivers-model`, read from its file so the
    list is never old; none when the package is not installed here."""
    spec = find_spec(PROFILE_PACKAGE)
    for folder in (spec.submodule_search_locations or ()) if spec else ():
        path = Path(folder) / "profiles.yaml"
        if path.is_file():
            data: dict[str, dict[str, Any]] = yaml.safe_load(path.read_text(encoding="utf-8"))
            return tuple(
                Profile(name, row["api"], bool(row.get("base_url")))
                for name, row in data.items()
                if row.get("api") in PROFILE_APIS
            )
    return ()


def profile(name: str) -> Profile | None:
    return next((p for p in profiles() if p.name == name), None)


def unknown_profile(name: str) -> str:
    known = ", ".join(p.name for p in profiles())
    if known:
        return f"unknown profile {name!r}; known: {known}"
    return (
        f"cannot look up the profile {name!r}: skein-drivers-model is not installed here. In a "
        "project that has it: uv run skein add driver model --profile <name>"
    )


def step_package(key: str) -> StepPackage | None:
    return next((p for p in STEP_PACKAGES if p.key == key), None)


def known_pairs() -> str:
    """The known binding and provider pairs, for an error message."""
    pairs = [
        f"{d.binding} --use {d.provider}" if len(providers(d.binding)) > 1 else d.binding
        for d in DRIVERS
    ]
    return ", ".join([*pairs, *(f"{b} --use module:Class" for b in CONTRACT_ONLY)])


def with_line(binding: str) -> str:
    """The sub-line of a flow that names the binding (core docs/20)."""
    return f"WITH the {binding} driver [{binding}]"
