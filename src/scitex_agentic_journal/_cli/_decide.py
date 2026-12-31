"""`scitex-agentic-journal decide` command — M3 wiring.

Hosts the M3 decision-engine verb. Factored out of `_cli/__init__.py`
so the main CLI module stays under the harness's per-file line ceiling
and so the test mirror under `tests/scitex_agentic_journal/_cli/test__decide.py`
has a one-to-one src counterpart (PS-204 / PS-205 compliance).

Wired into the root group via :func:`register_decide_command`,
mirroring `_cli._submit.register_submit_command` and
`_cli._review.register_review_command`.
"""

from __future__ import annotations

import click


def register_decide_command(main_group: click.Group) -> None:
    """Attach the ``decide`` subcommand to ``main_group``."""

    @main_group.command(name="decide")
    @click.argument("submission_id")
    def decide(submission_id: str) -> None:
        """Apply the editorial rules to a legacy submission.

        This command requires a live review in review.json. It rejects
        the default review placeholder and does not read reports filed
        by reviews ingest. On success it writes decision.json next to
        the review record and prints the verdict and content hash.

        The verdict records the result of the rules. It does not record
        human approval. If the save is unconfirmed, check free space and
        write access. Compare written_at_utc in decision.json with the
        time of this attempt before retrying. An older decision may remain.

        Minting an ID and publishing require the files, review and Gate-1
        record to match the decision. Submit changed files as a new submission.

        Example:

          $ scitex-agentic-journal decide sub_2026_06_13_abc123
        """
        # Imports are deferred so the help epilog renders without
        # paying the `_decide` subpackage import cost.
        from scitex_agentic_journal._decide import (
            DecisionEngine,
            DecisionLoadError,
            NoRealReviewError,
            RulesLoadError,
            load_review_record,
            persist_decision,
        )

        try:
            record = load_review_record(submission_id)
        except DecisionLoadError as e:
            raise click.ClickException(str(e)) from e
        try:
            engine = DecisionEngine()
        except RulesLoadError as e:
            raise click.ClickException(str(e)) from e
        try:
            decision = engine.decide(record)
        except NoRealReviewError as e:
            raise click.ClickException(str(e)) from e
        try:
            persisted = persist_decision(decision)
        except DecisionLoadError as e:
            raise click.ClickException(str(e)) from e
        except OSError as e:
            raise click.ClickException(
                f"Could not confirm saving decision.json ({e.strerror or e}). "
                "Check free space, write access and the saved decision "
                "before retrying."
            ) from e
        click.echo(
            f"DECISION submission_id={persisted.submission_id} "
            f"verdict={decision.verdict} "
            f"rules_version={decision.rules_version} "
            f"content_hash={persisted.content_hash}"
        )


__all__ = ["register_decide_command"]
