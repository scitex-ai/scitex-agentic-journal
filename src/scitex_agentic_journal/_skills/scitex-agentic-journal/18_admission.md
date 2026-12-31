---
description: |
  [TOPIC] Admission checks
  [DETAILS] Interpret results and check whether you can save a preprint.
tags: [scitex-agentic-journal-admission]
---

# Admission checks

## Admission checks

If an evaluation is already running for this submission, a second
`admission evaluate` exits with code 1. Wait for the first command to
finish and check its result before creating a preprint. During the
checks, `admission show` may still display a pass from an earlier run.
A `--dry-run` preview can use that earlier result, but the journal
refuses to save a first preprint while the checks are running. If the
new checks pass, repeat the preview before using `--yes`.
You can still read a previously saved preprint. If a preprint is being
saved when you try to start an evaluation, the evaluation also exits
with code 1. Retry it once the save finishes.

If `admission evaluate` reports a storage error, preserve the saved files.
The journal writes a dated record before updating `admission.json`, so
`admission show` can still return an earlier result if no new record was
saved. If a newer completed run is on disk or two different results have
the same finish time as the current record, the journal refuses to use
the conflicting result for a new preprint. Resolve the storage problem
and repeat the evaluation. Continue only if that run succeeds and reports
`admitted=True`.

If the journal cannot read a history file or compare its `finished_at`
timestamp, keep the files intact. Ask the journal administrator to check
the named record against a trusted backup. Repeating the evaluation leaves
older history files in place. Do not guess a missing time or time zone.

| check | required | what |
|---|---|---|
| `orcid` | yes | the submitter's ORCID resolves and is among the authors |
| `repository` | yes | `repository.commit` checks out without credentials; `https://` only (operator flag `--allow-local-repositories` for local journals) |
| `scitex-form` | yes | `scitex-dev linter validate-files --json`: `.scitex/dev/config.yaml` declares `project-type: research`, there are 0 errors, and `all_rules_ran` |
| `main-claims-evidence` | yes | every main claim is `supported` with an evidence graph |
| `evidence-bundle` | no | validates the pinned checkout's optional `.scitex/clew/evidence-bundle.json` against Clew's released schema and binds its main claims to the submitted report; format/binding only, no signature or file-hash certification |
| `clew-reverify` | no | `not-run`: Clew state lives in the authors' host store, not in the snapshot |
| `executability`, `reproduction` | no | `not-run` unless an isolated executor is configured; author code never runs on the host |

The journal includes unchanged schemas from two Clew releases.

| Clew release | evidence-bundle | rerun-report |
| --- | --- | --- |
| `v0.36.0` | `1.0.0` | `1.0.0`, `1.1.0` |
| `v0.70.0` | `1.1.0` | `1.2.0`, `1.3.0` |

`VENDORED.json` records the source commit and SHA-256 for each schema.
Unknown extension keys survive validation.
Malformed paths/hashes and ambiguous repeated run/claim IDs are refused.
No Clew import or host-store access is needed to validate these formats.

For execution, install `scitex-agent-container>=0.42.0` and select
`--executor sac --sac-bin /path/to/sac`. Pin `--sandbox-image` and
`--sandbox-image-sha256`, and use `--clew-requirement 'scitex-clew==0.36.0'`.
The image must support SAC's network gateway (`python3` on PATH), `venv` and
`ensurepip`. The journal calls only SAC's public CLI, with no agent harness,
model key or host credentials. Only pre-staging wheel downloads receive the
PyPI/files.pythonhosted.org allowlist. Every author-code phase has empty
egress. The sealed gateway's proxy variables are retained; caller variables
are not passed. A private fetch venv removes the need for global pip.

The journal bounds captured output and the whole run directory, including
SAC's transient logs. It retains outcome/egress metadata per phase and removes
the transient SAC layers/logs. Where user cgroups are delegated, a systemd
scope limits the supervisor/container tree's memory, CPU and PID count.
Availability and enforcement are recorded explicitly.

`--executor apptainer` remains available for direct-runtime operators; its
wheel-fetch phase cannot restrict destination hosts and records that limit.
It accepts `--sandbox-python` when the image's interpreter is outside PATH
(for the SciTeX CI image: `/opt/venv-3.12/bin/python`). In both runtimes, the
journal hashes replayed outputs itself and keeps sandbox reports untrusted.
