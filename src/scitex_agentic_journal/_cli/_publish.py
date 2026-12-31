"""`scitex-agentic-journal publish` command — M5 hand-off wiring.

Factored out of `_cli/__init__.py` so the main CLI module stays under
the harness's per-file ceiling AND so the test mirror under
`tests/scitex_agentic_journal/_cli/test__publish.py` has a one-to-one
src counterpart (PS-204 / PS-205). Wired into the root group via
:func:`register_publish_command` — mirrors `_cli._submit` and
`_cli._review`.

The verb is a mutating one (it writes a bundle to disk and contacts
the live-paper port) so it supports the canonical ``--dry-run`` and
``--yes / -y`` flags (audit §6).
"""

from __future__ import annotations

from pathlib import Path

import click


_PORT_CHOICES = ("local-filesystem", "remote-stub")


def _resolve_home() -> Path:
    from scitex_agentic_journal._records import journal_home

    return journal_home()


def register_publish_command(main_group: click.Group) -> None:
    """Attach the ``publish`` subcommand to ``main_group``."""

    @main_group.command(name="publish")
    @click.argument("submission_id")
    @click.option(
        "--dry-run/--no-dry-run",
        default=False,
        show_default=True,
        help="Preview the bundle without writing it or calling the selected port.",
    )
    @click.option(
        "--yes",
        "-y",
        "assume_yes",
        is_flag=True,
        default=False,
        help="Accepted for compatibility. This command never prompts.",
    )
    @click.option(
        "--port",
        "port_name",
        type=click.Choice(_PORT_CHOICES, case_sensitive=False),
        default="local-filesystem",
        show_default=True,
        help=(
            "The default local-filesystem port writes "
            "$SCITEX_AGENTIC_JOURNAL_HOME/published/<id>/bundle.json. "
            "The remote-stub port cannot transfer a bundle."
        ),
    )
    def publish(
        submission_id: str,
        dry_run: bool,
        assume_yes: bool,
        port_name: str,
    ) -> None:
        """Prepare a Live Paper handoff for an accepted legacy submission.

        By default, this command writes or replaces bundle.json without
        prompting. Use --dry-run to preview the handoff. The local file
        does not put the paper online.

        Both modes require a current acceptance decision, a stored
        persistent ID, and the matching submission and review records.

        \b
          $ scitex-agentic-journal publish SUBMISSION_ID --dry-run
        """
        # `assume_yes` is currently informational — `publish` is fully
        # non-interactive — but the flag is mandatory for §6 audit
        # parity AND lets future revisions add a confirmation prompt
        # without breaking callers.
        del assume_yes

        # Deferred imports — keep the help epilog cheap.
        from scitex_agentic_journal._publish import (
            LocalFilesystemLivePaperPort,
            PublishLoadError,
            RemoteLivePaperPortStub,
            build_bundle,
            load_submission_records,
            publish_submission,
        )
        from scitex_agentic_journal._publish._handoff import serialize_bundle

        home = _resolve_home()

        if dry_run:
            try:
                records = load_submission_records(submission_id, home=home)
            except PublishLoadError as e:
                raise click.ClickException(str(e)) from e
            bundle = build_bundle(records)
            click.echo(
                "DRY-RUN publish "
                f"submission_id={records.submission_id} "
                f"persistent_id={records.persistent_id} "
                f"port={port_name.lower()}"
            )
            click.echo(serialize_bundle(bundle))
            return

        port_name_lc = port_name.lower()
        if port_name_lc == "remote-stub":
            port = RemoteLivePaperPortStub()
        else:
            port = LocalFilesystemLivePaperPort(home=home)

        try:
            receipt = publish_submission(submission_id, port=port, home=home)
        except (PublishLoadError, NotImplementedError) as e:
            raise click.ClickException(str(e)) from e
        except OSError as e:
            raise click.ClickException(
                f"Could not confirm saving bundle.json ({e.strerror or e}). "
                "Check the destination, free space and write access. "
                "Inspect any saved bundle before retrying."
            ) from e

        click.echo(
            "PUBLISHED "
            f"submission_id={submission_id} "
            f"viewer_url={receipt.viewer_url} "
            f"persistent_id={receipt.persistent_id}"
        )


__all__ = ["register_publish_command"]
