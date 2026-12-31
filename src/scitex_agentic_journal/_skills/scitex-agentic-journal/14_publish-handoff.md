---
description: |
  [TOPIC] Gate-4 persistent ID + publish hand-off
  [DETAILS] Mint an ID (internal, Zenodo sandbox, Zenodo) and write the bundle for scitex-live-paper.
tags: [scitex-agentic-journal-publish-handoff]
---

# Gate-4 persistent ID + publish hand-off

Only a submission with the verdict `accept` gets a persistent ID and can be
published. The decision must still fit: if the submission's files, the review or
the gate record changed after it, or if it was made by an earlier version and does
not name them, minting raises `MintLoadError` and `publish` refuses.

- If you changed the manuscript or Clew project by accident, restore the
  original files and check the preview again.
- For an intentional change, submit the revision as a new submission and
  obtain a new review before running `decide` on the new ID. When
  `gate1.json` contains `assets_sha256`, the old ID still refers to the
  original files. Repeating `decide` on that ID cannot accept changed files.
- If only the review changed, verify that it covers the same files before
  running `scitex-agentic-journal decide SUBMISSION_ID` again.

## 1. Mint a persistent ID (Python only)

```python
from scitex_agentic_journal._publish import mint_for_submission, persist_persistent_id

pid = mint_for_submission(submission_id, backend="internal")
persist_persistent_id(submission_id, pid)
```

The date in the ID is that of the decision, read from `decision.json`. A decision
without a valid time is refused.

| Backend | What it does |
|---|---|
| `internal` (default) | makes `scitex-aj-{YYYYMMDD}-{slug}-{hash6}`; needs no network |
| `zenodo-sandbox` | test DOI at the Zenodo sandbox; needs `SCITEX_AJ_ZENODO_SANDBOX_TOKEN` |
| `zenodo` | **real, permanent DOI**; needs `SCITEX_AJ_ZENODO_TOKEN` |
| `jalc`, `crossref` | stubs, raise `NotImplementedError` |

An unknown backend raises `UnknownBackendError`; nothing falls back to
`internal` silently.

## 2. Preview the handoff

Replace `SUBMISSION_ID` with the ID of an accepted legacy submission.
The preview needs the same records as the handoff, including the stored
persistent ID.

```bash
scitex-agentic-journal publish SUBMISSION_ID --dry-run
```

A successful preview prints `DRY-RUN publish` and the bundle details.
It leaves any existing bundle untouched, even with `--yes`.

## 3. Write a local handoff

Omit `--dry-run` only when you intend to write the file. The default
`local-filesystem` port creates or replaces
`$SCITEX_AGENTIC_JOURNAL_HOME/published/SUBMISSION_ID/bundle.json`
without prompting. The optional `--yes` flag has no effect.

The port writes the complete file before replacing the previous one.
The new file is private to the account that wrote it, even if the old
file allowed group access. Open the local URL with that account.

A preview checks the input records only. If the command cannot confirm
the save, check the destination, free space and write access. An error
can occur after replacement. Compare the saved file with the preview
before retrying to see whether it already contains the expected bundle.

The file names the submission, persistent ID, manuscript folder and
hashes of the review and decision records. The reported `viewer_url`
is a local file URL. A local handoff does not put the paper online.
The `remote-stub` port returns an error on an actual transfer attempt.

## What this stage does not do

- For `revise` and `reject` it publishes nothing and sends no message.
- It does not retract papers.
