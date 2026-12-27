"""Requirement strings and dependencies."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from skein_tools.catalog import VERSIONS
from skein_tools.requirements import is_dependency, parse, requirement, to_names

ROOT = Path(__file__).resolve().parents[1]
CORE = f"skein-core>={VERSIONS['skein-core']}"
TOOLS = f"skein-tools>={VERSIONS['skein-tools']}"


@pytest.mark.parametrize(
    ("package", "extras", "expected"),
    [
        ("skein-core", (), CORE),
        ("skein-tools", (), TOOLS),
        ("skein-drivers-files", (), "skein-drivers-files"),
        ("skein-drivers-search", (), "skein-drivers-search"),
        ("skein-drivers-model", ("anthropic",), "skein-drivers-model[anthropic]"),
        (
            "skein-drivers-model",
            ("openai", "anthropic", "openai"),
            "skein-drivers-model[anthropic,openai]",
        ),
        ("skein-steps-data", (), "skein-steps-data"),
        ("skein-steps-ai", (), "skein-steps-ai"),
    ],
)
def test_requirement(package: str, extras: tuple[str, ...], expected: str) -> None:
    assert requirement(package, extras) == expected


def test_a_package_outside_the_catalog_has_no_requirement() -> None:
    with pytest.raises(KeyError):
        requirement("requests")


PYPROJECT = """\
[project]
name = "demo"
dependencies = [
    "skein-core @ git+https://github.com/iRavenIO/Skein@main",
    "Skein_Drivers.Model[openai, anthropic] @ git+https://github.com/iRavenIO/skein-drivers@main#subdirectory=packages/model",
]

[dependency-groups]
dev = ["skein-tools @ git+https://github.com/iRavenIO/skein-tools@main"]
"""


def test_is_dependency(tmp_path: Path) -> None:
    path = tmp_path / "pyproject.toml"
    path.write_text(PYPROJECT)
    assert is_dependency(path, "skein-core")
    assert is_dependency(path, "skein-drivers-model")
    assert is_dependency(path, "skein-drivers-model", ["anthropic"])
    assert is_dependency(path, "skein-drivers-model", ["openai", "anthropic"])
    assert not is_dependency(path, "skein-drivers-model", ["minimax"])
    assert is_dependency(path, "skein-tools")
    assert not is_dependency(path, "skein-steps-ai")
    assert not is_dependency(tmp_path / "missing.toml", "skein-core")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("skein-steps-ai", ("skein-steps-ai", frozenset())),
        ("Skein_Steps.AI[x, y] >= 1.0", ("skein-steps-ai", frozenset({"x", "y"}))),
        ("a @ git+https://github.com/o/r@main", ("a", frozenset())),
        ("a!=2; python_version > '3.11'", ("a", frozenset())),
        ("a!", None),
        ("a @", None),
        ("a b", None),
        ("", None),
    ],
)
def test_parse(text: str, expected: object) -> None:
    assert parse(text) == expected


GH = "git+https://github.com/iRavenIO/"


def test_the_core_floor_is_that_of_this_package() -> None:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert f"{CORE},<2" in data["project"]["dependencies"]


def test_git_addresses_in_the_requirements_become_names() -> None:
    moved = to_names(f"""\
[project]
name = "demo"
dependencies = [
  "requests>=2",  # ours
  "skein-core @ {GH}Skein@main",
  "skein_drivers.model[openai] @ {GH}skein-drivers.git@main#subdirectory=packages/model",
  "skein-steps-data @ {GH}skein-steps#subdirectory=packages/data ; python_version >= '3.11'",
  "skein-steps-ai @ git+https://github.com/someone/fork@main",
]

[dependency-groups]
dev = ["skein-tools @ {GH}skein-tools@main", "pytest"]
""")
    assert moved.text is not None
    data = tomllib.loads(moved.text)
    assert data["project"]["dependencies"] == [
        "requests>=2",
        CORE,
        "skein_drivers.model[openai]",
        "skein-steps-data; python_version >= '3.11'",
        "skein-steps-ai @ git+https://github.com/someone/fork@main",
    ]
    assert data["dependency-groups"]["dev"] == [TOOLS, "pytest"]
    assert "# ours" in moved.text
    assert moved.moved == ("skein-core", "skein-drivers-model", "skein-steps-data", "skein-tools")
    assert moved.pinned == ()


def test_sources_that_uv_add_wrote_are_removed() -> None:
    url = "https://github.com/iRavenIO/"
    moved = to_names(f"""\
[project]
name = "demo"
dependencies = ["skein-core", "skein-drivers-files", "other"]

[tool.uv.sources]
skein-core = {{ git = "{url}Skein", rev = "main" }}
skein-drivers-files = {{ git = "{url}skein-drivers", subdirectory = "packages/files" }}
""")
    assert moved.text is not None
    data = tomllib.loads(moved.text)
    assert data["project"]["dependencies"] == [CORE, "skein-drivers-files", "other"]
    assert "sources" not in data.get("tool", {}).get("uv", {})


def test_a_tag_or_a_commit_is_kept() -> None:
    text = f"""\
[project]
name = "demo"
dependencies = ["skein-core @ {GH}Skein@0.10.0", "skein-tools"]

[tool.uv.sources]
skein-tools = {{ git = "https://github.com/iRavenIO/skein-tools", tag = "0.7.0" }}
"""
    moved = to_names(text)
    assert moved.text is None
    assert moved.pinned == ("skein-tools", "skein-core")


def test_the_old_name_of_the_core_becomes_the_new_one() -> None:
    """`skein` on PyPI is another project, so no form of the old name may stay."""
    moved = to_names(f"""\
[project]
name = "demo"
dependencies = ["skein[x] @ {GH}Skein@main", "skein-tools @ {GH}skein-tools@main"]
""")
    assert moved.text is not None and moved.moved == ("skein-core", "skein-tools")
    listed = tomllib.loads(moved.text)["project"]["dependencies"]
    assert listed == [CORE.replace(">", "[x]>", 1), TOOLS]


def test_the_old_name_of_the_core_in_the_sources() -> None:
    moved = to_names("""\
[project]
name = "demo"
dependencies = ["skein"]
optional-dependencies = {a = ["skein>=0.10,<2"], b = ["skein-other"]}

[tool.uv.sources]
skein = { git = "https://github.com/iRavenIO/Skein", branch = "main" }
""")
    assert moved.text is not None and moved.moved == ("skein-core",)
    data = tomllib.loads(moved.text)
    assert data["project"]["dependencies"] == [CORE]
    found = data["project"]["optional-dependencies"]
    assert found == {"a": ["skein-core>=0.10,<2"], "b": ["skein-other"]}
    assert to_names('[project]\ndependencies = ["skein"]\n').text is None  # not ours
