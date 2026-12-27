"""Project files are edited, not rewritten."""

from __future__ import annotations

from pathlib import Path

import yaml

from skein_tools.project import (
    Changes,
    add_env_example,
    add_gitignore,
    bind_driver,
    bound,
    find_project,
    merge_yaml,
    set_yaml_key,
    use_steps,
)

TOML = """\
# The project.
[skein]
flows = "flows/"  # where flows live

[use]
steps = ["steps/"]  # our own steps first

# The model is a fake.
[drivers.model]
use = "fake:fixtures/model.yaml"
contract = "skein_drivers_model:Model"
"""


def write(tmp_path: Path, text: str = TOML) -> Path:
    path = tmp_path / "skein.toml"
    path.write_text(text)
    return path


def test_find_project(tmp_path: Path) -> None:
    write(tmp_path)
    deep = tmp_path / "a" / "b"
    deep.mkdir(parents=True)
    assert find_project(deep) == tmp_path.resolve()
    assert find_project(tmp_path) == tmp_path.resolve()
    lone = tmp_path.parent / f"{tmp_path.name}-lone"
    lone.mkdir()
    assert find_project(lone) is None  # no skein.toml above pytest's temporary folders


def test_bind_driver_replaces_a_fake_and_removes_the_contract(tmp_path: Path) -> None:
    path = write(tmp_path)
    changed, old = bind_driver(path, "model", "skein_drivers_model.anthropic:AnthropicModel")
    assert (changed, old) == (True, "fake:fixtures/model.yaml")
    text = path.read_text()
    assert "contract" not in text
    assert "# The model is a fake." in text and "# where flows live" in text
    assert bound(path) == {"model": "skein_drivers_model.anthropic:AnthropicModel"}
    again = bind_driver(path, "model", "skein_drivers_model.anthropic:AnthropicModel")
    assert again == (False, "skein_drivers_model.anthropic:AnthropicModel")
    assert path.read_text() == text


def test_bind_driver_adds_a_binding_and_a_contract(tmp_path: Path) -> None:
    path = write(tmp_path)
    bind_driver(path, "files", "skein_drivers_files:LocalFiles")
    bind_driver(path, "search", "fake:fixtures/search.yaml", "skein_drivers_search:Search")
    text = path.read_text()
    assert text.startswith(TOML)
    assert '[drivers.files]\nuse = "skein_drivers_files:LocalFiles"' in text
    assert 'contract = "skein_drivers_search:Search"' in text
    assert bind_driver(path, "files", "skein_drivers_files:LocalFiles")[0] is False
    assert list(bound(path)) == ["model", "files", "search"]


def test_bind_driver_in_a_file_without_drivers(tmp_path: Path) -> None:
    path = write(tmp_path, "[skein]\n")
    assert bind_driver(path, "files", "skein_drivers_files:LocalFiles") == (True, None)
    assert "[drivers.files]" in path.read_text()
    assert "[drivers]\n" not in path.read_text()


def test_use_steps_appends_once_and_keeps_comments(tmp_path: Path) -> None:
    path = write(tmp_path)
    assert use_steps(path, "skein-steps-ai") is True
    assert use_steps(path, "skein-steps-ai") is False
    text = path.read_text()
    assert 'steps = ["steps/", "skein-steps-ai"]  # our own steps first' in text


def test_use_steps_without_a_list_starts_from_the_cores_default(tmp_path: Path) -> None:
    path = write(tmp_path, "[skein]\n")
    use_steps(path, "skein-steps-data")
    assert 'steps = ["skein-steps-data"]' in path.read_text()
    (tmp_path / "steps").mkdir()
    path = write(tmp_path, "[skein]\n")
    use_steps(path, "skein-steps-data")
    assert 'steps = ["steps/", "skein-steps-data"]' in path.read_text()


