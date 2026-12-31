"""Top-level CLI for ``scitex-agentic-journal``.

Console script entry point declared in ``pyproject.toml``::

    [project.scripts]
    scitex-agentic-journal = "scitex_agentic_journal._cli:main"

Top-level conventions (audited by ``scitex-dev ecosystem audit-all``):

- A canonical opening line ``scitex-agentic-journal (vX.Y.Z) — …`` is
  printed in ``--help`` so the user sees the active version without
  needing ``--version``.
- ``--json`` alone prints the command tree. Commands that declare
  ``--json`` also accept it before the command name.
- ``--help-recursive`` prints the full subcommand tree's help so
  agents can introspect the surface in one call.
- Mutating verbs (``publish``) carry ``--dry-run`` and ``--yes/-y``.
- The help epilog explains where the CLI stores local records.
- ``list-python-apis`` lists names from importable modules.
  ``mcp list-tools`` uses the optional ``[mcp]`` extra to discover
  implemented tools without calling a journal handler.

Pipeline subcommands delegate to the implemented submission, review, decision
and publication modules. Execution depends on their inputs and configured
adapters; inspecting help does not execute structural checks or a reviewer.
"""

from __future__ import annotations

import importlib
import json
import pkgutil
from collections.abc import Iterable

import click
import scitex_logging as _logging

from scitex_agentic_journal import __version__

_logger = _logging.getLogger(__name__)

_CANONICAL_HEADER = (
    f"scitex-agentic-journal (v{__version__}) — "
    "Check submission evidence and file existing review reports."
)

# IMPORTANT: keep the literal ``v{__version__}`` token here so the
# audit's ``--help`` parser (§4 `_check_root_help_has_version`) sees a
# `vX.Y.Z` token in either ``cmd.help`` or ``cmd.epilog``. The token
# is fed by ``importlib.metadata.version()`` via ``__version__`` so it
# always tracks the installed distribution.
_HELP_EPILOG = (
    f"scitex-agentic-journal v{__version__}. "
    "Set $SCITEX_AGENTIC_JOURNAL_HOME to choose where records are stored "
    "(default: ~/.scitex/agentic-journal). The CLI does not load config.yaml "
    "or use $SCITEX_AGENTIC_JOURNAL_CONFIG for its settings. Run "
    "`scitex-agentic-journal --help-recursive` for the full subcommand "
    "tree. Use `--json` alone to inspect command options."
)


def _emit_help_recursive(ctx: click.Context) -> None:
    """Print the full subcommand tree's help text to stdout."""

    def _walk(current: click.Context) -> None:
        click.echo(f"$ {current.command_path} --help")
        click.echo(current.get_help())
        click.echo("")
        cmd = current.command
        if isinstance(cmd, click.Group):
            for name, child in sorted(cmd.commands.items()):
                if child.hidden:
                    continue
                with click.Context(child, info_name=name, parent=current) as sub_ctx:
                    _walk(sub_ctx)

    _walk(ctx.find_root())


def _emit_help_json(cmd: click.Command, name: str) -> None:
    """Print the help payload as JSON for agent / tool consumption."""

    help_names = click.get_current_context().help_option_names

    def _serialise(c: click.Command, cmd_name: str) -> dict:
        with click.Context(
            c, info_name=cmd_name, help_option_names=help_names
        ) as sub_ctx:
            payload: dict = {
                "name": cmd_name,
                "help": c.get_short_help_str(),
                "version": __version__,
                "params": [
                    {
                        "name": p.name,
                        "opts": list(getattr(p, "opts", []) or []),
                        "secondary_opts": list(getattr(p, "secondary_opts", []) or []),
                        "help": getattr(p, "help", None) or "",
                        "is_flag": bool(getattr(p, "is_flag", False)),
                        "required": bool(getattr(p, "required", False)),
                    }
                    for p in c.get_params(sub_ctx)
                ],
            }
            if isinstance(c, click.Group):
                payload["subcommands"] = [
                    _serialise(c.commands[name], name)
                    for name in sorted(c.commands)
                    if not getattr(c.commands[name], "hidden", False)
                ]
            return payload

    click.echo(json.dumps(_serialise(cmd, name), indent=2))


class _AgenticJournalGroup(click.Group):
    """Click group that prepends the canonical header to ``--help``.

    Audit §4 expects the very first line of ``--help`` to identify the
    tool and its active version. Click's default ``format_help`` opens
    with ``Usage:`` so we override ``format_help_text`` to inject the
    canonical line.
    """

    def parse_args(self, ctx: click.Context, args: list[str]) -> list[str]:
        # An unknown option can fail before Click has bound the first flag.
        leading_json = args[:1] == ["--json"]
        try:
            return super().parse_args(ctx, args)
        except click.UsageError as exc:
            if leading_json:
                _JsonCommand._abort(exc)
            raise

    def invoke(self, ctx: click.Context) -> object:
        # Click can reparse an unknown command starting with a dash.
        # Preserve the original flag so a literal after -- stays literal.
        as_json = ctx.params.get("as_json")
        try:
            return super().invoke(ctx)
        except click.UsageError as exc:
            if as_json:
                _JsonCommand._abort(exc)
            raise

    def format_help_text(
        self, ctx: click.Context, formatter: click.HelpFormatter
    ) -> None:
        formatter.write_paragraph()
        formatter.write_text(_CANONICAL_HEADER)
        formatter.write_paragraph()
        super().format_help_text(ctx, formatter)


