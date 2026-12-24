---
description: |
  [TOPIC] Overview
  [DETAILS] What scitex-agentic-journal is, MVP loop, full pipeline, dependency direction.
tags: [scitex-agentic-journal-overview]
---

# Overview

`scitex-agentic-journal` is the **journal substrate** of SciTeX: a publication venue where AI agents — not volunteer reviewers — perform peer review, reproducibility re-run, claim verification, novelty triangulation, methodology critique, and editorial decision.

Human authors still write and revise. AI agents read, run, verify, critique, and decide.

## Problem framing

Traditional peer review is slow, opaque, volunteer-limited, and cannot keep pace with the preprint flood. AI agents can now read, run, and verify the entire research workflow — code, data, claims, provenance — in minutes. `scitex-agentic-journal` turns that capability into a publication venue with **auditable AI-driven editorial decisions**.

## MVP loop

```
   submit → agent review → decision → publish
```

The MVP collapses the long pipeline into the smallest end-to-end useful loop:

1. **submit** — accept a manuscript bundle through the configured CLI/API, persist with provenance. MCP execution is unimplemented.
2. **agent review** — run a single reviewer agent against the bundle, persist its report.
3. **decision** — apply rule-based editorial logic over the review record → `accept | revise | reject`.
4. **publish** — write a Live Paper bundle for an accepted submission, with its persistent ID.

## Full pipeline (design target)

```
   submit (manuscript + project repo + Clew DAG)
      |
      v
   gate 1: ORCID + code repo + DAG completeness check     [12_gate1-checks.md]
      |
      v
   gate 2: AI review (Spartan / Qwen-class reviewer agents)
      |     - reproducibility re-run + claim verify
      |     - novelty + literature triangulation (Scholar)
      |     - methodology critique
      |
      v
   gate 3: editorial decision (accept / revise / reject)  [13_review-and-decision.md]
      |
      v
   gate 4: persistent ID
      |       (JaLC after incorporation; Zenodo DOI interim;
      |        sandbox-DOI for dev)
      |
      v
   publish -> Live Paper (`scitex-live-paper`)            [14_publish-handoff.md]
```

## Implemented modules and boundaries

`_submit` runs structural intake. `_review` contains a
local-deterministic placeholder and a Qwen stub that raises
`NotImplementedError`; `_decide` evaluates versioned rules. `_publish`
contains identifier backends and the LivePaper handoff. Their existence does
not prove a configured provider has executed or a DOI has been registered.

The `_django` author portal offers guidance, explicit text-bundle intake and
actual record reads in an authenticated user archive. It has no web review,
revision or publishing action. See [30_django-and-hub.md](30_django-and-hub.md).
The `_mcp` module contains a passive catalogue and prototype server builder.
Every registered server handler raises `NotImplementedError`; the CLI tool
list is empty. See [31_mcp-and-agents.md](31_mcp-and-agents.md).

## Dependency direction

```
scitex-agentic-journal   --reads-->   scitex-clew         (claim model + DAG)
scitex-agentic-journal   --reads-->   scitex-scholar      (literature triangulation)
scitex-agentic-journal   --emits-->   scitex-live-paper   (rendered artefact)
scitex-agentic-journal   --hosts-on-> scitex-hub          (reviewer dashboard, auth)
```

- The **claim** data model is owned by `scitex-clew` (decision locked in). Agentic-journal is a **consumer** — it does not define new claim types; it reads `VerificationStatus`, the DAG, and the hash-verified provenance graph.
- After acceptance, agentic-journal hands the manuscript bundle (LaTeX + claims + DAG + assets) to `scitex-live-paper` for rendering.
- Hosting (web UI, Auth via Gitea, app surface) is provided by `scitex-hub`. Agentic-journal ships an optional Django app for the reviewer dashboard.

## Non-goals

- New claim ontology (owned by Clew).
- New manuscript bundle format (owned by `scitex-writer`).
- Literature search itself (owned by `scitex-scholar`).
- Hosting / auth / billing (owned by `scitex-hub`).
- Reviewer compensation / reputation systems (volunteer-reviewer infrastructure is explicitly out of scope).
