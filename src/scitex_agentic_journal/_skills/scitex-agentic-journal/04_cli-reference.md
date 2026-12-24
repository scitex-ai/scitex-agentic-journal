---
description: |
  [TOPIC] CLI reference
  [DETAILS] Every top-level subcommand the `scitex-agentic-journal` console script exposes — submit / review / decide / publish + skills + mcp + list-python-apis + shell-completion.
tags: [scitex-agentic-journal-cli-reference]
---

# CLI Reference

Authoritative list of commands shipped by the `scitex-agentic-journal`
entry point declared in `[project.scripts]`. Run `--help-recursive`
to print the full subcommand tree in one call.

## Global

```bash
scitex-agentic-journal --version          # vX.Y.Z token (PS-203)
scitex-agentic-journal --help             # top-level help epilog
scitex-agentic-journal --help-recursive   # every subcommand's help
scitex-agentic-journal --json <subcmd>    # machine-readable output
```

Settings are environment variables: [20_env-vars.md](20_env-vars.md).

## Pipeline subcommands

```bash
scitex-agentic-journal submit  ./paper/        # Gate-1 checks; prints the submission id
scitex-agentic-journal review  SUBMISSION_ID   # write a review record
scitex-agentic-journal decide  SUBMISSION_ID   # apply the editorial rules
scitex-agentic-journal publish SUBMISSION_ID --dry-run   # or --yes
```

`review` has only a placeholder adapter, and `decide` refuses its records:
[13_review-and-decision.md](13_review-and-decision.md). New submissions should
use `bundle`, `admission`, `preprint` and `reviews`:
[17_contract-submission.md](17_contract-submission.md).

## `tickets` group: a reviewer and the authors discuss a paper

The reviewer may be sealed (no network): it reads and writes files, and these
commands carry them to the Hub's review tickets and back.

```bash
scitex-agentic-journal tickets export-reviewer paper-reviewer --criteria default --language en --yes
scitex-agentic-journal tickets prepare-inputs inputs paper.pdf --supplement supplement.pdf --task-file task.md
scitex-agentic-journal tickets validate-report report.json paper.pdf supplement.pdf
scitex-agentic-journal tickets validate-verdicts verdicts.json answers.json previous-review.json paper.pdf
C="--hub https://hub.example --project owner/paper"
scitex-agentic-journal tickets open-findings report.json   $C --key-file reviewer.key --dry-run
scitex-agentic-journal tickets post-answers  answers.json  $C --key-file author.key --yes
scitex-agentic-journal tickets post-verdicts verdicts.json $C --key-file reviewer.key --yes
scitex-agentic-journal tickets prepare-round report.json verdicts.json previous-review.json
scitex-agentic-journal tickets export        tickets.json  $C --key-file reviewer.key
```

- Formats: `paper-review/0.2`, `paper-review-answers/0.1`, `paper-review-verdicts/0.1`.
- `export-reviewer` writes the reviewer agent as plain files: role (`AGENTS.md`), criteria (`default`, `nature`), procedure and checks. Start it with an agent runner that closes the network.
- `prepare-inputs` writes the folder a closed reviewer reads, for example with `sac sandbox exec-agent --input`. It refuses answers about another version of the paper and answers that leave a finding out.
- `prepare-inputs --project REPO` adds the last commit of the authors' repository. It refuses if gitleaks finds something that looks like a secret; settings, ignore files and comments inside the project do not count. `--accept-finding path:rule:line` lets one pass after a person has looked at it. Needs `gitleaks`.
- The two `validate-` commands need no Hub. They check the form, the paper's SHA-256 and that every quote is in the PDFs (needs `pdftotext`); exit 1 lists what is wrong. They do not say whether a finding is right.
- Each key needs the scopes `hub:reviews:write`, `hub:review-replies:write` and `hub:users:read`.
- Only the account that opened a ticket can post a verdict on it. `resolved` and `withdrawn` close it.
- After two rounds without agreement the ticket says "Needs a person" and stays open.
- A fatal or major finding that the authors refused to act on also stays open for a person, even if the reviewer accepts the reason: that judgement can differ from run to run. The same holds for every new finding (`N…`) that a correction caused, whatever its severity.
- Posting the same file again adds nothing.
- When the Hub answers 429 (too many requests), a command waits as long as the Hub asks and tries again, up to four times. If the Hub asks for more than 2 minutes, the command stops and says when to try again; then run it again.

## `skills` group (§1a)

```bash
scitex-agentic-journal skills list                    # list bundled .md leaves
scitex-agentic-journal skills list --json             # JSON envelope
scitex-agentic-journal skills get SKILL               # print SKILL.md
scitex-agentic-journal skills get 01_installation     # print one leaf
scitex-agentic-journal skills get 12_gate1-checks --json
scitex-agentic-journal skills install                 # copy bundle to ~/.claude/skills/scitex-agentic-journal/
scitex-agentic-journal skills install --dest /path    # custom destination
scitex-agentic-journal skills install --dry-run       # preview
scitex-agentic-journal skills install --force         # overwrite non-empty dest
```

`skills install` honours `$SCITEX_AGENTIC_JOURNAL_SKILLS_DEST` if
set. The bundle is resolved via `importlib.resources` so works
identically from a checkout (`pip install -e .`) and from a wheel.

## `mcp` group

```bash
scitex-agentic-journal mcp list-tools            # the tools that are served
scitex-agentic-journal mcp list-tools --json
```

The list needs the `[mcp]` extra and holds `aj_get_submission`, which reads one
submission of the local archive. Planned tools are not listed. There is no MCP
launch CLI.
See [31_mcp-and-agents.md](31_mcp-and-agents.md).

## Python API discovery

```bash
scitex-agentic-journal list-python-apis    # enumerates the public Python API
```

## Shell completion

```bash
scitex-agentic-journal install-shell-completion --shell bash --dry-run
scitex-agentic-journal install-shell-completion --shell zsh --yes
scitex-agentic-journal print-shell-completion --shell fish
```

These wire through `scitex_dev._cli._completion.attach_shell_completion`
when `scitex-dev` is importable; otherwise they degrade to stubs
that keep the command surface present so agents introspecting the
CLI don't see commands disappear.

## Exit codes

| Code | Meaning |
|---|---|
| 0  | Success (or Gate-1 PASS) |
| 1  | Gate failure — see stderr for the structured `GateFailure` reason + detail |
| 2  | Click usage error (unknown flag, bad arg) |

See [11_submission-bundle.md](11_submission-bundle.md) for the
input shape, and [12_gate1-checks.md](12_gate1-checks.md) for the
per-check error vocabulary.
