---
description: |
  [TOPIC] Filing reviews and interpreting legacy decisions
  [DETAILS] How to identify a report's source, who decides, and which records the legacy rule engine accepts.
tags: [scitex-agentic-journal-review-and-decision]
---

# Review reports and editorial decisions

## New submissions

`reviews ingest` files an existing report and its source against an
`aj-` submission. It does not run a reviewer. Both CLI channels record
`verified_by_journal: false` for the declared source. See
[the submission guide](17_contract-submission.md) for the input files.

Label an AI review as such. A human editor reads the paper and forms
an independent view before consulting AI findings. The human editor
makes the final decision. The CLI does not enforce this reading order.

## Legacy submissions

The legacy `review` command defaults to a placeholder. The bundled
adapters do not call a live reviewer. The legacy `decide` command
reads `review.json` for that submission and rejects placeholders.
It does not read the reports filed by `reviews ingest`.

### Gate-2 review

Use a test submission only. Replace `SUBMISSION_ID` with the `sub_` ID
printed after `GATE-1 PASS submission_id=` by the legacy `submit` command.
Keep the same journal home. This example writes a placeholder next to
`gate1.json` and never replaces an existing `review.json`. If that file
already exists, inspect it or use a fresh test submission.

```bash
scitex-agentic-journal review SUBMISSION_ID --adapter local
```

Here `REVIEW DONE` means the placeholder was saved. No AI model ran.
In `review.json`, `record.adapter_mode` is `stub`. The placeholder cannot
be used for a decision.

| Adapter | What it does |
|---|---|
| `local`, `local-deterministic` | writes a placeholder record; no model runs, it is not a review |
| `qwen`, `qwen-stub`, `qwen-self-hosted` | stub, raises `NotImplementedError` |

A review record has four parts:

| Part | Content |
|---|---|
| `reproducibility` | `passed`, `sandbox_image`, `notes` |
| `claim_verify` | ids of green, yellow and red claims |
| `novelty` | `overlap_score` (0 = novel, 1 = redundant), DOIs of the nearest papers |
| `methodology` | criticisms, each with severity (`none`, `minor`, `major`, `fatal`), section and note |

The prompts are versioned under `_review/prompts/v1/`, and the record names the
version it used. To plug in a real reviewer, implement the `ReviewerAdapter`
protocol with `mode = "live"` and pass it to `ReviewRunner`.

### Gate-3 decision

Use this command only for a legacy submission with an existing live
review. Skip it if you ran the placeholder example above.

```bash
scitex-agentic-journal decide SUBMISSION_ID
```

The legacy engine computes a verdict using `_decide/rules/v1.yaml`.
Its output records the rule results. It does not record human approval.

On success, the CLI prints `DECISION submission_id=...` and the verdict.
It saves `decision.json` beside `review.json`. If the CLI cannot confirm
the save, check free space and write access. The file may contain an
earlier decision or the new one. Before relying on it, compare its
`submission_id` and `written_at_utc` with the ID and time of your attempt.
Check the review and submission files before retrying.

| Verdict | When |
|---|---|
| `reject` | a fatal criticism, or reproducibility failed, or no green claim |
| `revise` | otherwise, a major criticism, or a red claim, or overlap at or above 0.7 |
| `accept` | none of the above |

`decide` needs a review with `adapter_mode` `live`; for any other record it
raises `NoRealReviewError`. The `DecisionRecord` keeps the verdict, the rules
version, every rule result and the hash of the review it used.

The `record.made_on` field in `decision.json` holds hashes of the submission
files, `review.json` and `gate1.json`. Minting an ID and publishing require
all three to match. When `gate1.json` contains `assets_sha256`, `decide`
also checks the files against that original hash. Submit changed files as
a new submission and obtain a review for that version.

### Limits of the legacy commands

- The legacy rule engine provides no manual override. Authors can submit again.
- No DOI and no rendering: see [14_publish-handoff.md](14_publish-handoff.md).
