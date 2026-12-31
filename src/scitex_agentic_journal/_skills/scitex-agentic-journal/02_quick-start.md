---
description: |
  [TOPIC] Quick start
  [DETAILS] Inspect the CLI, validate a local submission and distinguish recording a bundle from review and publication.
tags: [scitex-agentic-journal-quick-start]
---

# Quick Start

## 1. Check the installed CLI

Follow [Installation](01_installation.md) if you need the command first.

```bash
scitex-agentic-journal --version
scitex-agentic-journal bundle validate --help
scitex-agentic-journal skills get 17_contract-submission
```

The last command prints the required folder layout and manifest fields.
If you installed the package without a source checkout, skip to step 3.

## 2. Validate a sample from the source checkout

From the repository root, run this read-only check with dependencies
installed. The sample is part of the repository's test files.

```bash
scitex-agentic-journal bundle validate tests/scitex_agentic_journal/fixtures/bundle-reference
```

Look for `BUNDLE VALID` and exit code 0. Validation does not submit the
sample, contact a reviewer or publish anything. The ID in the output
is calculated from the manifest. It does not prove the journal has
recorded a submission.

## 3. Check your own submission

Prepare `./submission` as described in [the submission guide](17_contract-submission.md).
Work on a copy. Include `submission.json`, your manuscript in `manuscript/`,
`evidence-report.json`, `review-packet/review.json`, `review-packet/review.txt`
and `references.bib`. The first command updates the file hashes in the
existing manifest. The second checks the bundle.

```bash
scitex-agentic-journal bundle seal ./submission
scitex-agentic-journal bundle validate ./submission
```

If validation reports `BUNDLE INVALID`, read the finding codes and
correct the files. After editing files, seal and validate again.

## 4. Record a valid submission locally

Run this step only when you want to save a copy in the journal archive.

```bash
scitex-agentic-journal bundle submit ./submission --json
```

Keep the returned `submission_id` and `record_dir`. By default the journal
stores records in `~/.scitex/agentic-journal/submissions/<id>/`. Set
`SCITEX_AGENTIC_JOURNAL_HOME` to change the journal home. Use the same
home for subsequent commands.

The `record_dir` contains `intake.json` and the saved copy in `bundle/`.
A new record returns `"created": true`. A successful repeat submission
returns `"created": false` and the original directory.

If saving fails, keep the working folder and any files in the journal
home. Check the path in the error and the available disk space. If a
submission directory contains saved files but no `intake.json`, ask the
journal administrator to check the incomplete record before retrying.
The journal saves the bundle before it finishes writing the receipt.
If the save stops between these steps, the receipt may never have been
issued. Keep any temporary files in place. Do not rename a temporary
file to `intake.json`, create a receipt by hand or remove saved files.

If the error names `manifest_sha256`, the saved record lacks the full
manifest checksum or it differs from the one for your submission. The
submission ID uses only the first 16 characters of that checksum. Even
if the IDs match, keep your working folder and the saved files unchanged.
Give the journal administrator the submission ID and ask them to check
the original receipt before you retry.

### Check the saved copy

Replace `RECORD_DIR` with the receipt's `record_dir` value. Keep the
quotes around the path and the final `/bundle`.

```bash
scitex-agentic-journal bundle validate "RECORD_DIR/bundle" --json
```

This command checks the files in `bundle/`. It does not check the intake
record in `RECORD_DIR/intake.json`. A valid copy can still have a missing
receipt. If the receipt is missing or inconsistent, keep both folders
unchanged and ask the journal administrator to check the submission ID.

Check that the command exits with code 0, `ok` is `true` and
`submission_id` matches the receipt. If validation fails, inspect
`findings` and keep the original files. Avoid running `bundle seal` on
the saved copy because it would replace the hashes you are checking.

Admission and peer review are separate steps. For an existing report, `reviews ingest`
records the findings and their source. It does not start a reviewer.
The older `review` command creates a placeholder by default. See
[Review reports and editorial decisions](13_review-and-decision.md).

For an older `bundle.yaml` submission, see [Gate-1 checks](12_gate1-checks.md).
That workflow queries ORCID, checks repository access and runs the Clew CLI.

## 5. Discover the bundled skills

```bash
scitex-agentic-journal skills list
scitex-agentic-journal skills get SKILL
scitex-agentic-journal skills install --dry-run
scitex-agentic-journal skills install
```

See [04_cli-reference.md](04_cli-reference.md) for the complete
CLI surface and [03_python-api.md](03_python-api.md) for the
Python entry points.
