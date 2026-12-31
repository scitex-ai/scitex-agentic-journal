---
description: |
  [TOPIC] Overview
  [DETAILS] New submissions, review sources, editorial responsibility and the limits of legacy commands.
tags: [scitex-agentic-journal-overview]
---

# Overview

SciTeX Agentic Journal checks a manuscript bundle against its evidence
and records which claims a reviewer assessed. Authors supply the
manuscript, its supporting material and any revisions.

## New submissions

1. Use `bundle seal` to record file hashes and `bundle validate` to
   check the submission. `bundle submit` returns a local ID beginning
   with `aj-`.
2. Run `admission evaluate` for that ID. Admission checks the submission
   and its evidence. It does not confer peer-reviewed status.
3. Use `preprint create` for a version of an admitted submission.
4. Use `reviews ingest` with an existing report and its source. Use
   `reviews list` to inspect the reports on file.

See [the submission guide](17_contract-submission.md) for the required
files and [the CLI reference](04_cli-reference.md) for commands.

## Editorial responsibility

Identify an AI review explicitly. A human editor reads the paper and
forms an independent view before consulting AI findings. The human
editor makes the final decision. Filing a report does not grant
approval to publish.

## Legacy commands

The older `submit` command uses a different submission format. Its
`review` command defaults to a placeholder. The legacy `decide` command
refuses that record and applies versioned rules only to reviews marked
as live. A rule result does not document a human decision.
See [review and decision](13_review-and-decision.md).

The publication module provides identifier backends and a Live Paper
handoff. Check the actual provider record before reporting a registered
identifier. See [publication](14_publish-handoff.md).

## Other interfaces

The `_django` author portal offers guidance, explicit text-bundle intake and
actual record reads in an authenticated user archive. It has no web review,
revision or publishing action. See [30_django-and-hub.md](30_django-and-hub.md).

With the optional `mcp` extra, `mcp list-tools` exposes the schema for
`aj_get_submission`. This tool reads one local submission summary.
See [MCP discovery](31_mcp-and-agents.md).

## Related packages

- SciTeX Clew defines the claim and provenance model.
- SciTeX Live Paper defines the evidence report and review packet formats
  and provides the viewer.
- SciTeX SDK provides the app runtime. SciTeX Hub mounts the Django app.

## Non-goals

- New claim ontology (owned by Clew).
- New manuscript bundle format (owned by `scitex-writer`).
- Literature search itself (owned by `scitex-scholar`).
- Hosting / auth / billing (owned by `scitex-hub`).
- Reviewer compensation / reputation systems (volunteer-reviewer infrastructure is explicitly out of scope).
