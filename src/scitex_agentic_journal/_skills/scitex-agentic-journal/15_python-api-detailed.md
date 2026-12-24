---
description: |
  [TOPIC] Python API — extended walk-through
  [DETAILS] Submit, review, decide and publish from Python, beyond 03_python-api.md.
tags: [scitex-agentic-journal-python-api-detailed]
---

# Python API, step by step

Walk one submission through the pipeline from Python. Most users need only the
CLI ([04_cli-reference.md](04_cli-reference.md)). The API is alpha.

## Submit

```python
from scitex_agentic_journal._submit import load_submission, persist_verdict, run_gate1

submission = load_submission("./paper/")   # reads ./paper/bundle.yaml
verdict = run_gate1(submission)            # raises Gate1Failure at the first failed check
submission_id = persist_verdict(verdict).submission_id
```

Single checks: [12_gate1-checks.md](12_gate1-checks.md).

## Review

```python
from scitex_agentic_journal._review import (
    ReviewRunner, load_submission_inputs, persist_review, select_adapter,
)

runner = ReviewRunner(select_adapter("local"), prompts_version="v1")
record = runner.run(load_submission_inputs(submission_id))   # placeholder, not a real review
persist_review(record)
print(record.claim_verify.green_count, record.novelty.overlap_score)
```

## Decide

```python
from scitex_agentic_journal._decide import (
    DecisionEngine, load_review_record, persist_decision,
)

decision = DecisionEngine().decide(load_review_record(submission_id))
persist_decision(decision)
print(decision.verdict, decision.rules_version)
```

`decide` raises `NoRealReviewError` for the record of the `local` adapter
([13_review-and-decision.md](13_review-and-decision.md)).

## Publish

See [14_publish-handoff.md](14_publish-handoff.md).

## ORCID client

```python
from scitex_agentic_journal._orcid import OrcidClient

client = OrcidClient(env="prod")   # or "sandbox"
person = client.fetch("0000-0002-1825-0097")
print(person.display_name)
```

## Ports

`scitex_agentic_journal._ports` holds the interfaces to other packages
(`WriterPort`, `ClewPort`, `SchedulerPort`, `HubPort`, `LivePaperPort`,
`UiPort`). Each is a `typing.Protocol`. Only `LivePaperPort` has an
implementation here, `LocalFilesystemLivePaperPort` in `_publish`.
