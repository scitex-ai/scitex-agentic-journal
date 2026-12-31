---
description: |
  [TOPIC] Gate-1 structural checks
  [DETAILS] How legacy submit checks ORCID, repository access and Clew runs.
tags: [scitex-agentic-journal-gate1-checks]
---

# Gate-1 structural checks

The legacy `submit` command reads `bundle.yaml`, runs the three checks in
order and stops at the first failure. After all three checks pass, the CLI
tries to save a submission record. It does not start an AI review.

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
scitex-agentic-journal submit ./paper/
```

| Exit code | Stream | What to do |
|---|---|---|
| 0 | `stdout` | Save the ID printed after `GATE-1 PASS submission_id=`. |
| 1 | `stderr` | Read the error. Check `bundle.yaml` for manifest errors. For a failed check, the label identifies the step, for example `GATE-1 FAIL [orcid]`. |
| 1 | `stderr` | For `Could not confirm submission storage`, check for an existing record before retrying. |
| 2 | `stderr` | Check the command arguments. A missing folder fails before the journal reads the manifest. |

The checks have no commands of their own.

## Finding the saved record

After a successful `submit`, replace `<id>` with the value printed after
`submission_id=` to find the check results in
`$SCITEX_AGENTIC_JOURNAL_HOME/submissions/<id>/gate1.json`.
If the environment variable is unset, use `~/.scitex/agentic-journal`
as the base folder.

If the CLI could not confirm the save, the record may already exist even though the CLI printed
no ID. Check free space and write access. Look under `submissions/` for a
recent `gate1.json` and compare its `submission.bundle_dir` and `minted_at_utc`
with your manuscript folder and the time of the attempt. If they match,
use the `submission_id` in that file. Running `submit` again can create a
duplicate because the CLI generates a new ID on each attempt.

Keep the original manuscript and Clew project folders in place and
unchanged for review. The legacy CLI records their paths and a single
hash of the submitted files.
It does not copy the manuscript into the submission record.

## Python

Run this from the directory containing `paper/`. The example reads
`paper/bundle.yaml`, contacts ORCID, clones the listed public repository
temporarily and runs Clew locally. It does not save a submission.

```python
from scitex_agentic_journal._gate1 import (
    GateFailure,
    cloned_code_repo,
    verify_clew_dag,
    verify_orcid,
)
from scitex_agentic_journal._submit import SubmissionLoadError, load_submission

try:
    paper = load_submission("./paper")
    record = verify_orcid(paper.orcid_id)
    print(record.orcid_id, record.display_name)
    with cloned_code_repo(paper.code_repo_url) as repo:
        print(repo.head_commit, repo.head_subject)
    result = verify_clew_dag(paper.clew_project_dir)
    print(result.green_claims, result.red_claims)
except SubmissionLoadError as error:
    print(error)
except GateFailure as fail:
    print(fail.check, fail.reason, fail.detail)
```

`verify_clew_dag` returns a `ClewVerification` with `green_claims`,
`red_claims` and `total_claims`. Pass `clew_bin="/path/to/clew"` if `clew` is
not on PATH.

## How the journal finds the Clew project

The journal starts in the folder containing `bundle.yaml` unless you set
`clew_project_path`. It checks that folder first, then its immediate
subfolders in name order. It uses the first folder containing
`.scitex/clew/` or the older `.clew/` marker.

For a deeper project, or to select one of several projects, point to
the folder that contains the marker. For example, if the marker is
`paper/analysis/model/.scitex/clew/`, add this line to `paper/bundle.yaml`
or replace the existing `clew_project_path` line.

```yaml
clew_project_path: "analysis/model"
```

## Reading a Clew result

For example, suppose `clew dag --claims --json` returns these runs:

```json
{
  "runs": [
    {"session_id": "s1", "is_verified": true},
    {"session_id": "s2", "is_verified": false}
  ]
}
```

This result passes the Clew check because at least one run is verified.
The Python result contains `green_claims=("s1",)`, `red_claims=("s2",)`
and `total_claims=2`. These fields hold session IDs and a run count for
this format. Only the JSON boolean `true` counts as verified. A missing
flag leaves the run unverified. A pass does not verify every claim in
the manuscript.

## Failures

The individual Python checks report a `GateFailure` with `check`, `reason`
and `detail`. The `run_gate1` function wraps it in `Gate1Failure`.

| Check | Typical reason | What to do |
|---|---|---|
| ORCID | the iD does not resolve, or its checksum is invalid | check the form `0000-0000-0000-000X` |
| Code repository | `git clone failed` or `timed out` | make the repository public, check the URL |
| Clew DAG | no Clew project in the folder | run the analysis under Clew, or set `clew_project_path` in `bundle.yaml` |
| Clew DAG | no verified runs | inspect `clew dag --claims --json` in the project directory and check which runs have `is_verified` set to `true` |

Tests that use the real network are marked `network` and run only with
`SCITEX_RUN_NETWORK_TESTS=1`.
