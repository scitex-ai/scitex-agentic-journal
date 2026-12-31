"""CLI for the contract-based path: bundle, admission, preprint, reviews.

The stages before review (design 01 §0, §10):

    bundle seal DIR         refresh the file list in submission.json
    bundle validate DIR     check a submission bundle, print every finding
    bundle submit DIR       record a valid bundle, print its submission id
    admission evaluate ID   run the admission checks, record the outcome
    admission show ID       print the latest admission record
    preprint create ID V    snapshot an admitted submission as preprint V
    preprint show ID        print the preprint record
    reviews ingest ID R S   ingest a review R from source S (any reviewer)
    reviews list ID         list ingested reviews

Every command accepts ``--json`` for machine-readable output.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import click

from .._records import RecordError


def _emit(payload: Any, as_json: bool, line: str) -> None:
    if as_json:
        click.echo(json.dumps(payload, indent=2, sort_keys=True, default=str))
    else:
        click.echo(line)


def _emit_admission(submission_id: str, rec: dict[str, Any], as_json: bool) -> None:
    admitted = rec.get("admitted")
    checks = rec.get("checks")
    if not isinstance(admitted, bool) or not isinstance(checks, list):
        raise click.ClickException(
            "invalid admission.json: expected boolean admitted and a list of checks"
        )
    lines = [f"ADMISSION submission_id={submission_id} admitted={admitted}"]
    for index, row in enumerate(checks):
        if not isinstance(row, dict) or not all(
            isinstance(row.get(key), str) for key in ("status", "check", "reason")
        ):
            raise click.ClickException(f"invalid admission.json: checks[{index}]")
        lines.append(f"  {row['status']:8} {row['check']}: {row['reason']}")
    _emit(rec, as_json, "\n".join(lines))


def _fail(exc: Exception) -> click.ClickException:
    return click.ClickException(str(exc))


class _JsonCommand(click.Command):
    """Keep Click's exit codes when reporting a failure on stdout."""

    @staticmethod
    def _abort(exc: click.ClickException) -> None:
        _emit(
            {"ok": False, "error": exc.format_message(), "exit_code": exc.exit_code},
            as_json=True,
            line="",
        )
        raise SystemExit(exc.exit_code) from exc

    def parse_args(self, ctx: click.Context, args: list[str]) -> list[str]:
        original = args.copy()
        try:
            return super().parse_args(ctx, args)
        except click.UsageError as exc:
            if ctx.find_root().params.get("as_json"):
                self._abort(exc)
            # File checks can fail before Click binds --json. Reparse with
            # validation errors suppressed so values and -- stay literal.
            with click.Context(
                self, resilient_parsing=True, ignore_unknown_options=True
            ) as probe:
                super().parse_args(probe, original)
                if probe.params.get("as_json"):
                    self._abort(exc)
            raise

    def invoke(self, ctx: click.Context) -> Any:
        if ctx.find_root().params.get("as_json"):
            ctx.params["as_json"] = True
        try:
            return super().invoke(ctx)
        except RecordError as error:
            exc = _fail(error)
            if ctx.params.get("as_json"):
                self._abort(exc)
            raise exc from error
        except click.ClickException as exc:
            if ctx.params.get("as_json"):
                self._abort(exc)
            raise


def _build_executor(
    kind: str,
    sandbox_image: Path | None,
    clew_requirement: str | None,
    sandbox_image_sha256: str | None = None,
    sandbox_python: str = "python3",
    sac_bin: Path | None = None,
) -> Any:
    """The admission executor named on the command line (``none`` -> ``None``)."""
    if kind == "none":
        return None
    from scitex_agentic_journal._admission import (
        ApptainerSandbox,
        ClewRerunExecutor,
        SacSandbox,
        SandboxError,
    )

    if sandbox_image is None:
        raise click.UsageError(
            f"--executor {kind} needs --sandbox-image "
            "(or SCITEX_AGENTIC_JOURNAL_SANDBOX_IMAGE)"
        )
    if not clew_requirement:
        raise click.UsageError(
            f"--executor {kind} needs --clew-requirement "
            "(or SCITEX_AGENTIC_JOURNAL_CLEW_REQUIREMENT)"
        )
    try:
        sandbox = (
            SacSandbox(
                sandbox_image, sac_bin=sac_bin, expected_sha256=sandbox_image_sha256
            )
            if kind == "sac"
            else ApptainerSandbox(sandbox_image, expected_sha256=sandbox_image_sha256)
        )
        return ClewRerunExecutor(
            sandbox, clew_requirement=clew_requirement, sandbox_python=sandbox_python
        )
    except SandboxError as e:
        raise _fail(e) from e


_json_opt = click.option(
    "--json", "as_json", is_flag=True, help="Print machine-readable JSON."
)


