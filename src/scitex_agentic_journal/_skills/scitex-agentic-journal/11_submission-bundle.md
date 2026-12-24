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

`bundle.yaml`:

```yaml
orcid_id: "0000-0002-1825-0097"                  # required: the author's ORCID iD
code_repo_url: "https://github.com/owner/repo"   # required: anything `git clone` accepts
title: "Title of the paper"                      # optional: used in the persistent ID
clew_project_path: "."                           # optional: default is the folder itself
```

A missing or empty required key stops the load with `SubmissionLoadError`.

## Steps

1. `scitex-writer create-project my-paper` makes the manuscript workspace.
2. Record the analysis with Clew and register the claims while you work.
3. Write `bundle.yaml`.
4. `scitex-agentic-journal submit ./paper/` runs the Gate-1 checks
   ([12_gate1-checks.md](12_gate1-checks.md)) and stores the record under
   `$SCITEX_AGENTIC_JOURNAL_HOME/submissions/<submission-id>/`
   (default `~/.scitex/agentic-journal`).

## Not in the bundle

- Cover letter: no human editor reads it.
- Suggested or opposed reviewers: there are no human reviewers.
- Formatting compliance: Live Paper handles rendering.
