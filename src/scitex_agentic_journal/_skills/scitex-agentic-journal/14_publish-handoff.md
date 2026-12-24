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
not name them, minting raises `MintLoadError` and `publish` refuses. The message
says what to run, mostly `scitex-agentic-journal decide SUBMISSION_ID` again;
there is no option to skip this.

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

## 2. Hand off

```bash
scitex-agentic-journal publish SUBMISSION_ID --dry-run
scitex-agentic-journal publish SUBMISSION_ID --yes
```

`--port local-filesystem` (default) writes
`$SCITEX_AGENTIC_JOURNAL_HOME/published/SUBMISSION_ID/bundle.json`. The file
names the submission, the persistent ID, the manuscript folder and the hashes of
the review and decision records. `--port remote-stub` raises
`NotImplementedError`.

This package does not render or host the paper: that is `scitex-live-paper`.

## What this stage does not do

- For `revise` and `reject` it publishes nothing and sends no message.
- It does not retract papers.
