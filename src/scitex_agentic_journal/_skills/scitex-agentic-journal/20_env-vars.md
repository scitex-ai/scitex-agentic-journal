---
description: |
  [TOPIC] Environment variables
  [DETAILS] Inventory of `SCITEX_AGENTIC_JOURNAL_*` env vars the CLI and library read, mirroring `.env.example`.
tags: [scitex-agentic-journal-env-vars]
---

# Environment Variables

The CLI reads environment variables from the process that starts it.
It does not load `.env` automatically. The repository's `.env.example`
lists example settings.

## Choose where to store journal records

Set the variable in the same shell you use to run the journal. For example,
to keep records in a folder named `journal records` under your home directory:

```bash
export SCITEX_AGENTIC_JOURNAL_HOME="$HOME/journal records"
```

The quotes keep the space in the path. This changes where subsequent
commands look for records. It does not move existing submissions.
To return to the default folder, run `unset SCITEX_AGENTIC_JOURNAL_HOME`.

A leading `~/` in the variable also points to your home directory.
Relative paths depend on the directory where you start the command.
If an older bundle submission is missing after using a quoted value such
as `"~/journal records"`, check for a folder literally named `~` in the
directory where you submitted it. From that directory, use
`export SCITEX_AGENTIC_JOURNAL_HOME="$PWD/~/journal records"` to read
those records in place. The relative form `./~/journal records` also
works from the original directory.

## Project list and demo files

The standalone portal looks for projects in
`$SCITEX_DIR/agentic-journal/projects`. If `SCITEX_DIR` is unset, it uses
`~/.scitex/agentic-journal/projects`. Set `SCITEX_AGENTIC_JOURNAL_PROJECTS_DIR`
to point directly at the folder containing your project directories.
A mounted portal uses the host's project list or the current user's
`projects` folder. Changing the project list does not move journal records.

For the [MNIST demo](16_demo-and-mounted-archive.md), point
`SCITEX_AGENTIC_JOURNAL_EXAMPLE_BUNDLE` at the directory containing
`bundle.yaml`. If the directory is missing, the loader checks its other
example locations. A demo decision does not represent a review.

## Command options take priority

For `skills install`, `--dest` overrides `SCITEX_AGENTIC_JOURNAL_SKILLS_DEST`.
Both settings expand a leading `~/` to your home directory, even inside
quotes. To select a folder literally named `~` under the current directory,
start the path with `./~/`. Preview the destination before replacing files:

```bash
scitex-agentic-journal skills install --dry-run --json
scitex-agentic-journal skills install --dry-run --json --dest "./project skills"
```

For `admission evaluate`, explicit options such as `--sandbox-image` override
the corresponding environment variables. Setting an image alone leaves
`--executor` at its default of `none`.

## Inventory

| Variable | Read by | Default | Purpose |
|---|---|---|---|
| `SCITEX_AGENTIC_JOURNAL_HOME` | every command that stores or reads a submission | `~/.scitex/agentic-journal` | Folder of submissions, reviews, decisions and published bundles. |
| `SCITEX_AGENTIC_JOURNAL_PROJECTS_DIR` | Standalone project list | `$SCITEX_DIR/agentic-journal/projects` | Parent folder of local projects. |
| `SCITEX_AGENTIC_JOURNAL_EXAMPLE_BUNDLE` | MNIST demo loader | Automatic lookup | First directory to check for the demo bundle. |
| `SCITEX_AGENTIC_JOURNAL_SKILLS_DEST` | `scitex-agentic-journal skills install` | `~/.claude/skills/scitex-agentic-journal/` | Default destination for `skills install` when no `--dest` is given. Convenient for CI / dotfile bootstrap. |
| `SCITEX_AJ_ZENODO_SANDBOX_TOKEN` | minting with the `zenodo-sandbox` backend | unset | Zenodo sandbox access token. |
| `SCITEX_AJ_ZENODO_TOKEN` | minting with the `zenodo` backend | unset | Zenodo access token; mints real, permanent DOIs. |
| `SCITEX_AGENTIC_JOURNAL_SANDBOX_IMAGE` | `admission evaluate` | unset | Approved image required for both `sac` and `apptainer` executors. |
| `SCITEX_AGENTIC_JOURNAL_SANDBOX_IMAGE_SHA256` | `admission evaluate` | unset | Refuse execution if the image digest differs. |
| `SCITEX_AGENTIC_JOURNAL_SANDBOX_PYTHON` | `admission evaluate` | `python3` | Python executable inside the image; must support `venv` and `ensurepip`. |
| `SCITEX_AGENTIC_JOURNAL_CLEW_REQUIREMENT` | `admission evaluate` | unset | Pinned Clew release for the store-free rerun, e.g. `scitex-clew==0.36.0`. |
| `SCITEX_AGENTIC_JOURNAL_SAC_BIN` | `admission evaluate --executor sac` | system PATH | Public SAC executable, version 0.42.0 or later. |

## Test-suite opt-ins

These switches enable integration tests that use external services,
installed tools or containers. They only affect the test suite.

| Variable | Used by | Effect |
|---|---|---|
| `SCITEX_RUN_NETWORK_TESTS=1` | `tests/scitex_agentic_journal/_gate1/test__orcid.py`, `test__code_repo.py` | Enables the test that resolves a real `pub.orcid.org` ORCID record and the test that clones a real GitHub repo. Skipped by default. |
| `SCITEX_RUN_CLEW_TESTS=1` | `tests/scitex_agentic_journal/_gate1/test__clew_dag.py` | Enables the real-binary tests that need `clew` but no store: marker discoverability on a freshly `clew register-source`-ed bundle, plus the unprovisioned-premise store-failure test (skipped where the store is provisioned). Requires both the opt-in and `clew` on PATH. |
| `SCITEX_RUN_CLEW_STORE_TESTS=1` | `test__clew_dag.py`, `test__orchestrate.py`, `test__submit.py` | Enables the full-pass tests that register + verify against a live provisioned PostgreSQL clew store. Skipped by default. Where set, the unprovisioned-premise test (`test_real_clew_binary_store_failure_names_provisioning`, lead decision (a)) skips instead — its premise cannot occur there. |
| `SCITEX_RUN_SANDBOX_TESTS=1` | `test__sandbox_live.py` | Runs real Apptainer containers. Also requires `SCITEX_AGENTIC_JOURNAL_SANDBOX_IMAGE`. |
| `SCITEX_RUN_SAC_TESTS=1` | `test__sac.py` | Enables real filtered-network, cgroup-limit and genuine-fixture reproduction checks. Requires the sandbox image path/digest and SAC binary variables above; author code always runs in SAC. |

## Not read by the package

`SCITEX_AGENTIC_JOURNAL_CONFIG` and `SCITEX_AGENTIC_JOURNAL_CLEW_BIN`
have no effect. Put the directory containing `clew` on PATH or pass
the executable's absolute path as `clew_bin=` to `verify_clew_dag()`.

## Audit-rule provenance

The PS-129 rule (`readme-banned-trademark-symbol` — really the env-var
documentation check) requires that any `SCITEX_<MODULE>_*` name
referenced in `src/` is documented in either `.env.example` or a
`## Environment Variables` H2 in `README.md`. The combination of the
canonical `.env.example` plus this leaf gives an auditable
single-source-of-truth.
