"""`scitex-agentic-journal tickets`: review files to and from Hub tickets.

The reviewer and the authors each use their own key. Every posting command
shows its plan first and posts it only with ``--yes``; it never asks, so an
agent cannot get stuck on it.
"""

from __future__ import annotations

import json
from pathlib import Path

import click

from scitex_agentic_journal import _exchange as ex
from scitex_agentic_journal import _reviewer
from scitex_agentic_journal._records import RecordError, save_output


def _connection(command):
    for option in (
        click.option("--hub", "hub_url", required=True, help="Address of the Hub."),
        click.option("--project", required=True, help="Paper project, owner/slug."),
        click.option(
            "--key-file",
            required=True,
            type=click.Path(exists=True, dir_okay=False),
            help="File with the API key; only you may be able to read it.",
        ),
    ):
        command = option(command)
    return command


def _posting(command):
    for option in (
        click.option("--dry-run", is_flag=True, help="Show the plan and post nothing."),
        click.option("--yes", "-y", "assume_yes", is_flag=True, help="Post the plan."),
    ):
        command = option(command)
    return _connection(command)


def _connect(hub_url: str, project: str, key_file: str) -> ex.HubTickets:
    return ex.HubTickets(hub_url, project, ex.read_key(key_file))


def _show(action) -> str:
    if action.kind == "open":
        return f'--- {action.finding}: open "{action.title}"\n{action.body}'
    end = " and close the ticket" if action.resolve else ""
    commit = f" (commit {action.commit})" if action.commit else ""
    return f"--- {action.finding}: reply on {action.ticket}{commit}{end}\n{action.body}"


def _report(problems: list[str]) -> None:
    for problem in problems:
        click.echo(problem)
    if problems:
        raise click.ClickException(f"{len(problems)} problem(s)")
    click.echo("passed")


def _run(hub, plan, *, dry_run: bool, assume_yes: bool) -> None:
    for action in plan:
        click.echo(_show(action))
    click.echo(f"{len(plan)} to post")
    if dry_run or not plan:
        return
    if not assume_yes:
        raise click.UsageError("Nothing was posted. Add --yes to post this plan.")
    username = hub.username()
    for line in ex.apply(plan, hub, username=username):
        click.echo(line)


