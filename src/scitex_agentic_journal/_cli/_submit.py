"""`scitex-agentic-journal submit` command — M1 orchestrator wiring.

Factored out of `_cli/__init__.py` so the main CLI module stays
under the harness's per-file line ceiling AND so the test mirror
under `tests/scitex_agentic_journal/_cli/test__submit.py` has a
one-to-one src counterpart (PS-204 / PS-205 compliance).

Wired into the root group via :func:`register_submit_command`.
"""

from __future__ import annotations

import click


def _save_verdict(verdict):
    from scitex_agentic_journal._submit import SubmissionLoadError, persist_verdict

    try:
        return persist_verdict(verdict)
    except SubmissionLoadError as e:
        raise click.ClickException(str(e)) from e
    except OSError as e:
        raise click.ClickException(
            f"Could not confirm submission storage ({e.strerror or e}). "
            "Check space and write access under SCITEX_AGENTIC_JOURNAL_HOME "
            "(default ~/.scitex/agentic-journal). Look for a new "
            "submissions/<id>/gate1.json before submitting again."
        ) from e


def register_submit_command(main_group: click.Group) -> None:
    """Attach the ``submit`` subcommand to ``main_group``."""

    @main_group.command(name="submit")
    @click.argument(
        "bundle_dir",
        type=click.Path(exists=True, file_okay=False, dir_okay=True),
    )
    @click.option(
        "--allow-local-repositories",
        is_flag=True,
        help="Accept repository paths and file:// (operator-run local journals only).",
    )
    def submit(bundle_dir: str, allow_local_repositories: bool) -> None:
        """Submit a manuscript bundle through Gate-1.

        Read bundle.yaml and check the ORCID, code repository and Clew
        project in order. A failed check prints GATE-1 FAIL to stderr
        and exits with code 1. After saving the results, the command
        prints GATE-1 PASS and the submission ID.

        Look for submissions/<id>/gate1.json under SCITEX_AGENTIC_JOURNAL_HOME
        (default ~/.scitex/agentic-journal). Keep the original folders in
        place for review. If the save fails, check for a matching
        record before retrying to avoid a duplicate.

        Example command and output

        \b
        scitex-agentic-journal submit ./paper/
        GATE-1 PASS submission_id=sub_2026_06_13_abc123
        """
        from scitex_agentic_journal._submit import (
            Gate1Failure,
            SubmissionLoadError,
            load_submission,
            run_gate1,
        )

        try:
            submission = load_submission(bundle_dir)
        except SubmissionLoadError as e:
            raise click.ClickException(str(e)) from e
        try:
            verdict = run_gate1(
                submission, allow_local_repositories=allow_local_repositories
            )
        except Gate1Failure as f:
            # `GateFailure.__str__` already produces the canonical
            # `GATE-1 FAIL [<check>]: <reason> -- <detail>` line.
            raise click.ClickException(str(f.wrapped)) from f
        persisted = _save_verdict(verdict)
        click.echo(f"GATE-1 PASS submission_id={persisted.submission_id}")


__all__ = ["register_submit_command"]
