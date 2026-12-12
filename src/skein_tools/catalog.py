"""The packages skein-tools knows: docs/catalog.md as data."""

from __future__ import annotations

from dataclasses import dataclass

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


@dataclass(frozen=True)
class StepPackage:
    key: str
    package: str
    needs: tuple[str, ...]  # the bindings init binds and add steps hints
    optional: tuple[tuple[str, tuple[str, ...]], ...] = ()  # (binding, the steps that need it)


REPOSITORIES = (
    Repository("core", "Skein", packages=False),
    Repository("drivers", "skein-drivers", packages=True),
    Repository("steps", "skein-steps", packages=True),
    Repository("tools", "skein-tools", packages=False),
)

DRIVERS = (
    Driver("files", "local", "skein-drivers-files", None, "skein_drivers_files:LocalFiles", True),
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
)

CONTRACTS = {
    "files": "skein_drivers_files:Files",
    "search": "skein_drivers_search:Search",
    "model": "skein_drivers_model:Model",
    "speech": "skein_drivers_model:Speech",
}

STEP_PACKAGES = (
    StepPackage("data", "skein-steps-data", ("files",)),
    StepPackage(
        "ai",
        "skein-steps-ai",
        ("files", "model", "search"),
        optional=(("speech", ("transcribe", "speak")),),
    ),
)

CORE = "skein"
TOOLS = "skein-tools"


def repository_of(package: str) -> Repository:
    """The repository a package comes from: the core, the tools, or a package repository."""
    if package == CORE:
        return _repository("core")
    if package == TOOLS:
        return _repository("tools")
    if package.startswith("skein-drivers-"):
        return _repository("drivers")
    if package.startswith("skein-steps-"):
        return _repository("steps")
    raise KeyError(f"{package} is not a package of the catalog")


def _repository(key: str) -> Repository:
    return next(r for r in REPOSITORIES if r.key == key)


def bindings() -> tuple[str, ...]:
    """Every binding the catalog has a driver for, in the catalog's order."""
    return tuple(dict.fromkeys(d.binding for d in DRIVERS))


def providers(binding: str) -> tuple[str, ...]:
    return tuple(d.provider for d in DRIVERS if d.binding == binding)


def driver(binding: str, provider: str) -> Driver | None:
    return next((d for d in DRIVERS if d.binding == binding and d.provider == provider), None)


def default_driver(binding: str) -> Driver:
    return next(d for d in DRIVERS if d.binding == binding and d.default)


def step_package(key: str) -> StepPackage | None:
    return next((p for p in STEP_PACKAGES if p.key == key), None)


def known_pairs() -> str:
    """The known binding and provider pairs, for an error message."""
    return ", ".join(f"{d.binding} --use {d.provider}" for d in DRIVERS)
