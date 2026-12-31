"""Tests for the `scitex-agentic-journal skills {list,get,install}` CLI group.

Audit §1a requires the package to ship a `skills` Click sub-group;
this file exercises every public path against the real bundled
`_skills/scitex-agentic-journal/` tree via Click's `CliRunner`.

No-mocks rule: `CliRunner` is the canonical Click way of driving a
command from inside the test process — it isolates streams and exit
codes without monkey-patching anything. The `install` test writes
to a real `tmp_path` directory, never a fake filesystem.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from scitex_agentic_journal._cli import main as cli_main

# ---------------------------------------------------------------------------
# `skills list`
# ---------------------------------------------------------------------------


def test_ticket_guide_previews_hub_actions_and_keeps_previous_review():
    # Arrange
    runner = CliRunner()
    prefix = "scitex-agentic-journal tickets "
    # Act
    guide = runner.invoke(cli_main, ["skills", "get", "05_tickets"])
    commands = [
        line.removeprefix(prefix).split()
        for line in guide.stdout.splitlines()
        if line.startswith(prefix)
    ]
    previews = [args for args in commands if "--key-file" in args]
    rounds = [args[1:] for args in commands if args[0] == "prepare-round"]
    # Assert
    assert (
        guide.exit_code == 0
        and {args[0] for args in previews}
        == {"open-findings", "post-answers", "post-verdicts", "export"}
        and all("--dry-run" in args and "--yes" not in args for args in previews)
        and "still contacts the Hub" in guide.stdout
        and rounds == [["previous-review.json", "verdicts.json", "next-review.json"]]
    ), guide.output


def test_skills_list_exits_zero_when_bundle_present() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "list"])
    # Assert
    assert result.exit_code == 0, result.output


def test_skills_list_includes_skill_md_index_leaf() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "list"])
    # Assert
    assert "SKILL.md" in result.output


def test_skills_list_includes_canonical_installation_leaf() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "list"])
    # Assert
    assert "01_installation.md" in result.output


def test_skills_list_json_returns_object_with_skills_key() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "list", "--json"])
    # Assert
    assert "skills" in json.loads(result.output)


def test_skills_list_json_payload_is_sorted_lexicographically() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "list", "--json"])
    # Assert
    skills = json.loads(result.output)["skills"]
    assert skills == sorted(skills)


# ---------------------------------------------------------------------------
# `skills get`
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("command", [["skills"], ["skills", "get"]])
def test_skills_help_lookup_examples(command: list[str]) -> None:
    # Arrange
    runner = CliRunner()
    help_text = runner.invoke(cli_main, [*command, "--help"]).stdout
    prefix = "$ scitex-agentic-journal skills get "
    examples = [
        line.strip().removeprefix(prefix).split()
        for line in help_text.splitlines()
        if line.strip().startswith(prefix)
    ]
    # Act
    results = [runner.invoke(cli_main, ["skills", "get", *args]) for args in examples]
    # Assert
    assert results and all(result.exit_code == 0 for result in results), help_text


def test_skills_get_emits_skill_md_content_for_bare_skill_alias() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "get", "SKILL"])
    # Assert
    assert "scitex-agentic-journal Skill" in result.output


def test_skills_get_accepts_md_suffix_without_double_suffix() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "get", "SKILL.md"])
    # Assert
    assert result.exit_code == 0


def test_skills_get_emits_named_leaf_content() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "get", "01_installation"])
    # Assert
    assert "# Installation" in result.output


def test_skills_get_json_envelope_includes_content_field() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "get", "01_installation", "--json"])
    # Assert
    assert "content" in json.loads(result.output)


@pytest.mark.parametrize(
    ("args", "code", "hint"),
    [
        (["get", "does-not-exist"], 1, "available:"),
        (["get"], 2, "NAME"),
        (["list", "extra"], 2, "extra"),
    ],
)
def test_skills_json_errors(args: list[str], code: int, hint: str) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", *args, "--json"])
    payload = json.loads(result.stdout)
    # Assert
    assert (
        payload["ok"] is False
        and payload["exit_code"] == result.exit_code == code
        and hint in payload["error"]
    )


def test_skills_get_unknown_name_exits_nonzero_with_hint() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "get", "does-not-exist"])
    # Assert
    assert result.exit_code != 0


def test_skills_get_unknown_name_lists_available_leaves_in_hint() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "get", "does-not-exist"])
    # Assert
    assert "available:" in result.output


# ---------------------------------------------------------------------------
# `skills install`
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("flags", [[], ["--dry-run"], ["--force"]])
def test_skills_install_rejects_file_in_destination_env(tmp_path: Path, flags):
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "notes.txt"
    dest.write_text("keep", encoding="utf-8")
    setting = "SCITEX_AGENTIC_JOURNAL_SKILLS_DEST"
    # Act
    result = runner.invoke(
        cli_main, ["skills", "install", *flags], env={setting: str(dest)}
    )
    # Assert
    assert (
        result.exit_code == 2
        and setting in result.output
        and "directory" in result.output.lower()
        and dest.read_text(encoding="utf-8") == "keep"
    )


@pytest.mark.parametrize("flags", [[], ["--dry-run"], ["--force"]])
@pytest.mark.parametrize("source", ["--dest", "SCITEX_AGENTIC_JOURNAL_SKILLS_DEST"])
def test_skills_install_rejects_file_above_destination(tmp_path: Path, flags, source):
    # Arrange
    runner = CliRunner()
    parent = tmp_path / "notes.txt"
    parent.write_text("keep", encoding="utf-8")
    dest = str(parent / "new" / "skills")
    args = ["skills", "install", *flags]
    options = ["--dest", dest] if source == "--dest" else []
    env = {} if options else {source: dest}
    # Act
    result = runner.invoke(cli_main, args + options, env=env)
    # Assert
    assert (
        result.exit_code == 2
        and source in result.output
        and f"{parent} is not a directory" in result.output
        and parent.read_text(encoding="utf-8") == "keep"
    )


def test_skills_preview_checks_default_destination_parent(tmp_path: Path):
    # Arrange
    runner = CliRunner()
    parent = tmp_path / ".claude"
    parent.write_text("keep", encoding="utf-8")
    env = {
        "HOME": str(tmp_path),
        "USERPROFILE": str(tmp_path),
        "SCITEX_AGENTIC_JOURNAL_SKILLS_DEST": "",
    }
    # Act
    result = runner.invoke(cli_main, ["skills", "install", "--dry-run"], env=env)
    # Assert
    assert result.exit_code == 2 and f"{parent} is not a directory" in result.output


def test_skills_install_creates_missing_parents(tmp_path: Path):
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "new" / "skills"
    # Act
    result = runner.invoke(cli_main, ["skills", "install", "--dest", str(dest)])
    # Assert
    assert result.exit_code == 0 and (dest / "SKILL.md").is_file()


@pytest.mark.parametrize("flags", [[], ["--force"], ["--dry-run"]])
def test_skills_install_rejects_empty_destination(tmp_path: Path, process, flags):
    # Arrange
    process.chdir(tmp_path)
    runner = CliRunner()
    args = ["skills", "install", "--dest", "", *flags, "--json"]
    # Act
    result = runner.invoke(cli_main, args)
    error = json.loads(result.stdout)
    # Assert
    assert (
        result.exit_code == error["exit_code"] == 2
        and error["ok"] is False
        and "--dest" in error["error"]
        and "empty" in error["error"]
        and not any(tmp_path.iterdir())
    ), result.output


@pytest.mark.parametrize(
    ("value", "relative"),
    [("~/journal skills", "user/journal skills"), ("./~/skills", "work/~/skills")],
)
def test_skills_preview_tilde_matches_environment(tmp_path, process, value, relative):
    # Arrange
    work = tmp_path / "work"
    work.mkdir()
    process.chdir(work)
    runner = CliRunner()
    env = {
        "HOME": str(tmp_path / "user"),
        "USERPROFILE": str(tmp_path / "user"),
        "SCITEX_AGENTIC_JOURNAL_SKILLS_DEST": value,
    }
    args = ["skills", "install", "--dry-run", "--json"]
    expected = (tmp_path / relative).resolve()
    # Act
    configured = runner.invoke(cli_main, args, env=env)
    explicit = runner.invoke(
        cli_main,
        [*args, "--dest", value],
        env={**env, "SCITEX_AGENTIC_JOURNAL_SKILLS_DEST": None},
    )
    # Assert
    assert (
        configured.exit_code == explicit.exit_code == 0
        and json.loads(configured.stdout)["destination"] == str(expected)
        and json.loads(explicit.stdout)["destination"] == str(expected)
        and not expected.exists()
    )


def test_skills_preview_accepts_explicit_dot(tmp_path: Path, process):
    # Arrange
    process.chdir(tmp_path)
    runner = CliRunner()
    args = ["skills", "install", "--dest", ".", "--dry-run", "--json"]
    # Act
    result = runner.invoke(cli_main, args)
    # Assert
    assert (
        result.exit_code == 0
        and json.loads(result.stdout)["destination"] == str(tmp_path.resolve())
        and not any(tmp_path.iterdir())
    ), result.output


def test_explicit_destination_overrides_invalid_env(tmp_path: Path) -> None:
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "skills"
    env = {"SCITEX_AGENTIC_JOURNAL_SKILLS_DEST": __file__}
    # Act
    result = runner.invoke(
        cli_main, ["skills", "install", "--dry-run", "--dest", str(dest)], env=env
    )
    # Assert
    assert result.exit_code == 0 and f"would create: {dest}" in result.stdout


@pytest.fixture(
    params=[["--json", "skills", "install"], ["skills", "install", "--json"]]
)
def install_json(request, tmp_path):
    return [*request.param, "--dest", str(tmp_path / "skills")]


def test_install_json_preview_matches_copy(tmp_path: Path, install_json):
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "skills"
    # Act
    preview = runner.invoke(cli_main, [*install_json, "--dry-run"])
    untouched = not dest.exists()
    copied = runner.invoke(cli_main, install_json)
    # Assert
    plan = json.loads(preview.stdout)
    report = json.loads(copied.stdout)
    assert (
        preview.exit_code == copied.exit_code == 0
        and untouched
        and plan["dry_run"] is True
        and report == {**plan, "dry_run": False}
        and report["destination"] == str(dest)
        and "SKILL.md" in report["files"]
        and report["files"] == sorted(p.name for p in dest.iterdir())
    )


@pytest.mark.parametrize(
    "flags,needed", [([], True), (["--yes"], False), (["--force"], False)]
)
def test_preview_confirmation_json(tmp_path: Path, install_json, flags, needed):
    # Arrange
    dest = tmp_path / "skills"
    dest.mkdir()
    original = dest / "SKILL.md"
    original.write_text("existing")
    # Act
    result = CliRunner().invoke(cli_main, [*install_json, "--dry-run", *flags])
    # Assert
    assert (
        result.exit_code == 0
        and json.loads(result.stdout)["requires_confirmation"] is needed
        and list(dest.iterdir()) == [original]
        and original.read_text() == "existing"
    )


def test_preview_confirmation_text(tmp_path: Path):
    # Arrange
    dest = tmp_path / "skills"
    dest.mkdir()
    original = dest / "notes"
    original.touch()
    # Act
    result = CliRunner().invoke(
        cli_main, ["skills", "install", "--dry-run", "--dest", str(dest)]
    )
    # Assert
    assert (
        result.exit_code == 0
        and "--yes" in result.stdout
        and "--force" in result.stdout
        and "would create:" not in result.stdout
        and list(dest.iterdir()) == [original]
    )


def test_install_json_destination_conflict(tmp_path: Path, install_json):
    # Arrange
    runner = CliRunner()
    conflict = tmp_path / "skills" / "SKILL.md"
    conflict.mkdir(parents=True)
    # Act
    result = runner.invoke(cli_main, [*install_json, "--force"])
    # Assert
    report = json.loads(result.stdout)
    assert (
        report["ok"] is False
        and report["exit_code"] == result.exit_code == 1
        and str(conflict) in report["error"]
        and list(conflict.parent.iterdir()) == [conflict]
    )


def test_skills_install_dry_run_does_not_create_destination_directory(
    tmp_path: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "claude-skills"
    # Act
    runner.invoke(cli_main, ["skills", "install", "--dest", str(dest), "--dry-run"])
    # Assert
    assert not dest.exists()


def test_skills_install_dry_run_emits_would_copy_lines(tmp_path: Path) -> None:
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "claude-skills"
    # Act
    result = runner.invoke(
        cli_main, ["skills", "install", "--dest", str(dest), "--dry-run"]
    )
    # Assert
    assert "would copy:" in result.output


def test_skills_install_writes_skill_md_to_destination(tmp_path: Path) -> None:
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "claude-skills"
    # Act
    runner.invoke(cli_main, ["skills", "install", "--dest", str(dest)])
    # Assert
    assert (dest / "SKILL.md").is_file()


def test_skills_install_writes_canonical_installation_leaf_to_destination(
    tmp_path: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "claude-skills"
    # Act
    runner.invoke(cli_main, ["skills", "install", "--dest", str(dest)])
    # Assert
    assert (dest / "01_installation.md").is_file()


@pytest.mark.parametrize("flags", [[], ["--dry-run"], ["--force"], ["--yes"]])
def test_skills_install_checks_all_names_before_copying(tmp_path: Path, flags):
    # Arrange
    runner = CliRunner()
    earlier = tmp_path / "01_installation.md"
    earlier.write_text("keep", encoding="utf-8")
    conflict = tmp_path / "SKILL.md"
    conflict.mkdir()
    args = ["skills", "install", "--dest", str(tmp_path), *flags]
    # Act
    result = runner.invoke(cli_main, args)
    # Assert
    assert (
        result.exit_code == 1
        and str(conflict) in result.output
        and "directory" in result.output
        and "would copy" not in result.output
        and earlier.read_text(encoding="utf-8") == "keep"
        and set(tmp_path.iterdir()) == {earlier, conflict}
    )


def test_reference_custom_install_stays_in_working_directory(tmp_path: Path):
    # Arrange
    runner = CliRunner()
    guide = runner.invoke(cli_main, ["skills", "get", "04_cli-reference"])
    prefix = "scitex-agentic-journal skills install --dest "
    example = next(
        line
        for line in guide.stdout.splitlines()
        if line.startswith(prefix) and "--dry-run" not in line
    )
    args = example.partition("#")[0].split()[1:]
    index = args.index("--dest") + 1
    args[index] = str(tmp_path / args[index])
    # Act
    result = runner.invoke(cli_main, [*args, "--dry-run", "--json"])
    # Assert
    dest = Path(json.loads(result.stdout)["destination"])
    assert result.exit_code == 0 and dest.parent == tmp_path and not dest.exists(), dest


def test_skills_install_into_non_empty_destination_without_force_exits_nonzero(
    tmp_path: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "claude-skills"
    dest.mkdir()
    (dest / "preexisting.md").write_text("hi", encoding="utf-8")
    # Act
    result = runner.invoke(cli_main, ["skills", "install", "--dest", str(dest)])
    # Assert
    assert result.exit_code != 0


def test_skills_install_into_non_empty_destination_with_force_succeeds(
    tmp_path: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "claude-skills"
    dest.mkdir()
    (dest / "preexisting.md").write_text("hi", encoding="utf-8")
    # Act
    result = runner.invoke(
        cli_main, ["skills", "install", "--dest", str(dest), "--force"]
    )
    # Assert
    assert result.exit_code == 0


def test_skills_install_with_force_preserves_unrelated_files_in_destination(
    tmp_path: Path,
) -> None:
    """`--force` overwrites bundle leaves but does not touch unrelated
    files the operator may have placed alongside.
    """
    # Arrange
    runner = CliRunner()
    dest = tmp_path / "claude-skills"
    dest.mkdir()
    (dest / "notes.md").write_text("operator notes", encoding="utf-8")
    # Act
    runner.invoke(cli_main, ["skills", "install", "--dest", str(dest), "--force"])
    # Assert
    assert (dest / "notes.md").read_text(encoding="utf-8") == "operator notes"