def test_merge_yaml_keeps_comments_and_values(tmp_path: Path) -> None:
    path = tmp_path / "config/drivers/model.yaml"
    assert merge_yaml(path, {"model": None, "base_url": None}, {"model": "The model name."})
    assert path.read_text() == "# The model name.\nmodel:\nbase_url:\n"
    path.write_text("# chosen by hand\nmodel: claude-sonnet-5-5\nbase_url:\n")
    assert merge_yaml(path, {"model": "other", "timeout": 30}, {"timeout": "Seconds."}) is True
    text = path.read_text()
    assert text.startswith("# chosen by hand\nmodel: claude-sonnet-5-5\n")
    assert text.endswith("# Seconds.\ntimeout: 30\n")
    assert yaml.safe_load(text) == {"model": "claude-sonnet-5-5", "base_url": None, "timeout": 30}
    assert merge_yaml(path, {"model": "other", "timeout": 1}, {}) is False


def test_merge_yaml_into_a_file_of_comments_only(tmp_path: Path) -> None:
    path = tmp_path / "files.yaml"
    path.write_text("# Settings of drivers.files.\n")
    assert merge_yaml(path, {}, {}) is False
    assert merge_yaml(path, {"root": None}, {}) is True
    assert path.read_text() == "# Settings of drivers.files.\nroot:\n"


def test_add_env_example_never_twice_never_a_value(tmp_path: Path) -> None:
    path = tmp_path / ".env.example"
    path.write_text("# secrets\nOTHER=x")
    assert add_env_example(path, ["SKEIN_DRIVERS__MODEL__API_KEY"]) == [
        "SKEIN_DRIVERS__MODEL__API_KEY"
    ]
    assert add_env_example(path, ["SKEIN_DRIVERS__MODEL__API_KEY", "OTHER"]) == []
    assert path.read_text() == "# secrets\nOTHER=x\nSKEIN_DRIVERS__MODEL__API_KEY=\n"


def test_add_gitignore_adds_the_missing_lines_only(tmp_path: Path) -> None:
    path = tmp_path / ".gitignore"
    path.write_text("# mine\n.env\n")
    assert add_gitignore(path, [".env", ".runs/", "logs/"]) == [".runs/", "logs/"]
    assert add_gitignore(path, [".env", ".runs/", "logs/"]) == []
    assert path.read_text() == "# mine\n.env\n.runs/\nlogs/\n"


def test_changes_lists_files_and_commands(tmp_path: Path) -> None:
    changes = Changes(tmp_path)
    assert not changes
    changes.wrote(tmp_path / "skein.toml", existed=False)
    changes.wrote(tmp_path / ".gitignore", existed=True)
    changes.wrote(tmp_path / "same", existed=True, changed=False)
    changes.ran(["uv", "add", "skein"])
    assert changes.lines() == ["+ skein.toml", "~ .gitignore", "ran: uv add skein"]


def test_set_yaml_key_replaces_in_place_or_adds(tmp_path: Path) -> None:
    path = tmp_path / "model.yaml"
    path.write_text("# mine\nmodel:\nheaders:\n  a: 1\nmax_tokens: 10  # kept\n")
    assert set_yaml_key(path, "model", "m1") is True
    assert set_yaml_key(path, "headers", {"b": 2}) is True
    assert path.read_text() == "# mine\nmodel: m1\nheaders:\n  b: 2\nmax_tokens: 10  # kept\n"
    assert set_yaml_key(path, "model", "m1") is False
    assert set_yaml_key(path, "timeout_s", 5, "Seconds.") is True
    assert path.read_text().endswith("max_tokens: 10  # kept\n# Seconds.\ntimeout_s: 5\n")
    assert set_yaml_key(path, "model_name", "x") is True  # not confused with model
    assert yaml.safe_load(path.read_text())["model"] == "m1"


def test_a_command_in_the_list_can_be_copied_into_a_shell(tmp_path: Path) -> None:
    changes = Changes(tmp_path)
    changes.ran(["uv", "add", "skein-core>=1", "skein-drivers-model[openai]"])
    assert changes.lines() == ["ran: uv add 'skein-core>=1' 'skein-drivers-model[openai]'"]
