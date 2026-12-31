---
description: |
  [TOPIC] Python API — extended walk-through
  [DETAILS] Submit a legacy test folder and see why a placeholder cannot support a decision.
tags: [scitex-agentic-journal-python-api-detailed]
---

# Python API, step by step

These examples use internal modules for the legacy `bundle.yaml` workflow.
For a read-only lookup, see [the public Python API](03_python-api.md).

## Submit a test folder

Prepare [a test folder](11_submission-bundle.md) first. This step contacts
the ORCID service and the code repository, checks the Clew project and
saves a local submission record on success.

```python
from scitex_agentic_journal._submit import load_submission, persist_verdict, run_gate1

submission = load_submission("./paper/")   # reads ./paper/bundle.yaml
verdict = run_gate1(submission)            # raises Gate1Failure at the first failed check
submission_id = persist_verdict(verdict).submission_id
```

Single checks: [12_gate1-checks.md](12_gate1-checks.md).

## Try a placeholder review without saving it

Continue in the same Python session with the saved `submission_id`.
The local adapter runs no AI model. The following example keeps the
placeholder in memory and leaves any existing `review.json` untouched.

```python
from scitex_agentic_journal._decide import DecisionEngine, NoRealReviewError
from scitex_agentic_journal._review import (
    ReviewRunner, load_submission_inputs, select_adapter,
)

record = ReviewRunner(select_adapter("local")).run(load_submission_inputs(submission_id))
try:
    DecisionEngine().decide(record)
except NoRealReviewError:
    print("Test placeholder only. A decision requires a real review.")
```

The refusal is expected. No decision is saved. The legacy rules require
a review from a live adapter. A human editor makes the final editorial
decision. See [review and decision](13_review-and-decision.md).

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
