# Examples

For a new submission, start with the [local validation example](../src/scitex_agentic_journal/_skills/scitex-agentic-journal/02_quick-start.md).
It checks a sample from the source checkout without submitting it.

The examples below use the legacy `bundle.yaml` workflow. The ORCID
and repository checks require network access. The Clew example needs
a prepared project and the Clew CLI. The two shell scripts in this
directory cover the ORCID and repository checks.

## Gate-1 ORCID resolvability check (issue #2)

```python
from scitex_agentic_journal._gate1 import verify_orcid, GateFailure

try:
    rec = verify_orcid("0000-0002-1825-0097")
    print(rec.display_name, "->", rec.orcid_id)
except GateFailure as fail:
    print(fail)
```

## Gate-1 code-repo cloneability (issue #3)

```python
from scitex_agentic_journal._gate1 import cloned_code_repo, GateFailure

try:
    with cloned_code_repo(
        "https://github.com/octocat/Hello-World.git"
    ) as repo:
        print("HEAD at", repo.head_commit, "—", repo.head_subject)
except GateFailure as fail:
    print(fail)
```

## Gate-1 Clew-DAG verification (issue #4)

This checks only the Clew project in `./paper/`. It does not submit the
paper. One verified run can pass this check even if other runs are
unverified.

```python
from pathlib import Path
from scitex_agentic_journal._gate1 import verify_clew_dag, GateFailure

try:
    result = verify_clew_dag(Path("./paper"))
    print("Verified IDs:", list(result.green_claims))
    print("Unverified IDs:", list(result.red_claims))
except GateFailure as fail:
    print(fail)
```

## Submit a legacy bundle

Prepare `./paper/` using the [legacy bundle guide](../src/scitex_agentic_journal/_skills/scitex-agentic-journal/11_submission-bundle.md).
The command checks the ORCID iD, repository and Clew project. On success
it saves the result in
`$SCITEX_AGENTIC_JOURNAL_HOME/submissions/<submission-id>/gate1.json`.
The default journal home is `~/.scitex/agentic-journal`.

```bash
scitex-agentic-journal submit ./paper/
```

On success, copy the `sub_` ID from the `GATE-1 PASS` line. Keep the original
manuscript and Clew folders in place for review.

If the command fails, read the error on stderr.

- For a manifest error, check `paper/bundle.yaml`. For `GATE-1 FAIL`, check
  the step named in brackets.
- For `Could not confirm submission storage`, check free space and write
  access. [Look for a saved record](../src/scitex_agentic_journal/_skills/scitex-agentic-journal/12_gate1-checks.md#finding-the-saved-record)
  before retrying. A second submission can create a duplicate.

## See why a placeholder cannot lead to acceptance

Use a fresh test submission. Replace the example ID in both commands
with the ID from the previous step.

```bash
scitex-agentic-journal review sub_2026_06_13_abc123
scitex-agentic-journal decide sub_2026_06_13_abc123
```

1. The default `local` adapter writes a placeholder to `review.json`.
   The output includes `REVIEW DONE` and `adapter=local-deterministic`.
   The terminal also shows `Test placeholder saved. No AI model ran.`
   on standard error.
2. **Expect the second command to exit with code 1.** It reports that
   a decision needs a real review. It writes no `decision.json`.

The example ends here. The legacy rule engine requires a review from
a live adapter. Its verdict records the rule results. A human editor
makes the final editorial decision. See [review and decision](../src/scitex_agentic_journal/_skills/scitex-agentic-journal/13_review-and-decision.md).

## Preview a handoff for an already accepted submission

This independent example requires an existing legacy submission with
a current acceptance decision and a stored persistent identifier.
Replace `SUBMISSION_ID` with that submission's ID.

```bash
scitex-agentic-journal publish SUBMISSION_ID --dry-run
```

The preview prints `DRY-RUN publish` followed by the bundle details.
It does not write the handoff file. **Keep `--dry-run` for a preview.**
Without it, the default port writes
`$SCITEX_AGENTIC_JOURNAL_HOME/published/<id>/bundle.json` without a
confirmation prompt, even if you omit `--yes`. This local file does
not make the paper publicly accessible.

## CLI smoke

```console
$ scitex-agentic-journal --version
scitex-agentic-journal, version <X.Y.Z>
$ scitex-agentic-journal --help
Usage: scitex-agentic-journal [OPTIONS] COMMAND [ARGS]...
$ scitex-agentic-journal --help-recursive
# (prints --help for every subcommand of the tree)
```
