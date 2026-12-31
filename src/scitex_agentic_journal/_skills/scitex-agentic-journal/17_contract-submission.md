---
description: |
  [TOPIC] Contract-based submission (0.2.0)
  [DETAILS] Bundle format, admission checks, preprint snapshot and review ingestion from any source; journal consumes scitex-live-paper contracts by vendored JSON Schema, never by import.
tags: [scitex-agentic-journal-contract-submission]
---

# 17 · Contract-based submission, admission, preprint, review ingestion

The path before review (design: `docs/design/01_contract-submission-and-independent-review.md`).
It sits **alongside** the legacy `submit/review/decide` intake.

## Flow

Start with a folder containing the manifest and files described below.
Replace `DIR` with that folder. Run each step only if the last one succeeded.

1. Run `bundle seal DIR` to update the manifest, then `bundle validate DIR`.
2. Run `bundle submit DIR --json` to save the submission locally. Use the
   returned `submission_id` in place of `ID` throughout the remaining steps.
3. Run `admission evaluate ID`. This contacts ORCID and fetches the
   repository. Continue only if the submission was admitted.
4. Preview with `preprint create ID v1.1.0 --dry-run --json`. Check the
   version and record before saving with `preprint create ID v1.1.0 --yes`.
5. If the reviewer supplied their own identity, use
   `reviews ingest ID report.json source.json --channel self-declared`.
   See the review section below for the two input files.

Prefix each command with `scitex-agentic-journal`. All commands above
accept `--json`. The journal stores records under
`$SCITEX_AGENTIC_JOURNAL_HOME/submissions/<aj-id>/`. The default home is
`~/.scitex/agentic-journal`.

## Bundle

```
submission/
├── submission.json        # journal manifest (schema: _contracts/schemas/submission.schema.json)
├── manuscript/            # PDF and/or LaTeX
├── evidence-report.json   # scitex-live-paper.evidence-report 1.x (e.g. `clew export-evidence`)
├── review-packet/review.json, review.txt   # `scitex-live-paper export-review`
└── references.bib
```

Start with a `submission.json` manifest in the bundle root. Run
`bundle seal DIR` to replace its `files` map with a `sha256:<hex>` entry
for each regular file except the root `submission.json` itself. Paths are
relative to the bundle root. After editing a file, seal again and run
`bundle validate DIR`.

Include these fields in addition to `files`:

- Set `schema` to `scitex-agentic-journal.submission` and
  `schema_version` to a string such as `"1.0"`. Supply a nonempty `title`.
- List at least one author in `authors`. Each entry needs a `name`.
  Include the submitting author's `orcid` and use it as `submitter_orcid`
  so admission can match the submitter to an author.
- Give the `repository` its `url` and full 40-character lowercase `commit` hash.
- In `licence`, give identifiers for both `manuscript` and `code`.
- List datasets in `data`. Each needs a `name`, `url`, `licence` and
  `access` set to `public`. Use an empty array if there are no datasets.
- List contributors in `produced_by` with their `kind` (`human` or `agent`)
  and `id`. Contributors may not review the work.
- Put at least one claim ID in `main_claims`, without duplicates.
- In `contracts`, set `evidence_report` to `scitex-live-paper.evidence-report@1`
  and `review_packet` to `scitex-live-paper.review-packet@1`.

Use `conversion` for a converted project. For a first submission, omit
`supersedes` or set it to `null`. For a revision, copy the previous receipt's
`submission_id` into `supersedes`, for example `"aj-0123456789abcdef"`.
A version label such as `v1.0.0` is invalid here. Bundle validation checks
the ID format without requiring a local copy of the previous submission.

Older bundles with an empty string or a version label in `supersedes`
can pass the 1.0 JSON schema and still fail `bundle validate` with
`invalid-supersedes`. Correct a working copy and validate it again.
Changing the manifest changes the submission ID. Keep the archived copy
and its receipt intact. If the bundle was already submitted, check the
previous receipt with the journal administrator before resubmitting.

The submission id is `aj-` + the first 16 hex digits of the sha256 of the
canonical manifest.

Validation does not create a receipt. Even when `bundle validate --json`
reports `invalid-supersedes` and exits with code 1, it can show the ID
calculated from the manifest. Submitting that invalid bundle also exits
with code 1 and creates no record. Correct the previous ID in your working
copy and validate again. After `bundle submit ./submission --json` exits
with code 0, keep the returned `submission_id`, `record_dir` and `created`
value as your receipt.

