"""Check discovery through the public Click entry point."""

import json
import re
import subprocess
import sys
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from scitex_agentic_journal._cli import _attach_completion_fallback, main

try:
    import tomllib
except ImportError:  # Python 3.10
    import tomli as tomllib


def test_readme_ecosystem_tracks_admission_executor_choices():
    # Arrange
    readme = Path(__file__).resolve().parents[2] / "README.md"
    evaluate = main.commands["admission"].commands["evaluate"]
    executor = next(param for param in evaluate.params if param.name == "executor")
    # Act
    section = readme.read_text(encoding="utf-8").split("## SciTeX Ecosystem", 1)[1]
    section = section.split("## Part of SciTeX", 1)[0]
    # Assert
    assert (
        f"default is `--executor {executor.default}`" in section
        and all(f"`--executor {name}`" in section for name in executor.type.choices)
    )


def test_readme_distinguishes_filed_reports_from_legacy_review_records():
    # Arrange
    readme = Path(__file__).resolve().parents[2] / "README.md"
    # Act
    architecture = readme.read_text(encoding="utf-8").split("## Architecture", 1)[1]
    diagram = architecture.split("```mermaid", 1)[1].split("```", 1)[0]
    edges = re.sub(r'\["[^"]*"\]', "", diagram)
    # Assert
    assert (
        "reviews ingest" in diagram
        and "reviews list" in diagram
        and "placeholder" in diagram
        and "review --> decide" not in edges
        and "live_record --> decide" in edges
    )


def test_readme_shows_review_channel_and_local_lookup():
    # Arrange
    readme = Path(__file__).resolve().parents[2] / "README.md"
    ingest = main.commands["reviews"].commands["ingest"]
    channel = next(param for param in ingest.params if param.name == "channel")
    # Act
    section = readme.read_text(encoding="utf-8").split("## Quick Start", 1)[1]
    section = section.split("### Look up a local review badge", 1)[0]
    filed, listed = [
        line.split()[2:]
        for line in section.splitlines()
        if line.startswith("scitex-agentic-journal reviews ")
    ]
    # Assert
    assert (
        filed[0] == "ingest"
        and filed[2:] == ["report.json", "source.json", "--channel", "self-declared"]
        and filed[-1] in channel.type.choices
        and listed == ["list", filed[1]]
        and f"`{channel.default}`" in section
        and "`attestation.channel`" in section
        and "`source.identity`" in section
    )


def test_readme_saves_previewed_preprint_before_ingesting_a_review():
    # Arrange
    readme = Path(__file__).resolve().parents[2] / "README.md"
    # Act
    commands = [
        line.split()[1:]
        for line in readme.read_text(encoding="utf-8").splitlines()
        if line.startswith("scitex-agentic-journal ")
    ]
    preview, save, ingest = [
        args
        for args in commands
        if args[:2] in (["preprint", "create"], ["reviews", "ingest"])
    ]
    # Assert
    create = ["preprint", "create", preview[2], preview[3]]
    assert (preview, save, ingest[:3]) == (
        [*create, "--dry-run", "--json"],
        [*create, "--yes"],
        ["reviews", "ingest", preview[2]],
    )


@pytest.mark.parametrize(
    "args",
    [
        ["list-python-apis", "--json", "extra"],
        ["--json", "list-python-apis", "extra"],
        ["mcp", "list-tools", "extra", "--json"],
        ["--json", "mcp", "list-tools", "extra"],
    ],
)
def test_discovery_json_usage_error(args):
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, args)
    # Assert
    data = json.loads(result.stdout)
    assert (
        result.exit_code == data["exit_code"] == 2
        and data["ok"] is False
        and "extra" in data["error"]
    )


def test_root_json_reaches_a_nested_command():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["--json", "skills", "list"])
    # Assert
    assert "SKILL.md" in json.loads(result.stdout)["skills"]