def register_tickets_commands(main_group: click.Group) -> None:
    """Attach the ``tickets`` group to ``main_group``."""

    @main_group.group(name="tickets")
    def tickets() -> None:
        """Turn a reviewer's files into review tickets on a Hub, and back."""

    @tickets.command(name="open-findings")
    @click.argument("report", type=click.Path(exists=True, dir_okay=False))
    @click.option(
        "--version", "version", default="", help="Commit of the paper that was read."
    )
    @_posting
    def open_findings(report, version, hub_url, project, key_file, dry_run, assume_yes):
        """Open one ticket per finding of REPORT (key: the reviewer's).

        Example:

          $ scitex-agentic-journal tickets open-findings report.json --hub https://hub.example --project me/paper --key-file reviewer.key --dry-run
        """
        try:
            data = ex.load_document(report, ex.REPORT)
            hub = _connect(hub_url, project, key_file)
            plan = ex.plan_findings(
                data["findings"], hub.list(), paper=data.get("paper"), version=version
            )
            _run(hub, plan, dry_run=dry_run, assume_yes=assume_yes)
        except ex.ExchangeError as exc:
            raise click.ClickException(str(exc)) from exc

    @tickets.command(name="post-answers")
    @click.argument("answers", type=click.Path(exists=True, dir_okay=False))
    @_posting
    def post_answers(answers, hub_url, project, key_file, dry_run, assume_yes):
        """Reply with the authors' ANSWERS (key: the authors').

        Example:

          $ scitex-agentic-journal tickets post-answers answers.json --hub https://hub.example --project me/paper --key-file author.key --dry-run
        """
        try:
            data = ex.load_document(answers, ex.ANSWERS)
            hub = _connect(hub_url, project, key_file)
            plan = ex.plan_answers(data, hub.list())
            _run(hub, plan, dry_run=dry_run, assume_yes=assume_yes)
        except ex.ExchangeError as exc:
            raise click.ClickException(str(exc)) from exc

    @tickets.command(name="post-verdicts")
    @click.argument("verdicts", type=click.Path(exists=True, dir_okay=False))
    @click.option(
        "--version", "version", default="", help="Commit of the paper that was read."
    )
    @_posting
    def post_verdicts(
        verdicts, version, hub_url, project, key_file, dry_run, assume_yes
    ):
        """Reply with the reviewer's VERDICTS and close what is settled.

        New findings of the same file become new tickets. The key has to be
        the one that opened the tickets.

        Example:

          $ scitex-agentic-journal tickets post-verdicts verdicts.json --hub https://hub.example --project me/paper --key-file reviewer.key --dry-run
        """
        try:
            data = ex.load_document(verdicts, ex.VERDICTS)
            hub = _connect(hub_url, project, key_file)
            now = hub.list()
            plan = ex.plan_verdicts(data, now) + ex.plan_findings(
                ex.new_findings(data), now, paper=data.get("paper"), version=version
            )
            _run(hub, plan, dry_run=dry_run, assume_yes=assume_yes)
        except ex.ExchangeError as exc:
            raise click.ClickException(str(exc)) from exc

    @tickets.command(name="export")
    @click.argument("out", type=click.Path(dir_okay=False))
    @click.option(
        "--dry-run", is_flag=True, help="Count the tickets and write nothing."
    )
    @click.option(
        "--yes", "-y", "assume_yes", is_flag=True, help="Replace OUT if it exists."
    )
    @_connection
    def export(out, hub_url, project, key_file, dry_run, assume_yes):
        """Write every ticket with its replies to OUT, to keep the history.

        An existing file is replaced only with --yes.

        Example:

          $ scitex-agentic-journal tickets export tickets.json --hub https://hub.example --project me/paper --key-file reviewer.key
        """
        if Path(out).exists() and not (assume_yes or dry_run):
            raise click.UsageError(f"{out} exists. Add --yes to replace it.")

        def render():
            nonlocal rows
            rows = _connect(hub_url, project, key_file).list()
            rows.sort(key=lambda row: row["number"])
            return (
                json.dumps(
                    {"project": project, "tickets": rows}, indent=2, ensure_ascii=False
                )
                + "\n"
            )

        rows = []
        try:
            if dry_run:
                render()
                click.echo(f"{len(rows)} tickets to write to {out}")
                return
            save_output(Path(out), render, replace=assume_yes)
        except (ex.ExchangeError, RecordError, OSError) as exc:
            raise click.ClickException(str(exc)) from exc
        click.echo(f"{len(rows)} tickets written to {out}")

    @tickets.command(name="export-reviewer")
    @click.argument("out", type=click.Path())
    @click.option(
        "--criteria",
        default=_reviewer.DEFAULT_CRITERIA,
        show_default=True,
        type=click.Choice(_reviewer.list_criteria()),
        help="What the paper is judged by.",
    )
    @click.option(
        "--language",
        default=_reviewer.DEFAULT_LANGUAGE,
        show_default=True,
        help="Language of the report for people.",
    )
    @click.option("--dry-run", is_flag=True, help="Show the files and write nothing.")
    @click.option("--yes", "-y", "assume_yes", is_flag=True, help="Write the files.")
    def export_reviewer(out, criteria, language, dry_run, assume_yes):
        """Write the reviewer agent to the new folder OUT: role, criteria, checks.

        Plain files for the agent runner of your choice. Use it only for papers
        whose authors asked for the review.

        Example:

          $ scitex-agentic-journal tickets export-reviewer paper-reviewer --criteria nature --yes
        """
        try:
            files = _reviewer.export_reviewer(
                out,
                criteria=criteria,
                language=language,
                dry_run=dry_run or not assume_yes,
            )
        except (_reviewer.ReviewerError, RecordError, OSError) as exc:
            raise click.ClickException(str(exc)) from exc
        for name in files:
            click.echo(name)
        if not dry_run and not assume_yes:
            raise click.ClickException("nothing was written; add --yes to write")

    @tickets.command(name="prepare-inputs")
    @click.argument("out", type=click.Path())
    @click.argument("paper", type=click.Path(exists=True, dir_okay=False))
    @click.option(
        "--supplement",
        type=click.Path(exists=True, dir_okay=False),
        help="Supplement, PDF.",
    )
    @click.option(
        "--live-paper",
        type=click.Path(exists=True, file_okay=False),
        help="Live Paper bundle; its claims and evidence report are taken.",
    )
    @click.option(
        "--previous",
        type=click.Path(exists=True, dir_okay=False),
        help="Report on the version before, or the file of prepare-round.",
    )
    @click.option(
        "--answers",
        type=click.Path(exists=True, dir_okay=False),
        help="The authors' answers.",
    )
    @click.option(
        "--project",
        type=click.Path(exists=True, file_okay=False),
        help="Git repository of the paper; its last commit is scanned and copied.",
    )
    @click.option(
        "--accept-finding",
        "accepted",
        multiple=True,
        help="A finding of the scan that a person has looked at, as path:rule:line.",
    )
    @click.option(
        "--task-file",
        type=click.Path(dir_okay=False),
        help="Also write the task for the agent here.",
    )
    def prepare_inputs(
        out,
        paper,
        supplement,
        live_paper,
        previous,
        answers,
        project,
        accepted,
        task_file,
    ):
        """Write the folder OUT that a closed reviewer reads for PAPER.

        Use a new OUT. With --task-file, an identical retry can finish a
        missing task after verifying all inputs. With --answers the reading judges the answers;
        without, it is a new review.

        Example:

          $ scitex-agentic-journal tickets prepare-inputs inputs paper.pdf --task-file task.md
        """
        if task_file and Path(task_file).resolve().is_relative_to(Path(out).resolve()):
            raise click.ClickException("Choose a task file outside the inputs folder.")
        if task_file and Path(task_file).exists() and not Path(out).exists():
            raise click.ClickException(
                f"{task_file} exists already. Inspect it or use a new task file."
            )
        try:
            reading = ex.prepare_inputs(
                out,
                paper,
                supplement=supplement,
                live_paper=live_paper,
                previous=previous,
                answers=answers,
                project=project,
                accepted=accepted,
                resume=bool(task_file),
            )
        except (ex.ExchangeError, RecordError, OSError) as exc:
            raise click.ClickException(str(exc)) from exc
        if task_file:
            try:
                save_output(
                    Path(task_file), lambda: reading.task, replace=False, reuse=True
                )
            except (RecordError, OSError) as exc:
                raise click.ClickException(
                    f"Keep {out}. Choose new input and task paths to retry: {exc}"
                ) from exc
        code = [name for name in reading.files if name.startswith("project/")]
        for name, digest in reading.files.items():
            if name not in code:
                click.echo(f"{digest}  {name}")
        if code:
            click.echo(f"{reading.commit}  project/ ({len(code)} files)")
        click.echo(f"{reading.kind}: expects {', '.join(reading.expected)}")

    @tickets.command(name="validate-report")
    @click.argument("report", type=click.Path(exists=True, dir_okay=False))
    @click.argument("paper", type=click.Path(exists=True, dir_okay=False))
    @click.argument("more", nargs=-1, type=click.Path(exists=True, dir_okay=False))
    def validate_report(report, paper, more):
        """Check a review REPORT against PAPER: form, version, every quote.

        MORE are further PDFs the reviewer read, such as the supplement. This
        does not say whether a finding is right. Nothing is posted.

        Example:

          $ scitex-agentic-journal tickets validate-report report.json paper.pdf supplement.pdf
        """
        try:
            data = ex.load_document(report, ex.REPORT)
            problems = ex.report_problems(data, *ex.read_paper(paper, *more))
        except ex.ExchangeError as exc:
            raise click.ClickException(str(exc)) from exc
        _report(problems)

    @tickets.command(name="validate-verdicts")
    @click.argument("verdicts", type=click.Path(exists=True, dir_okay=False))
    @click.argument("answers", type=click.Path(exists=True, dir_okay=False))
    @click.argument("previous", type=click.Path(exists=True, dir_okay=False))
    @click.argument("paper", type=click.Path(exists=True, dir_okay=False))
    @click.argument("more", nargs=-1, type=click.Path(exists=True, dir_okay=False))
    def validate_verdicts(verdicts, answers, previous, paper, more):
        """Check VERDICTS on the authors' ANSWERS to the PREVIOUS review.

        One verdict for each finding, about this version of PAPER, and every
        quote is in it. Nothing is posted.

        Example:

          $ scitex-agentic-journal tickets validate-verdicts verdicts.json answers.json \\
              previous-review.json paper.pdf supplement.pdf
        """
        try:
            problems = ex.verdict_problems(
                ex.load_document(verdicts, ex.VERDICTS),
                ex.load_document(answers, ex.ANSWERS),
                ex.load_document(previous, ex.REPORT),
                *ex.read_paper(paper, *more),
            )
        except ex.ExchangeError as exc:
            raise click.ClickException(str(exc)) from exc
        _report(problems)

    @tickets.command(name="prepare-round")
    @click.argument("previous", type=click.Path(exists=True, dir_okay=False))
    @click.argument("verdicts", type=click.Path(exists=True, dir_okay=False))
    @click.argument("out", type=click.Path(dir_okay=False))
    def prepare_round(previous, verdicts, out):
        """Write the reviewer's next input to OUT: the findings still open.

        Example:

          $ scitex-agentic-journal tickets prepare-round report.json verdicts.json previous-review.json
        """

        def render():
            nonlocal data
            data = ex.next_review(
                ex.load_document(previous, ex.REPORT),
                ex.load_document(verdicts, ex.VERDICTS),
            )
            return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

        data = {}
        try:
            save_output(Path(out), render)
        except (ex.ExchangeError, RecordError, OSError) as exc:
            raise click.ClickException(str(exc)) from exc
        click.echo(f"{len(data['findings'])} open findings written to {out}")


# EOF