def register_contract_commands(main_group: click.Group) -> None:
    """Attach the ``bundle``, ``admission``, ``preprint`` and ``reviews`` groups."""

    @main_group.group(name="bundle")
    def bundle() -> None:
        """Validate and submit contract-based submission bundles."""

    @bundle.command(name="validate", cls=_JsonCommand)
    @click.argument("bundle_dir", type=click.Path(path_type=Path))
    @_json_opt
    def bundle_validate(bundle_dir: Path, as_json: bool) -> None:
        """Check BUNDLE_DIR against the submission contract. Exit 1 on findings.

        For a saved copy, this command checks the files in the bundle.
        It does not check the intake record (intake.json) in the parent folder.

        Example:

          $ scitex-agentic-journal bundle validate ./submission
        """
        from scitex_agentic_journal._bundle import validate_bundle

        v = validate_bundle(bundle_dir)
        payload = {
            "ok": v.ok,
            "submission_id": v.submission_id,
            "findings": [f.as_dict() for f in v.findings],
        }
        lines = [
            f"BUNDLE {'VALID' if v.ok else 'INVALID'} submission_id={v.submission_id}"
        ]
        lines += [f"  [{f.code}] {f.message}" for f in v.findings]
        _emit(payload, as_json, "\n".join(lines))
        if not v.ok:
            raise SystemExit(1)

    @bundle.command(name="seal", cls=_JsonCommand)
    @click.argument(
        "bundle_dir", type=click.Path(exists=True, file_okay=False, path_type=Path)
    )
    @_json_opt
    def bundle_seal(bundle_dir: Path, as_json: bool) -> None:
        """Refresh the files map in BUNDLE_DIR's existing submission.json.

        Hash every regular file except the root submission.json. Run
        bundle validate afterwards to check the submission.

        Example:

          $ scitex-agentic-journal bundle seal ./submission
        """
        from scitex_agentic_journal._bundle import seal_bundle

        try:
            files = seal_bundle(bundle_dir)
        except (ValueError, OSError) as e:
            raise _fail(e) from e
        _emit({"files": files}, as_json, f"SEALED {bundle_dir} files={len(files)}")

    @bundle.command(name="submit", cls=_JsonCommand)
    @click.argument("bundle_dir", type=click.Path(path_type=Path))
    @_json_opt
    def bundle_submit(bundle_dir: Path, as_json: bool) -> None:
        """Record a valid BUNDLE_DIR in the journal.

        Use --json to get a receipt. Keep submission_id and record_dir.
        A successful repeat returns the same directory with "created": false.
        If only the receipt is missing, retry the same files to finish the submission.
        See "Check the saved copy" in the quick start to verify the files.

        Examples:

        \b
          $ scitex-agentic-journal bundle submit ./submission --json
          $ scitex-agentic-journal skills get 02_quick-start
        """
        from scitex_agentic_journal._bundle import BundleInvalidError, submit_bundle
        from scitex_agentic_journal._records import RecordError

        try:
            receipt = submit_bundle(bundle_dir)
        except (BundleInvalidError, RecordError, OSError) as e:
            raise _fail(e) from e
        payload = {
            "submission_id": receipt.submission_id,
            "record_dir": str(receipt.record_dir),
            "created": receipt.created,
        }
        line = f"SUBMITTED submission_id={receipt.submission_id} created={receipt.created}"
        if receipt.resumed:
            message = "Completed the previous submission"
            payload.update(resumed=True, message=message)
            line += f" — {message}"
        _emit(payload, as_json, line)

    @main_group.group(name="admission")
    def admission() -> None:
        """Run and inspect admission checks (identity, SciTeX form, evidence)."""

    @admission.command(name="evaluate", cls=_JsonCommand)
    @click.argument("submission_id")
    @click.option(
        "--allow-local-repositories",
        is_flag=True,
        help="Accept non-https repository URLs (operator-run local journals only).",
    )
    @click.option(
        "--executor",
        type=click.Choice(["none", "sac", "apptainer"]),
        default="none",
        show_default=True,
        help="Where author code runs for executability/reproduction: 'none' (never; "
        "both checks not-run), 'sac' (host-filtered wheel fetches), or 'apptainer'.",
    )
    @click.option(
        "--sac-bin",
        type=click.Path(dir_okay=False, path_type=Path),
        envvar="SCITEX_AGENTIC_JOURNAL_SAC_BIN",
        help="Public SAC executable for --executor sac (requires SAC >=0.42.0).",
    )
    @click.option(
        "--sandbox-image",
        type=click.Path(dir_okay=False, path_type=Path),
        envvar="SCITEX_AGENTIC_JOURNAL_SANDBOX_IMAGE",
        help="Approved SIF image for the isolated executor (SAC needs python3 on PATH).",
    )
    @click.option(
        "--sandbox-image-sha256",
        envvar="SCITEX_AGENTIC_JOURNAL_SANDBOX_IMAGE_SHA256",
        help="Pin the sandbox image: refuse to run when its sha256 differs.",
    )
    @click.option(
        "--clew-requirement",
        envvar="SCITEX_AGENTIC_JOURNAL_CLEW_REQUIREMENT",
        help="Pinned scitex-clew requirement installed in the sandbox, e.g. "
        "'scitex-clew==0.35.0' (needs 'clew bundle rerun').",
    )
    @click.option(
        "--sandbox-python",
        default="python3",
        show_default=True,
        envvar="SCITEX_AGENTIC_JOURNAL_SANDBOX_PYTHON",
        help="Python executable inside the image for wheel downloads and venv creation.",
    )
    @_json_opt
    def admission_evaluate(
        submission_id: str,
        allow_local_repositories: bool,
        executor: str,
        sandbox_image: Path | None,
        sandbox_image_sha256: str | None,
        clew_requirement: str | None,
        sandbox_python: str,
        sac_bin: Path | None,
        as_json: bool,
    ) -> None:
        """Run every admission check for SUBMISSION_ID; exit 1 if not admitted.

        By default, the journal contacts ORCID, clones the declared HTTPS
        repository and checks the project with scitex-dev. It checks evidence
        for each main claim but does not run author code.

        To request a run in a container, select --executor sac or --executor apptainer
        and provide --sandbox-image and --clew-requirement.

        Example:

          $ scitex-agentic-journal admission evaluate aj-0123456789abcdef
        """
        from scitex_agentic_journal._admission import run_admission
        from scitex_agentic_journal._records import RecordError

        runner = _build_executor(
            executor,
            sandbox_image,
            clew_requirement,
            sandbox_image_sha256,
            sandbox_python,
            sac_bin,
        )
        try:
            rec = run_admission(
                submission_id,
                allow_local_repositories=allow_local_repositories,
                executor=runner,
            )
        except OSError as e:
            raise click.ClickException(
                f"Admission evaluation failed: {e}. "
                "The saved result may be from an earlier run."
            ) from e
        except RecordError as e:
            raise _fail(e) from e
        _emit_admission(submission_id, rec, as_json)
        if not rec["admitted"]:
            raise SystemExit(1)

    @admission.command(name="show", cls=_JsonCommand)
    @click.argument("submission_id")
    @_json_opt
    def admission_show(submission_id: str, as_json: bool) -> None:
        """Print the latest admission record of SUBMISSION_ID.

        Exit 0 means the record was read successfully. Check admitted
        in the JSON output before proceeding to preprint creation.
        This command reads local files without rerunning the checks.
        During an evaluation, the saved result may be from an earlier run.
        Wait for the active evaluation to finish before using its result.

        Example:

          $ scitex-agentic-journal admission show aj-0123456789abcdef --json
        """
        from scitex_agentic_journal._admission import load_admission
        from scitex_agentic_journal._records import RecordError

        try:
            rec = load_admission(submission_id)
        except (OSError, UnicodeDecodeError) as exc:
            raise click.ClickException(f"cannot read admission.json: {exc}") from exc
        except RecordError as e:
            raise _fail(e) from e
        _emit_admission(submission_id, rec, as_json)

    @main_group.group(name="preprint")
    def preprint() -> None:
        """Snapshot admitted submissions as preprints."""

    @preprint.command(name="create", cls=_JsonCommand)
    @click.argument("submission_id")
    @click.argument("version")
    @click.option("--dry-run", is_flag=True, help="Show the record without writing it.")
    @click.option(
        "--yes",
        "-y",
        "assume_yes",
        is_flag=True,
        help="Required to write the record. There is no prompt.",
    )
    @_json_opt
    def preprint_create(
        submission_id: str, version: str, dry_run: bool, assume_yes: bool, as_json: bool
    ) -> None:
        """Snapshot admitted SUBMISSION_ID as preprint VERSION (e.g. v1.1.0).

        Preview the full record with --dry-run --json. Once saved, the record
        is immutable. A new version requires a new submission.

        During admission checks, a preview can use an earlier result.
        Wait for the checks to pass and preview again before saving.

        Examples:

        \b
          $ scitex-agentic-journal preprint create ID v1.1.0 --dry-run --json
          $ scitex-agentic-journal preprint create ID v1.1.0 --yes
        """
        from scitex_agentic_journal._preprint import (
            PreprintRefusedError,
            create_preprint,
        )
        from scitex_agentic_journal._records import RecordError

        if not dry_run and not assume_yes:
            raise click.ClickException(
                f"refusing to create immutable preprint {version} of {submission_id} "
                "without --yes; inspect it first with --dry-run"
            )
        try:
            rec = create_preprint(submission_id, version, dry_run=dry_run)
        except (PreprintRefusedError, RecordError, OSError) as e:
            raise _fail(e) from e
        _emit(
            rec,
            as_json,
            f"{'PLAN ' if dry_run else ''}PREPRINT submission_id={submission_id} "
            f"version={rec['preprint_version']} "
            f"internal_id={rec['internal_id']} doi_status={rec['doi_status']}",
        )

    @preprint.command(name="show", cls=_JsonCommand)
    @click.argument("submission_id")
    @_json_opt
    def preprint_show(submission_id: str, as_json: bool) -> None:
        """Print the preprint record of SUBMISSION_ID.

        Example:

          $ scitex-agentic-journal preprint show aj-0123456789abcdef
        """
        from scitex_agentic_journal._preprint import load_preprint
        from scitex_agentic_journal._records import RecordError

        try:
            rec = load_preprint(submission_id)
        except RecordError as e:
            raise _fail(e) from e
        _emit(
            rec,
            as_json,
            f"PREPRINT submission_id={submission_id} version={rec['preprint_version']} "
            f"internal_id={rec['internal_id']} doi_status={rec['doi_status']}",
        )

    @main_group.group(name="reviews")
    def reviews() -> None:
        """Ingest reviews from any source (external services, humans, users)."""

    @reviews.command(name="ingest", cls=_JsonCommand)
    @click.argument("submission_id")
    @click.argument(
        "report_path", type=click.Path(exists=True, dir_okay=False, path_type=Path)
    )
    @click.argument(
        "source_path", type=click.Path(exists=True, dir_okay=False, path_type=Path)
    )
    @click.option(
        "--channel",
        default="operator-cli",
        show_default=True,
        type=click.Choice(["operator-cli", "self-declared"]),
        help="How the reviewer's identity reached the journal.",
    )
    @_json_opt
    def reviews_ingest(
        submission_id: str,
        report_path: Path,
        source_path: Path,
        channel: str,
        as_json: bool,
    ) -> None:
        """File the review REPORT_PATH from SOURCE_PATH against SUBMISSION_ID.

        Use the ID of a saved preprint. The report's submission_id must match.

        Use --channel self-declared if only the reviewer supplied the identity.
        The default operator-cli records the operator's word. Neither channel
        verifies identity.

        REPORT_PATH follows the review-report schema; SOURCE_PATH follows the
        review-source schema. Both ship in the wheel under _contracts/schemas/.

        Example:

        \b
          $ scitex-agentic-journal reviews ingest ID report.json source.json --channel self-declared
        """
        from scitex_agentic_journal._ingest import ReviewRejectedError, file_review
        from scitex_agentic_journal._records import RecordError

        def read_input(path: Path) -> Any:
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            # The JSON decoder can raise plain ValueError for oversized integers.
            except (OSError, ValueError, RecursionError) as exc:
                raise click.ClickException(f"{path.name}: {exc}") from exc

        try:
            rec = file_review(
                submission_id,
                read_input(report_path),
                read_input(source_path),
                channel=channel,
            )
        except (ReviewRejectedError, RecordError, OSError) as e:
            raise _fail(e) from e
        _emit(
            rec,
            as_json,
            f"REVIEW FILED submission_id={submission_id} review_id={rec['review_id']} "
            f"reviewer={rec['reviewer_pseudonym']} recommendation={rec['recommendation']}",
        )

    @reviews.command(name="list", cls=_JsonCommand)
    @click.argument("submission_id")
    @_json_opt
    def reviews_list(submission_id: str, as_json: bool) -> None:
        """List the reviews ingested for SUBMISSION_ID.

        Example:

          $ scitex-agentic-journal reviews list aj-0123456789abcdef
        """
        from scitex_agentic_journal._bundle import load_intake
        from scitex_agentic_journal._ingest import list_reviews
        from scitex_agentic_journal._records import RecordError

        try:
            load_intake(submission_id)
            recs = list_reviews(submission_id)
        except (RecordError, OSError, UnicodeDecodeError) as exc:
            raise _fail(exc) from exc
        lines = [f"REVIEWS submission_id={submission_id} count={len(recs)}"]
        for index, r in enumerate(recs, start=1):
            try:
                lines.append(
                    f"  {r['review_id']} {r['reviewer_pseudonym']} round={r['round']} "
                    f"{r['source']['kind']} {r['recommendation']}"
                )
            except (KeyError, TypeError) as exc:
                raise click.ClickException(
                    f"invalid review record {index} for {submission_id}: {exc}"
                ) from exc
        _emit(recs, as_json, "\n".join(lines))


__all__ = ["register_contract_commands"]
