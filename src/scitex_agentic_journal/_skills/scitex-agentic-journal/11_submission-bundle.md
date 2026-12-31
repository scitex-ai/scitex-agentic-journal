---
description: |
  [TOPIC] Submission bundle
  [DETAILS] The folder and `bundle.yaml` manifest that `submit` reads: ORCID, code repo, Clew project.
tags: [scitex-agentic-journal-submission-bundle]
---

# Submission bundle

A **submission** is a folder. The package reads it and never writes the paper.

There are two ways in. New submissions should use the **contract** form
(`submission.json`, `bundle seal|validate|submit`): see
[17_contract-submission.md](17_contract-submission.md). This page describes the
older form that `scitex-agentic-journal submit DIR` reads.

## The folder

```
paper/
├── bundle.yaml        # the manifest, required
├── .scitex/clew/      # Clew project (or .clew/)
└── ...                # manuscript, figures, code
```

Save this template as `paper/bundle.yaml`. Replace the placeholders with
your own ORCID iD, repository URL and title before submitting.

```yaml
orcid_id: "YOUR-ORCID-ID"
code_repo_url: "https://example.org/owner/repository.git"
title: "Title of the paper"
clew_project_path: "."
```

The loader requires non-empty strings for `orcid_id` and `code_repo_url`.
It raises `SubmissionLoadError` if either is missing or blank. Gate-1 then
checks the ORCID iD and tries to clone the repository. Use a public HTTPS
URL without credentials or an explicit port. On a journal you run yourself,
`submit --allow-local-repositories` also accepts local paths and `file://` URLs.

The last two fields are optional. The identifier step can read the title
from the manifest. Relative Clew paths start at the folder containing
`bundle.yaml`. Omitting `clew_project_path` has the same effect as `"."`.

## Steps

1. Put the manuscript and its supporting files in `paper/`.
2. Record the analysis with Clew and register the claims while you work.
3. Save the completed manifest in `paper/bundle.yaml`.
4. Run `scitex-agentic-journal submit ./paper/` from the parent of `paper/`.
5. On success, save the ID printed after `GATE-1 PASS submission_id=`.
   Use it in place of `<id>` to find the check results in
   `$SCITEX_AGENTIC_JOURNAL_HOME/submissions/<id>/gate1.json`.
   The default journal home is `~/.scitex/agentic-journal`.

Keep the original manuscript and Clew project folders in place for review.
The record contains their paths and a hash of the files.

If the command cannot confirm the save, [look for the record](12_gate1-checks.md#finding-the-saved-record)
before retrying. Running `submit` again can create a duplicate.

## What Gate-1 checks

Gate-1 checks the ORCID iD, repository and Clew project. It does not
evaluate a cover letter, select reviewers or check manuscript formatting.
