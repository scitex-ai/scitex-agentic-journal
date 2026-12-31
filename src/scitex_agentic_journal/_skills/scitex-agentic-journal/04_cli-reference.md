---
description: |
  [TOPIC] CLI reference
  [DETAILS] Every top-level subcommand the `scitex-agentic-journal` console script exposes — submit / review / decide / publish + skills + mcp + list-python-apis + shell-completion.
tags: [scitex-agentic-journal-cli-reference]
---

# CLI Reference

Run `scitex-agentic-journal --help-recursive` for every command.

## Global

```bash
scitex-agentic-journal --version          # vX.Y.Z token (PS-203)
scitex-agentic-journal --help             # top-level help epilog
scitex-agentic-journal --help-recursive   # every subcommand's help
scitex-agentic-journal --json             # inspect the command tree
scitex-agentic-journal --json skills list # list bundled skills as JSON
```

For JSON results, check the command's own `--help` for `--json`.
For example, `skills list --json` and `--json skills list` return the
same object. The older top-level `submit` command produces text.

In a script, run `scitex-agentic-journal --json` without a command.
Follow `subcommands` to the command you want and look for `--json` in
the `opts` of its `params` entries.

Settings are environment variables: [20_env-vars.md](20_env-vars.md).

## Submission and review

For new submissions use [the bundle workflow](17_contract-submission.md).
Use `reviews ingest` to file an existing report against a saved preprint.

### Legacy test submission

Use a test folder with [bundle.yaml](11_submission-bundle.md). The first
command runs Gate-1 checks. Replace `SUBMISSION_ID` with its `sub_` ID.

```bash
scitex-agentic-journal submit ./paper/
```

Only run the next command on a test submission. The default adapter
writes a placeholder and never replaces an existing `review.json`. No model
runs. The test ends here because `decide` rejects this record.

```bash
scitex-agentic-journal review SUBMISSION_ID
```

### Legacy records with a live review

The following command requires a live `review.json` for a legacy
submission. The bundled adapters cannot produce one. Reports filed by
`reviews ingest` are stored separately. See [review and decision
requirements](13_review-and-decision.md).

```bash
scitex-agentic-journal decide SUBMISSION_ID
```

For an accepted submission with a saved persistent ID and matching
records, preview the [local handoff](14_publish-handoff.md).

```bash
scitex-agentic-journal publish SUBMISSION_ID --dry-run
```

Keep `--dry-run` for a preview. Otherwise the default port writes or
replaces `bundle.json` without prompting, even if you omit `--yes`.

[Review tickets](05_tickets.md) — Prepare files offline and preview Hub changes.

## `skills` group (§1a)

```bash
scitex-agentic-journal skills list                    # list bundled .md leaves
scitex-agentic-journal skills list --json             # JSON envelope
scitex-agentic-journal skills get SKILL               # print SKILL.md
scitex-agentic-journal skills get 01_installation     # print one leaf
scitex-agentic-journal skills get 12_gate1-checks --json
scitex-agentic-journal skills install --dry-run       # preview the default destination
scitex-agentic-journal skills install                 # copy the bundle
```

The default is `~/.claude/skills/scitex-agentic-journal/`. Set
`SCITEX_AGENTIC_JOURNAL_SKILLS_DEST` to change it. For a local copy,
`--dest` overrides both settings and puts `SKILL.md` directly in the
directory you name.

```bash
scitex-agentic-journal skills install --dest ./journal-skills --dry-run
scitex-agentic-journal skills install --dest ./journal-skills
```

To update a non-empty directory, preview the files first. Use `--force`
or `--yes` only if you want to replace matching files. Other files stay
in place.

```bash
scitex-agentic-journal skills install --dest ./journal-skills --force
```

[MCP and Python API discovery](06_discovery.md) — List tools, schemas and Python entry points.

## Shell completion

Choose your shell. The first two examples preview the installation path.
The third prints the completion script. None writes a file.

```bash
scitex-agentic-journal install-shell-completion --shell bash --dry-run
scitex-agentic-journal install-shell-completion --shell zsh --dry-run
scitex-agentic-journal print-shell-completion --shell fish
```

To install, remove `--dry-run` from the command for your shell. The
installer can write the completion file without prompting. If the
completion helper cannot load, both commands remain visible in help
but fail with exit code 1. Check that `scitex-dev` is installed and
importable in the same Python environment as the journal.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | The command succeeded. |
| 1 | A check failed or the command could not complete. |
| 2 | The command line was invalid, for example a required argument was missing. |

Check the process exit code before choosing which JSON fields to read.
Omitting `BUNDLE_DIR` from any of the three commands below gives exit
code 2. For example, `bundle validate --json` prints `error` and
`exit_code` on standard output (stdout). Without `--json`, the usage
message goes to standard error (stderr).

If you supply a path that does not exist, the commands differ.

| Command | Exit code | What happened |
|---|---|---|
| `bundle seal` | 2 | The command needs an existing directory to update its manifest. |
| `bundle validate` | 1 | Validation reports `not-a-directory` in `findings` with `ok: false`. |
| `bundle submit` | 1 | Validation stopped the submission before a record was created. |

Check the path relative to your current working directory. Point the
command at the folder containing `submission.json`. If you supplied the
path to the manifest itself, use its parent directory instead.

If the directory exists but validation reports `missing-file` with
`path` set to `submission.json`, look for the manifest directly inside
the selected directory. For example, if it is at `./draft/submission.json`,
run `bundle validate ./draft --json` from the parent directory.
If you have no manifest yet, follow the [bundle guide](17_contract-submission.md)
to create one. `bundle seal` updates an existing manifest.

For commands that support `--json`, keep stdout and stderr separate so
diagnostic text cannot corrupt the JSON you parse.

| Command | What to inspect |
|---|---|
| `bundle validate` | Exit 1: read `findings` and correct the bundle. Exit 2: read `error` and correct the command. Both return `ok: false`. |
| `admission evaluate` | If `admitted` is false, read `blocking` and the reasons in `checks`. |
| `admission show` or `preprint show` | If a record is missing, read `error` and `exit_code`. Check the submission ID and whether the step ran. |

When a required check fails, `admission evaluate` exits with code 1
and returns the admission report. In that report, `admitted` is `false`.
Reading the same report with `admission show` exits with code 0 because
the lookup succeeded. In a script, proceed to preprint creation only
when the lookup succeeds and the JSON field `admitted` is `true`.

The two examples below only read local files. Replace the example ID
with your own. Running `admission evaluate` requires network access.

```bash
scitex-agentic-journal bundle validate ./submission --json
scitex-agentic-journal admission show aj-0123456789abcdef --json
```

For a failed `bundle submit`, run `bundle validate` on the same folder
to inspect the input. A valid folder can still fail to submit if a
stored record is inconsistent. Read the error before retrying.
If the error names a missing `intake.json`, keep the saved files intact.
Ask the journal administrator to recover the original receipt and verify
the saved copy before retrying. Validating the input alone cannot restore
the receipt.

Without `--json`, validation findings appear on stdout and missing
record errors go to standard error (stderr). A missing skill follows
the same error convention. With `skills get NAME --json`, look for
`ok: false`, `error` and `exit_code` on stdout. The legacy `submit`
command reports Gate-1 failures on stderr.

For `bundle` commands, see [submission.json](17_contract-submission.md).
For legacy `submit`, see [bundle.yaml](11_submission-bundle.md) and
[Gate-1 checks](12_gate1-checks.md).
