---
name: scitex-agentic-journal
description: |
  [WHAT] SciTeX Agentic Journal checks submission bundles and files review findings against claims. Identify AI reviews explicitly. A human editor makes the final editorial decision.
  [WHEN] Use for submission checks, evidence, preprints, review reports and editorial records.
  [HOW] Start with `bundle validate` for a new submission. Use `reviews ingest` for a completed report and its source. The legacy `review` command defaults to a placeholder.
tags: [scitex-agentic-journal]
primary_interface: cli
interfaces:
  python: 2
  cli: 1
  django: 3
  skills: 2
---

# scitex-agentic-journal Skill

> **Status:** alpha. MCP serves one read-only tool, `aj_get_submission`; submission, review and publication have no MCP tools. Use the installed CLI/API and source for implemented behavior; some leaves retain design targets. The mounted example loader constructs labeled demo records and does not execute scientific verification or editorial review.

> **Interfaces:** CLI ⭐ · Python ⭐⭐ · MCP read-only · Django ⭐⭐⭐ · Skills ⭐⭐

## Reviewing a submission

For new submissions, follow [the submission guide](17_contract-submission.md).
The journal checks the bundle and its evidence. Passing admission does
not mean the paper has been peer reviewed or accepted.

Use `reviews ingest` to file an existing report and its declared source.
Label an AI review as such and keep it distinct from a human review.
A human editor forms an independent view before reading AI findings
and makes the final decision. These are editorial responsibilities.
The CLI does not verify who read the paper or in what order.

The legacy `review` command creates a placeholder by default.
The legacy `decide` command rejects that record. See
[review and decision](13_review-and-decision.md) for the rule engine's limits.

## Install & smoke verify

```bash
pip install scitex-agentic-journal           # CLI + library
pip install 'scitex-agentic-journal[mcp]'      # optional read-only tool aj_get_submission
python -c "import scitex_agentic_journal; print(scitex_agentic_journal.__version__)"
```

The umbrella `import scitex.agentic_journal` is **not** wired yet — the
sub-package only exposes the standalone import path during alpha.

## Sub-skills (leaves)

### Core (01–09) — standard scaffold (SK-105/106/107/108)

- [01_installation.md](01_installation.md) — install + extras + smoke verify
- [02_quick-start.md](02_quick-start.md) — validate a sample and record a local submission
- [03_python-api.md](03_python-api.md) — public Python surface (`_gate1`, `_orcid`, `_ports`, `_publish`, `_review`, `_django`, `_mcp`)
- [04_cli-reference.md](04_cli-reference.md) — every console-script subcommand
- [05_tickets.md](05_tickets.md) — Review tickets
- [06_discovery.md](06_discovery.md) — MCP and Python API discovery

### Domain leaves (10–19)

- [10_overview.md](10_overview.md) — new submissions, editorial responsibility and legacy commands
- [11_submission-bundle.md](11_submission-bundle.md) — the folder and `bundle.yaml` that `submit` reads
- [12_gate1-checks.md](12_gate1-checks.md) — structural checks (ORCID resolvable, code repo cloneable, Clew DAG present + ≥1 green claim)
- [13_review-and-decision.md](13_review-and-decision.md) — filing reports, editorial responsibility and the legacy decision rules
- [14_publish-handoff.md](14_publish-handoff.md) — gate-4 persistent ID (internal, Zenodo) + hand-off to scitex-live-paper
- [15_python-api-detailed.md](15_python-api-detailed.md) — deeper Python-surface walk-through beyond 03_python-api.md
- [16_demo-and-mounted-archive.md](16_demo-and-mounted-archive.md) — distinguish demo records, mounted archive context and provider integration
- [17_contract-submission.md](17_contract-submission.md) — new submissions, admission checks, preprint snapshots and review reports
- [18_admission.md](18_admission.md) — Admission checks

### Configuration & state (20–29)

- [20_env-vars.md](20_env-vars.md) — inventory of `SCITEX_AGENTIC_JOURNAL_*` env vars + the pytest opt-in flags

### Architecture (30–39)

- [30_django-and-hub.md](30_django-and-hub.md) — leaf-owned author portal, authenticated archive storage, record reads and upload durability
- [31_mcp-and-agents.md](31_mcp-and-agents.md) — the MCP tool `aj_get_submission`, its limits and discovery

## When NOT to use this skill

- For Clew claim DAGs themselves — that's `scitex-clew`.
- For paper rendering / interactive Live Paper — that's `scitex-live-paper`.
- For literature search — that's `scitex-scholar` (we **consume** it for novelty triangulation but don't reimplement).
- For the host platform (auth, app store, Gitea) — that's `scitex-hub`.

## Related packages

See [the overview](10_overview.md) for the roles of Clew, Live Paper,
the SDK and the Hub.