@click.group(
    cls=_AgenticJournalGroup,
    help=(
        "Use `admission evaluate` to check a submitted bundle and "
        "`reviews ingest` to file an existing report for a saved preprint. "
        "See `scitex-agentic-journal <subcommand> --help`."
    ),
    epilog=_HELP_EPILOG,
    context_settings={"help_option_names": ["-h", "--help"]},
    invoke_without_command=True,
)
@click.version_option(
    __version__, "--version", "-V", prog_name="scitex-agentic-journal"
)
@click.option(
    "--json",
    "as_json",
    is_flag=True,
    default=False,
    help=(
        "Print the command tree as JSON. To request JSON results, "
        "choose a command that lists --json in its own help."
    ),
)
@click.option(
    "--help-recursive",
    "help_recursive",
    is_flag=True,
    default=False,
    help=(
        "Print help for every command without running it. "
        "Combine with --json to get the entire command tree as JSON."
    ),
)
@click.pass_context
def main(ctx: click.Context, as_json: bool, help_recursive: bool) -> None:
    """Entry point for the ``scitex-agentic-journal`` console script."""
    ctx.ensure_object(dict)
    ctx.obj["as_json"] = as_json
    ctx.obj["help_recursive"] = help_recursive
    if as_json and (help_recursive or ctx.invoked_subcommand is None):
        _emit_help_json(ctx.command, ctx.info_name or "scitex-agentic-journal")
        ctx.exit(0)
    if help_recursive:
        _emit_help_recursive(ctx)
        ctx.exit(0)
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit(0)


# `submit` subcommand (M1 — #5). Implementation lives in
# `_cli._submit` (sibling submodule) so this module stays under
# the harness's 512-line per-file ceiling.
from scitex_agentic_journal._cli._submit import register_submit_command

register_submit_command(main)


# `review` subcommand (M2 — #6). Implementation lives in
# `_cli._review` (sibling submodule) so this module stays under
# the harness's 512-line per-file ceiling.
from scitex_agentic_journal._cli._review import register_review_command

register_review_command(main)


# `decide` subcommand (M3 — #7). Implementation lives in
# `_cli._decide` (sibling submodule) so this module stays under
# the harness's 512-line per-file ceiling.
from scitex_agentic_journal._cli._decide import register_decide_command

register_decide_command(main)


# `publish` subcommand (M5 — #9). Implementation lives in
# `_cli._publish` (sibling submodule) so this module stays under
# the harness's 512-line per-file ceiling.
from scitex_agentic_journal._cli._publish import register_publish_command

register_publish_command(main)


# Contract-based path (design 01): `bundle`, `admission`, `preprint`,
# `reviews` groups. Lives in `_cli._contract`.
from scitex_agentic_journal._cli._contract import (
    _JsonCommand,
    register_contract_commands,
)

register_contract_commands(main)


# `tickets` group: review files of a sealed reviewer <-> review tickets on a
# Hub. Lives in `_cli._tickets`.
from scitex_agentic_journal._cli._tickets import register_tickets_commands

register_tickets_commands(main)


# `hub-manifest` subcommand (M4 path B — hub-app-publisher CLI).
# Mirrors live-paper PR #45's `hub-manifest` verb verbatim so the
# scitex-hub scaffolder can shell-out uniformly to both upstream
# packages; lives in `_cli._hub_manifest` per the same per-file
# size discipline as the sibling verbs.
from scitex_agentic_journal._cli._hub_manifest import (
    register_hub_manifest_command,
)

register_hub_manifest_command(main)


# `gui` group (standalone GUI lifecycle — SDK canonical shape).
# Implementation lives in `_cli._gui` (sibling submodule) so this
# module stays under the harness's per-file line ceiling.
from scitex_agentic_journal._cli._gui import register_gui_command

register_gui_command(main)


@main.command(name="list-python-apis", cls=_JsonCommand)
@click.option(
    "-v",
    "--verbose",
    count=True,
    default=0,
    help="Accepted for compatibility. Does not change the listing.",
)
@click.option(
    "--json",
    "as_json",
    is_flag=True,
    default=False,
    help="Return sorted module:name entries in the apis array of a JSON object.",
)
def list_python_apis(verbose: int, as_json: bool) -> None:
    """List Python names from modules that can be imported.

    Entries use module:name and include internal modules. Optional
    modules may be absent when their dependencies are unavailable.

    Example:

    \b
      $ scitex-agentic-journal list-python-apis
      $ scitex-agentic-journal list-python-apis --json
    """
    del verbose  # currently unused; accepted for ecosystem-CLI parity.
    apis = list(_iter_python_api_names("scitex_agentic_journal"))
    apis.sort()
    if as_json:
        click.echo(json.dumps({"apis": apis}, indent=2))
        return
    for name in apis:
        click.echo(name)