@pytest.mark.parametrize("path", [[], ["bundle"], ["skills"], ["mcp"]])
def test_unknown_command_with_root_json(path):
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["--json", *path, "unknown-action"])
    # Assert
    data = json.loads(result.stdout)
    assert (
        data["ok"] is False
        and data["exit_code"] == result.exit_code == 2
        and "unknown-action" in data["error"]
    )


@pytest.mark.parametrize("args", [["unknown-action"], ["skills", "unknown-action"]])
def test_unknown_command_without_json_keeps_plain_error(args):
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, args)
    # Assert
    assert result.exit_code == 2 and "No such command" in result.output


def test_unknown_option_with_root_json():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["--json", "--unknown-option"])
    # Assert
    data = json.loads(result.stdout)
    assert (
        data["ok"] is False
        and data["exit_code"] == result.exit_code == 2
        and "--unknown-option" in data["error"]
    )


def test_literal_json_after_separator_keeps_plain_error():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["--", "--json"])
    # Assert
    assert result.exit_code == 2 and "Usage:" in result.output


def test_json_discovery_distinguishes_supported_commands():
    # Arrange
    runner = CliRunner()
    tree = json.loads(runner.invoke(main, ["--json"]).stdout)
    commands = {cmd["name"]: cmd for cmd in tree["subcommands"]}
    listing = next(
        cmd for cmd in commands["skills"]["subcommands"] if cmd["name"] == "list"
    )
    # Act
    leading = runner.invoke(main, ["--json", "skills", "list"])
    trailing = runner.invoke(main, ["skills", "list", "--json"])
    # Assert
    assert (
        any("--json" in p["opts"] for p in listing["params"])
        and all("--json" not in p["opts"] for p in commands["submit"]["params"])
        and leading.exit_code == trailing.exit_code == 0
        and json.loads(leading.stdout) == json.loads(trailing.stdout)
        and "SKILL.md" in json.loads(leading.stdout)["skills"]
    )


def test_skills_without_subcommand_matches_root_json_help():
    # Arrange
    runner = CliRunner()
    root = json.loads(runner.invoke(main, ["--json"]).stdout)
    skills = next(cmd for cmd in root["subcommands"] if cmd["name"] == "skills")
    # Act
    result = runner.invoke(main, ["--json", "skills"])
    # Assert
    assert result.exit_code == 0 and json.loads(result.stdout) == skills


def test_skills_without_subcommand_keeps_plain_help():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["skills"])
    # Assert
    assert result.exit_code == 0 and "Usage:" in result.stdout


def test_json_help_includes_inherited_short_flag_in_fresh_process():
    # Arrange
    command = [sys.executable, "-m", "scitex_agentic_journal", "--json"]
    # Act
    result = subprocess.run(command, capture_output=True, check=True, timeout=10)
    # Assert
    groups = json.loads(result.stdout)["subcommands"]
    skills = next(cmd for cmd in groups if cmd["name"] == "skills")
    help_flag = next(p for p in skills["params"] if "--help" in p["opts"])
    assert "-h" in help_flag["opts"]


def test_recursive_help_matches_direct_nested_help():
    # Arrange
    command = [sys.executable, "-m", "scitex_agentic_journal"]
    # Act
    recursive = subprocess.run(
        [*command, "--help-recursive"], capture_output=True, check=True, timeout=10
    )
    direct = subprocess.run(
        [*command, "skills", "get", "--help"],
        capture_output=True,
        check=True,
        timeout=10,
    )
    # Assert
    assert direct.stdout and direct.stdout in recursive.stdout


@pytest.mark.parametrize(
    "args",
    [
        ["--json", "--help-recursive"],
        ["--help-recursive", "--json"],
        ["--json", "--help-recursive", "skills", "get", "missing"],
    ],
)
def test_recursive_json_returns_the_whole_command_tree(args):
    # Arrange
    runner = CliRunner()
    expected = json.loads(runner.invoke(main, ["--json"]).stdout)
    # Act
    result = runner.invoke(main, args)
    # Assert
    assert result.exit_code == 0 and json.loads(result.stdout) == expected