[Admission checks](18_admission.md) — Interpret results and check whether you can save a preprint.

## Preprint

After admission, replace `ID` with your submission ID. Preview the full
record without saving it, then run the second command only if you want to
save it. The CLI requires `--yes` to save and never prompts.

```sh
scitex-agentic-journal preprint create ID v1.1.0 --dry-run --json
scitex-agentic-journal preprint create ID v1.1.0 --yes
```

Use `MAJOR.MINOR.PATCH` with an optional leading `v`. Keep the exact
spelling when retrying. Once saved, `v1.1.0` and `1.1.0` count as different
versions. Repeating the original version returns the saved record. For
a new version, submit a new bundle linked to the previous ID via `supersedes`.

Read the saved `preprint.json` without creating a record:

```sh
scitex-agentic-journal preprint show ID --json
```

If saving fails, fix the storage problem and use the show command above
to check whether the record exists. If the record is missing, retry with
the same submission ID and exact version. If the record exists but cannot
be read, preserve it and ask the journal administrator to check it.

Check `preprint_version` and `internal_id`. This local step does not
register a DOI. The record has `doi: null`, `doi_status: "unregistered"`
and `peer_reviewed: false`. It includes hashes of the manifest, evidence
report, review packet and admission record. The full output also includes
author details and the local path in `live_paper.bundle_dir`.

## Review ingestion (any source)

Replace `ID` with the submission ID of a saved preprint. The report's
`submission_id` must match. When only the reviewer supplied the identity,
use the following commands to file the review and inspect the saved records.

```sh
scitex-agentic-journal reviews ingest ID report.json source.json --channel self-declared
scitex-agentic-journal reviews list ID --json
```

Omit `--channel self-declared` only when the operator vouches for the
identity. The default is `operator-cli`. Both channels record
`attestation.verified_by_journal` as `false`. Filing the same report for
the same reviewer again returns the original record, including its channel.

A storage error can leave the reviewer registered or the review saved
before all findings are recorded. Keep the saved files. After resolving
the storage problem, retry with the same submission ID, report, source
and channel. Changing the report can create a second review. If the
journal reports conflicting findings, preserve both inputs and ask the
journal administrator to check the records.

### Review report

In `report.json` (see `_contracts/schemas/review-report.schema.json`):

- Set `schema` to `scitex-agentic-journal.review-report` and
  `schema_version` to a string such as `"1.0"`. Copy the saved preprint's
  `submission_id`.
- Include both arrays, even if empty. Each entry in `claim_findings`
  needs a `claim_id`, `verdict`, `severity` and `comment`. Optionally cite
  `graph_nodes`. Each entry in `general_findings` needs a `location`,
  `severity` and `comment`. Both kinds can include a `dimension`.
- Include a nonempty `summary` and the report's `recommendation`
  (`accept`, `minor-revision`, `major-revision` or `reject`). This field
  records the reviewer's opinion. The editor decides.

### Review source

In `source.json` (see `_contracts/schemas/review-source.schema.json`):

- Set `kind` to `human`, `external-service` or `journal-panel` and provide
  an `identity` object describing the reviewer or service.
- In `declared_independence`, supply booleans for `not_an_author` and
  `saw_author_materials`. The journal refuses a review by an author.
- Set `disclosure` to `blind`, `model-family` or `open`.

### Recorded findings

Use `reviews list ID --json` to inspect the saved records locally.
The journal assigns a pseudonym such as `r1` within each submission.
The full JSON still includes `source.identity`, even for blind reviews.
Keep it private.

The journal rejects an unknown claim ID. When a claim has an evidence
graph, it also rejects a cited node outside that graph. When the claim
has no graph, the journal keeps the cited IDs under
`unverified_graph_nodes`, grouped by claim ID. Those citations remain
unchecked.

The journal copies each claim's `packet_state` from the evidence report.
For a claim the reviewer omitted, the journal records `not-assessed`
and sets `journal_filled` to `true`. These entries do not represent a
reviewer's judgment and stay out of `findings.json`. The journal records
the reviewer's comments there and groups them by reviewer, location or
claim (including cited nodes), and dimension.

## Decision guard

`decide` (legacy path) refuses review records whose `adapter_mode` is not
`live`, including the `local-deterministic` placeholder.
