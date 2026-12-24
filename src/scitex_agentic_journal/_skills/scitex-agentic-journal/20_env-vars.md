---
description: |
  [TOPIC] Environment variables
  [DETAILS] Inventory of `SCITEX_AGENTIC_JOURNAL_*` env vars the CLI and library read, mirroring `.env.example`.
tags: [scitex-agentic-journal-env-vars]
---

# Environment Variables

Inventory of `SCITEX_AGENTIC_JOURNAL_*` env vars the CLI and the
public Python surface read at runtime. Mirrors `.env.example` at
the repo root — that file is the canonical machine-editable source
and remains required by audit rule PS-129. This leaf is the
human-readable counterpart.

## Inventory

| Variable | Read by | Default | Purpose |
|---|---|---|---|
| `SCITEX_AGENTIC_JOURNAL_HOME` | every command that stores or reads a submission | `~/.scitex/agentic-journal` | Folder of submissions, reviews, decisions and published bundles. |
| `SCITEX_AGENTIC_JOURNAL_SKILLS_DEST` | `scitex-agentic-journal skills install` | `~/.claude/skills/scitex-agentic-journal/` | Default destination for `skills install` when no `--dest` is given. Convenient for CI / dotfile bootstrap. |
| `SCITEX_AJ_ZENODO_SANDBOX_TOKEN` | minting with the `zenodo-sandbox` backend | unset | Zenodo sandbox access token. |
| `SCITEX_AJ_ZENODO_TOKEN` | minting with the `zenodo` backend | unset | Zenodo access token; mints real, permanent DOIs. |
| `SCITEX_AGENTIC_JOURNAL_SANDBOX_IMAGE` | `admission evaluate --executor apptainer` | unset | Approved image for isolated execution. |
| `SCITEX_AGENTIC_JOURNAL_SANDBOX_IMAGE_SHA256` | `admission evaluate` | unset | Refuse execution if the image digest differs. |
| `SCITEX_AGENTIC_JOURNAL_SANDBOX_PYTHON` | `admission evaluate` | `python3` | Python executable inside the image; must support `venv` and `ensurepip`. |
| `SCITEX_AGENTIC_JOURNAL_CLEW_REQUIREMENT` | `admission evaluate` | unset | Pinned Clew release for the store-free rerun, e.g. `scitex-clew==0.36.0`. |
| `SCITEX_AGENTIC_JOURNAL_SAC_BIN` | `admission evaluate --executor sac` | system PATH | Public SAC executable, version 0.42.0 or later. |

## Test-suite opt-ins

Two pytest opt-in env vars gate the **real** network / **real**
`clew` runs. They are NOT used by the package at runtime — only by
the tests under `tests/`.

| Variable | Used by | Effect |
|---|---|---|
| `SCITEX_RUN_NETWORK_TESTS=1` | `tests/scitex_agentic_journal/_gate1/test__orcid.py`, `test__code_repo.py` | Enables the test that resolves a real `pub.orcid.org` ORCID record and the test that clones a real GitHub repo. Skipped by default. |
| `SCITEX_RUN_CLEW_TESTS=1` | `tests/scitex_agentic_journal/_gate1/test__clew_dag.py` | Enables the real-binary tests that need `clew` but no store: marker discoverability on a freshly `clew register-source`-ed bundle, plus the unprovisioned-premise store-failure test (skipped where the store is provisioned). Skipped by default unless `clew` is also on PATH. |
| `SCITEX_RUN_CLEW_STORE_TESTS=1` | `test__clew_dag.py`, `test__orchestrate.py`, `test__submit.py` | Enables the full-pass tests that register + verify against a live provisioned PostgreSQL clew store. Skipped by default. Where set, the unprovisioned-premise test (`test_real_clew_binary_store_failure_names_provisioning`, lead decision (a)) skips instead — its premise cannot occur there. |
| `SCITEX_RUN_SAC_TESTS=1` | `test__sac.py` | Enables real filtered-network, cgroup-limit and genuine-fixture reproduction checks. Requires the sandbox image path/digest and SAC binary variables above; author code always runs in SAC. |

## Not read by the package

`SCITEX_AGENTIC_JOURNAL_CONFIG` and `SCITEX_AGENTIC_JOURNAL_CLEW_BIN` appear in
`.env.example`, help or error texts, but no code reads them. Put `clew` on PATH,
or pass `clew_bin=` to `verify_clew_dag()`.

## Audit-rule provenance

The PS-129 rule (`readme-banned-trademark-symbol` — really the env-var
documentation check) requires that any `SCITEX_<MODULE>_*` name
referenced in `src/` is documented in either `.env.example` or a
`## Environment Variables` H2 in `README.md`. The combination of the
canonical `.env.example` plus this leaf gives an auditable
single-source-of-truth.

## Setting them

```bash
# One-off shell export
export SCITEX_AGENTIC_JOURNAL_HOME=/abs/path/to/journal

# Or copy + edit the bundled template
cp .env.example .env
$EDITOR .env
```