@pytest.mark.parametrize("path", [("publish",), ("skills", "install")])
def test_json_help_lists_both_dry_run_flags(path):
    # Arrange
    runner = CliRunner()
    # Act
    command = json.loads(runner.invoke(main, ["--json"]).stdout)
    for name in path:
        command = next(c for c in command["subcommands"] if c["name"] == name)
    # Assert
    flag = next(p for p in command["params"] if "--dry-run" in p["opts"])
    assert (flag["opts"], flag["secondary_opts"]) == (["--dry-run"], ["--no-dry-run"])


@pytest.mark.parametrize(
    "page,requirement",
    [
        ("SKILL", "scitex-agentic-journal[mcp]"),
        ("01_installation", "scitex-agentic-journal[mcp]"),
        ("31_mcp-and-agents", "scitex-agentic-journal[mcp]"),
        ("01_installation", "scitex-agentic-journal[dev]"),
        ("01_installation", "scitex-agentic-journal[all]"),
        ("01_installation", ".[dev]"),
    ],
)
def test_install_examples_quote_extras(page, requirement):
    # Arrange
    runner = CliRunner()
    # Act
    guide = runner.invoke(main, ["skills", "get", page])
    # Assert
    examples = [
        line
        for line in guide.stdout.splitlines()
        if "pip install" in line and requirement in line
    ]
    assert examples and all(
        f"'{requirement}'" in line or f'"{requirement}"' in line for line in examples
    )


def test_mcp_help_points_to_a_local_lookup_example():
    # Arrange
    runner = CliRunner()
    lookup = ["skills", "get", "31_mcp-and-agents"]
    # Act
    help_result = runner.invoke(main, ["mcp", "list-tools", "--help"])
    guide = runner.invoke(main, lookup)
    # Assert
    text = " ".join(help_result.stdout.split())
    assert (
        help_result.exit_code == guide.exit_code == 0
        and " ".join(lookup) in text
        and "input schemas" in text
        and "does not read submissions" in text
        and 'client.call_tool("aj_get_submission"' in guide.stdout
    ), help_result.output


def test_examples_distinguish_clew_results_from_a_saved_submission():
    # Arrange
    from scitex_agentic_journal._submit._persist import GATE1_RECORD_FILENAME

    examples = Path(__file__).resolve().parents[2] / "examples" / "README.md"
    # Act
    text = examples.read_text(encoding="utf-8")
    clew, submit = text.split("## Submit a legacy bundle", 1)
    clew = clew.split("## Gate-1 Clew-DAG verification", 1)[1]
    # Assert
    assert (
        "GATE-1 PASS" not in clew
        and "result.green_claims" in clew
        and "result.red_claims" in clew
        and "submit ./paper/" in submit
        and "GATE-1 PASS" in submit
        and f"submissions/<submission-id>/{GATE1_RECORD_FILENAME}" in submit
        and "Could not confirm submission storage" in submit
        and "before retrying" in submit
        and "12_gate1-checks.md#finding-the-saved-record" in submit
    )


def test_root_help_explains_journal_storage():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["--help"])
    text = " ".join(result.stdout.split())
    # Assert
    assert (
        result.exit_code == 0
        and "SCITEX_AGENTIC_JOURNAL_HOME" in text
        and "~/.scitex/agentic-journal" in text
        and "does not load config.yaml" in text
        and "Configuration is read from" not in text
    ), result.output


def test_package_summary_matches_python_and_cli_help():
    # Arrange
    import scitex_agentic_journal as journal

    metadata = Path(__file__).resolve().parents[2] / "pyproject.toml"
    project = tomllib.loads(metadata.read_text(encoding="utf-8"))["project"]
    # Act
    help_result = CliRunner().invoke(main, ["--help"])
    text = " ".join(help_result.stdout.split())
    summary = project["description"]
    # Assert
    assert (
        help_result.exit_code == 0
        and summary in journal.__doc__
        and summary in text
        and "existing review reports" in summary
        and "reviews ingest" in text
        and "admission evaluate" in text
    ), help_result.output


