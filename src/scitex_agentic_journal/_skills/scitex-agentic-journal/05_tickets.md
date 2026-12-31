---
description: |
  [TOPIC] Review tickets
  [DETAILS] Prepare files offline and preview Hub changes.
tags: [scitex-agentic-journal-tickets]
---

# Review tickets

## `tickets` group: a reviewer and the authors discuss a paper

A reviewer can work offline with files. Run the Hub commands separately
from an environment with network access.

### Local files

These examples assume the named PDFs and review files are available.
Use new paths for the reviewer, input folder and task file.

```bash
scitex-agentic-journal tickets export-reviewer paper-reviewer --criteria default --language en --yes
scitex-agentic-journal tickets prepare-inputs inputs paper.pdf --supplement supplement.pdf --task-file task.md
scitex-agentic-journal tickets validate-report report.json paper.pdf supplement.pdf
scitex-agentic-journal tickets validate-verdicts verdicts.json answers.json previous-review.json paper.pdf
scitex-agentic-journal tickets prepare-round previous-review.json verdicts.json next-review.json
```

Use a fresh output name for `prepare-round`. It overwrites an existing
file. Keep `previous-review.json` as the input for this round.

### Preview Hub changes

Each command below still contacts the Hub to read existing tickets.
Replace the example address and project with your own. A preview posts
nothing, so answers and verdicts need tickets that already exist.

```bash
hub=(--hub https://hub.example --project owner/paper)
scitex-agentic-journal tickets open-findings report.json "${hub[@]}" --key-file reviewer.key --dry-run
scitex-agentic-journal tickets post-answers answers.json "${hub[@]}" --key-file author.key --dry-run
scitex-agentic-journal tickets post-verdicts verdicts.json "${hub[@]}" --key-file reviewer.key --dry-run
scitex-agentic-journal tickets export tickets.json "${hub[@]}" --key-file reviewer.key --dry-run
```

For a posting command, check the plan and replace `--dry-run` with
`--yes` only when ready to post. For `export`, remove `--dry-run` to
write a new file. Replacing an existing export also requires `--yes`.

### Review formats and posting rules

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
