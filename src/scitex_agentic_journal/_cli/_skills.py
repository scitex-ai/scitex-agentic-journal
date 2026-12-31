"""`scitex-agentic-journal skills` command group — §1a compliance.

The package ships a bundled ``_skills/scitex-agentic-journal/`` tree;
the audit's §1a rule requires a ``<pkg> skills {list, get, install}``
Click sub-group so operators (and agents) can discover and
materialise the bundle without having to learn ``scitex-dev skills
get``.

All three subcommands resolve the bundle via :mod:`importlib.resources`
so they work identically from a checked-out repo and from a
pip-installed wheel. No network, no fetch — everything ships with
the distribution.

Split out of :mod:`scitex_agentic_journal._cli` to keep the main CLI
module under the harness's 512-line per-file ceiling.
:func:`register_skills_commands` is the single entry point — call it
once on the root Click group.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from pathlib import Path

import click

from scitex_agentic_journal._records import (
    output_scratch,
    record_lock,
    record_temporaries,
    tidy_record,
    write_text_atomic,
)

from ._contract import _JsonCommand

_OWN_PACKAGE = "scitex_agentic_journal"
_BUNDLE_RELATIVE = ("_skills", "scitex-agentic-journal")


def _skills_bundle_files():
    """Return the importlib.resources Traversable for the bundle.

    Wrapped in a function so the import + lookup happen lazily and
    failures show up at command-invocation time (with a clean
    :class:`click.ClickException`) rather than at module-import time.

    The bundle directory's basename contains a hyphen
    (``scitex-agentic-journal``) so it cannot be addressed as a
    Python sub-package; we resolve it as a child of the own package's
    Traversable instead, which works identically for both an
    editable checkout and a wheel install.
    """
    from importlib import resources

    root = resources.files(_OWN_PACKAGE)
    for part in _BUNDLE_RELATIVE:
        root = root / part
    return root


def _skills_bundle_leaves() -> list[str]:
    """Return the sorted list of ``.md`` leaf filenames in the bundle."""
    root = _skills_bundle_files()
    return sorted(
        entry.name
        for entry in root.iterdir()
        if entry.is_file() and entry.name.endswith(".md")
    )


def _expand_destination(value: str, source: str) -> str:
    """Expand a leading tilde before path normalization removes a literal ./."""
    if not value.startswith("~"):
        return value
    try:
        return str(Path(value).expanduser())
    except RuntimeError as exc:
        raise click.BadParameter(
            "Cannot find the home directory. Use an absolute path.", param_hint=source
        ) from exc


class _InstallDirectory(click.Path):
    """Check the original argument before Click resolves it."""

    def convert(self, value, param, ctx):
        if value == "":
            self.fail("Path is empty. Specify a directory or omit --dest.", param, ctx)
        return super().convert(_expand_destination(value, "--dest"), param, ctx)


def _resolve_install_destination(explicit: str | None) -> Path:
    """Pick the install destination per the (explicit → env → default) chain."""
    setting = "SCITEX_AGENTIC_JOURNAL_SKILLS_DEST"
    if explicit is not None:
        destination = Path(explicit)
        source = "--dest"
    elif env_dest := os.environ.get(setting):
        destination = Path(_expand_destination(env_dest, setting)).resolve()
        source = setting
    else:
        destination = Path.home() / ".claude" / "skills" / "scitex-agentic-journal"
        source = "default destination"

    # A missing directory is fine if its nearest existing ancestor is a directory.
    for path in (destination, *destination.parents):
        if path.exists():
            if not path.is_dir():
                raise click.BadParameter(
                    f"{path} is not a directory.", param_hint=source
                )
            break
    return destination


def _needs_confirmation(destination: Path, leaves: Iterable[str]) -> bool:
    """Only resume a directory of matching guides and their temporary files."""
    if not destination.exists():
        return False
    remaining = set(destination.iterdir())
    root = _skills_bundle_files()
    for name in leaves:
        path = destination / name
        if path in remaining:
            if (
                path.is_symlink()
                or not path.is_file()
                or path.read_bytes() != (root / name).read_bytes()
            ):
                return True
            remaining.remove(path)
        remaining.difference_update(record_temporaries(output_scratch(path)))
    return bool(remaining)


def _copy_bundle_to(
    destination: Path, leaves: Iterable[str], *, overwrite: bool = False
) -> int:
    """Serialize the whole install. Keep already installed matching guides."""
    names = tuple(leaves)
    root = _skills_bundle_files()
    paths = tuple(destination / name for name in names)
    with record_lock(destination, directory_only=True, unchanged=paths):
        if not overwrite and _needs_confirmation(destination, names):
            raise click.ClickException(
                f"destination {destination} is not empty. Inspect it before using "
                "`--force` or `--yes` to replace matching files and preserve unrelated files."
            )
        for path in paths:
            if path.is_dir() or path.is_symlink():
                raise click.ClickException(
                    f"Cannot install {path.name}. Choose another directory with --dest."
                )
        for path in paths:
            source = (root / path.name).read_text(encoding="utf-8")
            scratch = output_scratch(path)
            if path.is_file() and path.read_bytes() == source.encode("utf-8"):
                tidy_record(scratch, legacy=False)
                continue
            write_text_atomic(path, source, scratch=scratch)
    return len(names)


def register_skills_commands(main_group: click.Group) -> None:
    """Attach the ``skills {list, get, install}`` sub-group to ``main_group``.

    Idempotent — calling twice on the same group raises a Click
    ``CommandError`` (Click's standard behaviour). Tests should
    instantiate a fresh root group rather than calling this twice.
    """

    @main_group.group(name="skills", invoke_without_command=True)
    @click.pass_context
    def skills(ctx: click.Context) -> None:
        """List, fetch, or materialise the bundled scitex-agentic-journal skills.

        The bundle lives under ``_skills/scitex-agentic-journal/``
        inside the installed distribution. Each ``.md`` leaf is a
        self-contained section of the skill index; ``SKILL.md`` is
        the entry point.

        Example:

        \b
          $ scitex-agentic-journal skills list
          $ scitex-agentic-journal skills get 10_overview
          $ scitex-agentic-journal skills install
        """
        if ctx.invoked_subcommand is not None:
            return
        if ctx.find_root().params.get("as_json"):
            from . import _emit_help_json

            _emit_help_json(ctx.command, ctx.info_name or "skills")
            return
        click.echo(ctx.get_help())

    @skills.command("list", cls=_JsonCommand)
    @click.option(
        "--json",
        "as_json",
        is_flag=True,
        default=False,
        help="Emit the leaf list as JSON.",
    )
    def skills_list(as_json: bool) -> None:
        """List every ``.md`` leaf shipped under ``_skills/scitex-agentic-journal/``.

        Example:

        \b
          $ scitex-agentic-journal skills list
          $ scitex-agentic-journal skills list --json
        """
        try:
            leaves = _skills_bundle_leaves()
        except (ModuleNotFoundError, FileNotFoundError) as exc:
            raise click.ClickException(
                "scitex-agentic-journal skills bundle not importable "
                f"({exc!r}) — reinstall with `pip install -e .` from a "
                "checkout, or `pip install scitex-agentic-journal` from "
                "a wheel."
            ) from exc
        if as_json:
            click.echo(json.dumps({"skills": leaves}, indent=2))
            return
        if not leaves:
            click.echo("(no skills bundled)")
            return
        for leaf in leaves:
            click.echo(leaf)

    @skills.command("get", cls=_JsonCommand)
    @click.argument("name", required=True)
    @click.option(
        "--json",
        "as_json",
        is_flag=True,
        default=False,
        help="Emit the skill content as a JSON envelope.",
    )
    def skills_get(name: str, as_json: bool) -> None:
        """Print the content of one bundled skill leaf.

        NAME may be given with or without the ``.md`` suffix. Pass
        ``SKILL`` (or ``SKILL.md``) to retrieve the index. Use
        ``scitex-agentic-journal skills list`` to enumerate available
        names.

        Example:

        \b
          $ scitex-agentic-journal skills get SKILL
          $ scitex-agentic-journal skills get 10_overview
          $ scitex-agentic-journal skills get 12_gate1-checks --json
        """
        leaf_name = name if name.endswith(".md") else f"{name}.md"
        try:
            root = _skills_bundle_files()
            leaf = root / leaf_name
            if not leaf.is_file():
                raise FileNotFoundError(leaf_name)
            content = leaf.read_text(encoding="utf-8")
        except (ModuleNotFoundError, FileNotFoundError) as exc:
            # Surface available leaves so the operator can correct a
            # typo without having to remember exact filenames.
            try:
                leaves = _skills_bundle_leaves()
            except (ModuleNotFoundError, OSError):
                leaves = []
            hint = f" available: {', '.join(leaves)}" if leaves else ""
            raise click.ClickException(
                f"skill {leaf_name!r} not found in the bundle.{hint}"
            ) from exc
        if as_json:
            click.echo(
                json.dumps(
                    {
                        "package": "scitex-agentic-journal",
                        "name": leaf_name,
                        "content": content,
                    },
                    indent=2,
                )
            )
            return
        click.echo(content)

    @skills.command("install", cls=_JsonCommand)
    @click.option(
        "--json", "as_json", is_flag=True, help="Report destination and files as JSON."
    )
    @click.option(
        "--dest",
        "dest",
        type=_InstallDirectory(file_okay=False, dir_okay=True, resolve_path=True),
        default=None,
        help=(
            "Directory that receives SKILL.md directly. Defaults to "
            "`$SCITEX_AGENTIC_JOURNAL_SKILLS_DEST` if set, else "
            "`~/.claude/skills/scitex-agentic-journal/`."
        ),
    )
    @click.option(
        "--force",
        is_flag=True,
        default=False,
        help="Allow copying into a non-empty directory. Only matching files are overwritten.",
    )
    @click.option(
        "--dry-run/--no-dry-run",
        default=False,
        show_default=True,
        help="List the files that would be copied without writing anything.",
    )
    @click.option(
        "--yes",
        "-y",
        "assume_yes",
        is_flag=True,
        default=False,
        help="Allow copying into a non-empty directory, like --force.",
    )
    def skills_install(
        dest: str | None, force: bool, dry_run: bool, assume_yes: bool, as_json: bool
    ) -> None:
        """Materialise the bundled ``_skills/scitex-agentic-journal/`` tree to disk.

        Example:

        \b
          $ scitex-agentic-journal skills install --dry-run
          $ scitex-agentic-journal skills install
          $ scitex-agentic-journal skills install --force
        """
        destination = _resolve_install_destination(dest)
        try:
            leaves = _skills_bundle_leaves()
        except (ModuleNotFoundError, FileNotFoundError) as exc:
            raise click.ClickException(
                f"scitex-agentic-journal skills bundle not importable ({exc!r})."
            ) from exc

        # A late conflict must not leave earlier files overwritten.
        for leaf in leaves:
            target = destination / leaf
            if target.is_dir():
                raise click.ClickException(
                    f"Cannot copy {leaf}: {target} is a directory. "
                    "Choose another directory with --dest."
                )

        try:
            exists = destination.exists()
            requires_confirmation = (
                exists and not force and not assume_yes and _needs_confirmation(destination, leaves)
            )
            confirmation = (
                f"destination {destination} is not empty — pass "
                "`--force` or `--yes` to overwrite matching files "
                "and preserve unrelated files."
            )
            if not dry_run:
                if requires_confirmation:
                    raise click.ClickException(confirmation)
                _copy_bundle_to(destination, leaves, overwrite=force or assume_yes)
        except OSError as exc:
            raise click.ClickException(f"Cannot install skills: {exc}") from exc

        if as_json:
            click.echo(
                json.dumps(
                    {
                        "destination": str(destination),
                        "files": leaves,
                        "dry_run": dry_run,
                        "requires_confirmation": requires_confirmation,
                    },
                    indent=2,
                )
            )
        elif dry_run:
            if requires_confirmation:
                click.echo(confirmation)
            if not exists:
                click.echo(f"would create: {destination}")
            for leaf in leaves:
                click.echo(f"would copy: {leaf} -> {destination / leaf}")
        else:
            click.echo(f"installed {len(leaves)} skill leaf/leaves to {destination}")


__all__ = ["register_skills_commands"]