def test_readme_offers_base_install_before_quick_start():
    # Arrange
    root = Path(__file__).resolve().parents[2]
    metadata = root / "pyproject.toml"
    project = tomllib.loads(metadata.read_text(encoding="utf-8"))["project"]
    # Act
    readme = (root / "README.md").read_text(encoding="utf-8")
    intro, heading, _ = readme.partition("## Quick Start")
    # Assert
    assert (
        heading
        and f"python -m pip install {project['name']}" in intro.splitlines()
        and project["requires-python"] in intro
    )


def test_installation_guide_matches_mcp_extra():
    # Arrange
    metadata = Path(__file__).resolve().parents[2] / "pyproject.toml"
    project = tomllib.loads(metadata.read_text(encoding="utf-8"))["project"]
    requirements = project["optional-dependencies"]["mcp"]
    fastmcp = next(req for req in requirements if req.startswith("fastmcp"))
    # Act
    guide = CliRunner().invoke(main, ["skills", "get", "01_installation"])
    # Assert
    assert (
        guide.exit_code == 0
        and project["requires-python"] in guide.stdout
        and fastmcp in guide.stdout
        and "aj_get_submission" in guide.stdout
    )


def test_api_help_describes_sorted_json_names():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["list-python-apis", "--help"])
    # Assert
    text = " ".join(result.stdout.split())
    assert (
        result.exit_code == 0
        and "sorted module:name entries" in text
        and "the apis array" in text
    )


def test_api_listing_omits_unused_sys_import():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["list-python-apis", "--json"])
    # Assert
    names = json.loads(result.stdout)["apis"]
    assert (
        names == sorted(names)
        and "scitex_agentic_journal:get_submission" in names
        and "scitex_agentic_journal._cli:main" in names
        and "scitex_agentic_journal._cli:sys" not in names
    )


def test_completion_guide_previews_installation_without_writing():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["skills", "get", "04_cli-reference"])
    section = result.stdout.split("## Shell completion")[1].split("## Exit codes")[0]
    # Assert
    commands = [
        line.split()
        for line in section.splitlines()
        if line.startswith("scitex-agentic-journal install-shell-completion ")
    ]
    assert (
        commands
        and all("--dry-run" in command for command in commands)
        and "exit code 1" in section
        and "scitex-dev" in section
    )


@pytest.fixture
def completion_group():
    group = click.Group("journal")
    _attach_completion_fallback(group)
    return group


@pytest.mark.parametrize(
    "command", ["print-shell-completion", "install-shell-completion"]
)
@pytest.mark.parametrize(
    "args,shell",
    [([], "bash"), (["--shell", "fish"], "fish"), (["zsh"], "zsh")],
)
def test_unavailable_completion_reports_failure(
    completion_group, command, args, shell, split_runner
):
    # Arrange
    argv = [command, *args]
    # Act
    result = split_runner.invoke(completion_group, argv)
    # Assert
    assert (
        result.exit_code == 1
        and not result.stdout
        and shell in result.stderr
        and "scitex-dev" in result.stderr
    ), result.output


@pytest.mark.parametrize(
    "args,code",
    [
        (["--shell", "bash", "--dry-run"], 1),
        (["--shell", "zsh", "--yes"], 1),
        (["bash", "--shell", "fish"], 2),
        (["--shell", "other"], 2),
    ],
)
def test_unavailable_completion_install_options(
    completion_group, args, code, split_runner
):
    # Arrange
    argv = ["install-shell-completion", *args]
    # Act
    result = split_runner.invoke(completion_group, argv)
    # Assert
    assert result.exit_code == code and result.stderr and not result.stdout