def _iter_python_api_names(root_pkg: str) -> Iterable[str]:
    """Yield ``module:name`` strings for every public symbol under ``root_pkg``."""
    try:
        pkg = importlib.import_module(root_pkg)
    except ImportError:
        return
    yield from _public_names(pkg)
    pkg_path = getattr(pkg, "__path__", None)
    if pkg_path is None:
        return
    for info in pkgutil.walk_packages(pkg_path, prefix=f"{root_pkg}."):
        # Include single-underscore implementation modules, skip dunder modules.
        leaf = info.name.rsplit(".", 1)[-1]
        if leaf.startswith("__") and leaf != "__init__":
            continue
        try:
            mod = importlib.import_module(info.name)
        except Exception:  # best-effort discovery of optional modules
            _logger.debug(
                "Skipping module %s during API discovery", info.name, exc_info=True
            )
            continue
        yield from _public_names(mod)


def _public_names(mod) -> Iterable[str]:
    explicit = getattr(mod, "__all__", None)
    if explicit:
        for name in explicit:
            yield f"{mod.__name__}:{name}"
        return
    for name in vars(mod):
        if name.startswith("_"):
            continue
        yield f"{mod.__name__}:{name}"


@main.group(name="mcp")
def mcp() -> None:
    """Inspect available MCP tools (optional [mcp] extra)."""


@mcp.command(name="list-tools", cls=_JsonCommand)
@click.option(
    "--json",
    "as_json",
    is_flag=True,
    default=False,
    help="Include tool descriptions and input schemas in JSON.",
)
def mcp_list_tools(as_json: bool) -> None:
    """List the MCP tools this package exposes.

    This command lists tool names and does not read submissions.
    It requires the optional [mcp] extra. For a local lookup example,
    run scitex-agentic-journal skills get 31_mcp-and-agents.

    Example:

    \b
      $ scitex-agentic-journal mcp list-tools
      $ scitex-agentic-journal mcp list-tools --json
    """
    from scitex_agentic_journal._mcp._discovery import list_implemented_tools

    try:
        tools = list_implemented_tools()
    except ImportError as exc:
        raise click.ClickException(
            "Run python -m pip install 'scitex-agentic-journal[mcp]'"
        ) from exc
    if as_json:
        click.echo(json.dumps({"tools": tools}, indent=2))
        return
    if not tools:
        click.echo("(no MCP tools registered)")
        return
    for tool in tools:
        click.echo(tool["name"])


# ---------------------------------------------------------------------------
# `skills` command group (§1a). The package ships a bundled
# `_skills/scitex-agentic-journal/` tree, so the audit's §1a rule
# requires a `<pkg> skills {list, get, install}` Click sub-group.
# The implementation lives in `_cli._skills` (sibling submodule)
# to keep this module under the harness's per-file line ceiling.
# ---------------------------------------------------------------------------

from scitex_agentic_journal._cli._skills import register_skills_commands

register_skills_commands(main)


# ---------------------------------------------------------------------------
# Keep both commands discoverable if the completion helper cannot load.


def _attach_completion_fallback(group: click.Group) -> None:
    shells = click.Choice(["bash", "zsh", "fish"], case_sensitive=False)

    def unavailable(shell: str | None, legacy_shell: str | None) -> None:
        if shell and legacy_shell:
            raise click.UsageError("Specify the shell only once.")
        target = shell or legacy_shell or "bash"
        raise click.ClickException(
            f"Shell completion for {target} is unavailable. "
            "Check that scitex-dev is installed and importable."
        )

    @group.command(name="print-shell-completion")
    @click.option("--shell", type=shells, help="Target shell. Default: bash.")
    @click.argument("legacy_shell", type=shells, required=False)
    def print_shell_completion(shell: str | None, legacy_shell: str | None) -> None:
        """Print the completion script (requires scitex-dev)."""
        unavailable(shell, legacy_shell)

    @group.command(name="install-shell-completion")
    @click.option("--shell", type=shells, help="Target shell. Default: bash.")
    @click.argument("legacy_shell", type=shells, required=False)
    @click.option(
        "--dry-run/--no-dry-run",
        default=False,
        expose_value=False,
        help="Preview without writing files.",
    )
    @click.option(
        "--yes", "-y", is_flag=True, expose_value=False, help="Skip confirmation."
    )
    def install_shell_completion(shell: str | None, legacy_shell: str | None) -> None:
        """Install shell completion (requires scitex-dev)."""
        unavailable(shell, legacy_shell)


try:
    from scitex_dev._cli._completion import attach_shell_completion

    attach_shell_completion(main, prog_name="scitex-agentic-journal")
except Exception:  # pragma: no cover - degraded path
    _logger.debug("Using fallback shell completion commands", exc_info=True)
    _attach_completion_fallback(main)


if __name__ == "__main__":  # pragma: no cover
    main()
