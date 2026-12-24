---
description: |
  [TOPIC] Gate-1 structural checks
  [DETAILS] ORCID resolvable, code repo cloneable, Clew DAG present + verifies >=1 green claim — the no-AI gate before reviewer agents run.
tags: [scitex-agentic-journal-gate1-checks]
---

# Gate-1 structural checks

Gate-1 is structural: no AI, only checks that the submission can be reviewed.
`submit` runs the three checks in this order and stops at the first failure.

| Check | Function | Passes when |
|---|---|---|
| ORCID | `verify_orcid(orcid_id)` | the iD has a valid checksum and resolves at `pub.orcid.org` |
| Code repository | `cloned_code_repo(url)` | a shallow `git clone` of the public address works; the clone is deleted afterwards |
| Clew DAG | `verify_clew_dag(bundle_root)` | the folder holds a Clew project and `clew dag --claims --json` verifies at least one run |

Author code is cloned but never executed.

The code repository must be a public `https://` address without credentials and
without a port. The clone is limited to 60 s and 512 MB, checks out no files and
follows no redirect; it needs git 2.37 or newer. On a journal you run yourself,
`submit --allow-local-repositories` also accepts paths and `file://`.

## CLI

```bash
scitex-agentic-journal submit ./paper/    # exit 0: all pass; exit 1: a check failed, reason on stderr
```

The checks have no commands of their own.

## Python

```python
from scitex_agentic_journal._gate1 import GateFailure, cloned_code_repo, verify_orcid

try:
    record = verify_orcid("0000-0002-1825-0097")
    print(record.orcid_id, record.display_name)
    with cloned_code_repo("https://github.com/owner/repo") as repo:
        print(repo.head_commit, repo.head_subject)
except GateFailure as fail:
    print(fail.check, fail.reason, fail.detail)
```

`verify_clew_dag("./paper")` returns a `ClewVerification` with `green_claims`,
`red_claims` and `total_claims`. Pass `clew_bin="/path/to/clew"` if `clew` is
not on PATH.

## Failures

Every failure raises one exception, `GateFailure`, with `check`, `reason` and
`detail`. There is no retry that hides a failure and no partial pass.

| Check | Typical reason | What to do |
|---|---|---|
| ORCID | the iD does not resolve, or its checksum is invalid | check the form `0000-0000-0000-000X` |
| Code repository | `git clone failed` or `timed out` | make the repository public, check the URL |
| Clew DAG | no Clew project in the folder | run the analysis under Clew, or set `clew_project_path` in `bundle.yaml` |
| Clew DAG | zero claims, or all red | register at least one claim and run `clew verify` |

Tests that use the real network are marked `network` and run only with
`SCITEX_RUN_NETWORK_TESTS=1`.
