"""Requirement strings and dependencies (T1.2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from skein_tools.requirements import is_dependency, parse, requirement

GH = "git+https://github.com/iRavenIO/"


@pytest.mark.parametrize(
    ("package", "extras", "expected"),
    [
        ("skein-core", (), f"skein-core @ {GH}Skein@main"),
        ("skein-tools", (), f"skein-tools @ {GH}skein-tools@main"),
        (
            "skein-drivers-files",
            (),
            f"skein-drivers-files @ {GH}skein-drivers@main#subdirectory=packages/files",
        ),
        (
            "skein-drivers-search",
            (),
            f"skein-drivers-search @ {GH}skein-drivers@main#subdirectory=packages/search",
        ),
        (
            "skein-drivers-model",
            ("anthropic",),
            f"skein-drivers-model[anthropic] @ {GH}skein-drivers@main#subdirectory=packages/model",
        ),
        (
            "skein-drivers-model",
            ("openai", "anthropic", "openai"),
            f"skein-drivers-model[anthropic,openai] @ {GH}skein-drivers@main"
            "#subdirectory=packages/model",
        ),
        (
            "skein-steps-data",
            (),
            f"skein-steps-data @ {GH}skein-steps@main#subdirectory=packages/data",
        ),
        ("skein-steps-ai", (), f"skein-steps-ai @ {GH}skein-steps@main#subdirectory=packages/ai"),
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
