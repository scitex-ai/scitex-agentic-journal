---
description: |
  [TOPIC] Gate-2 AI review + Gate-3 editorial decision
  [DETAILS] The four parts of a review record, the adapters that exist, and the rule-based accept/revise/reject engine.
tags: [scitex-agentic-journal-review-and-decision]
---

# AI review (gate-2) + editorial decision (gate-3)

The code runs from end to end, but **this package ships no adapter that calls a
real reviewer**. `decide` refuses placeholder reviews, so the `review` → `decide`
path cannot accept a paper today. Reviews written elsewhere come in through
`scitex-agentic-journal reviews ingest`: see
[17_contract-submission.md](17_contract-submission.md).

## Gate-2: review

```bash
scitex-agentic-journal review SUBMISSION_ID --adapter local
```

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

## Gate-3: decision

```bash
scitex-agentic-journal decide SUBMISSION_ID
```

Rules decide, not a model. They live in `_decide/rules/v1.yaml`:

| Verdict | When |
|---|---|
| `reject` | a fatal criticism, or reproducibility failed, or no green claim |
| `revise` | otherwise, a major criticism, or a red claim, or overlap at or above 0.7 |
| `accept` | none of the above |

`decide` needs a review with `adapter_mode` `live`; for any other record it
raises `NoRealReviewError`. The `DecisionRecord` keeps the verdict, the rules
version, every rule result and the hash of the review it used.

`decision.json` also names what the decision was made on (`made_on`): one hash
each for the submission's files, `review.json` and `gate1.json`. Minting an ID
and `publish` refuse when one of them has changed. `decide` itself refuses when the files are
no longer those that were submitted, and then `submit` has to run again.

## What these gates do not do

- No human override: authors can submit again.
- No DOI and no rendering: see [14_publish-handoff.md](14_publish-handoff.md).
