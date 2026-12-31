# SciTeX Agentic Journal (<code>scitex-agentic-journal</code>)

<p align="center">
  <a href="https://scitex.ai">
    <img src="https://raw.githubusercontent.com/scitex-ai/.github/7dcc33cc93d44983710e5e3b19a73853766c2483/profile/assets/scitex-icon.png" alt="SciTeX" width="80">
  </a>
</p>

<p align="center"><b>A journal substrate where submissions are checked against their own evidence, and reviews from any source are filed per claim.</b></p>

<p align="center">
  <a href="src/scitex_agentic_journal/_skills/scitex-agentic-journal/SKILL.md">Full Documentation</a> · <code>python -m pip install scitex-agentic-journal</code>
</p>

<!-- scitex-badges:start -->
<p align="center">
  <a href="https://pypi.org/project/scitex-agentic-journal/"><img src="https://img.shields.io/pypi/v/scitex-agentic-journal?label=pypi" alt="pypi"></a>
  <a href="https://pypi.org/project/scitex-agentic-journal/"><img src="https://img.shields.io/pypi/pyversions/scitex-agentic-journal?label=python" alt="python"></a>
</p>
<p align="center">
  <a href="https://github.com/scitex-ai/scitex-agentic-journal/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/scitex-ai/scitex-agentic-journal/ci.yml?branch=develop&label=tests" alt="tests"></a>
  <a href="https://codecov.io/gh/scitex-ai/scitex-agentic-journal"><img src="https://img.shields.io/codecov/c/github/scitex-ai/scitex-agentic-journal/develop?label=cov" alt="cov"></a>
</p>
<!-- scitex-badges:end -->

> **Status: alpha.** Passing admission is a structural and evidence check, not a completed scientific review or a publication. Review, persistent-ID and publish stages run only with configured adapters.

---

## Problem and Solution

| # | Problem | Solution |
|---|---------|----------|
| 1 | **Unverifiable submissions** — a manuscript arrives as a PDF; nobody can tell whether its claims came from the code and data it cites. | **Admission against evidence** — a sealed bundle is checked for ORCID, a clonable pinned commit, SciTeX form and evidence for every main claim; author code runs only in a sandbox. |
| 2 | **Reviews lose their target** — free-text reports cannot be matched to the claims they judge, and reviewers may be the authors. | **Per-claim review ingestion** — reports from humans, external services or agent panels are filed per claim against the evidence graph; unknown claims and authors-as-reviewers are refused. |
| 3 | **Acceptance is a one-off stamp** — a verdict given at acceptance is not visible where the paper is read. | **Re-review badge** — the latest decision is exposed as a paper-level status that the Live Paper viewer shows next to the paper. |

## Installation

Use Python `>=3.10`. Install the base package in your active environment
and check the command before preparing a submission.

```bash
python -m pip install scitex-agentic-journal
scitex-agentic-journal --version
```

For all optional dependencies, including MCP and test tools, you can use
`uv pip install "scitex-agentic-journal[all]"` instead.
Running author code during admission additionally needs
`scitex-agent-container>=0.42.0` (`--executor sac`) or Apptainer
(`--executor apptainer`).

## Quick Start

If you have a source checkout, try this read-only check from its root.
It validates the sample offline without submitting anything.

```bash
scitex-agentic-journal bundle validate tests/scitex_agentic_journal/fixtures/bundle-reference
```

Look for `BUNDLE VALID` and exit code 0.

### Prepare your submission

Create `./submission` with the following files. See the
[example folder](tests/scitex_agentic_journal/fixtures/bundle-reference)
for the layout and the [submission guide](src/scitex_agentic_journal/_skills/scitex-agentic-journal/17_contract-submission.md)
for the manifest fields.

- `submission.json` with your title, authors, repository and other required fields
- `manuscript/` containing your PDF or LaTeX source
- `evidence-report.json` with evidence for your claims
- `review-packet/review.json` and its text rendering `review-packet/review.txt`
- `references.bib` with your bibliography

Use regular files. The seal command updates the `files` map in your
existing manifest. It includes every other file in the folder, so keep
unrelated files outside it. Run each command only if the previous one
succeeded. The last command saves a local copy.

```bash
scitex-agentic-journal bundle seal     ./submission      # refresh the file list in submission.json
scitex-agentic-journal bundle validate ./submission      # check against the submission contract
scitex-agentic-journal bundle submit ./submission --json
```

Keep the receipt. Its `record_dir` contains `intake.json` and a copy of
the submission in `bundle/`. If the same submission is already recorded,
`created` is `false` and the receipt points to the existing record. See
[Check the saved copy](src/scitex_agentic_journal/_skills/scitex-agentic-journal/02_quick-start.md#check-the-saved-copy)
to validate the archived files without changing them.

Replace the example ID below with the receipt's `submission_id`. Admission
needs network access to check the submitter’s ORCID and clone the declared
HTTPS repository at the pinned commit. It checks the project with
`scitex-dev` and checks evidence for each main claim. The default command
does not run author code.

```bash
scitex-agentic-journal admission evaluate aj-0123456789abcdef
```

If the result says `admitted=False`, inspect the saved result with
`scitex-agentic-journal admission show aj-0123456789abcdef --json`.
The `blocking` list names the required checks that did not pass.
A successful lookup exits with code 0 even if admission failed.

If the evaluation did not start because another command is running,
wait for it to finish. If it was saving a preprint, retry the evaluation.
`admission show` can still display a pass from an earlier run.

If evaluation stops with a storage error, `admission show` may still
display an earlier result. Fix the storage problem and repeat the evaluation.

Preview the preprint only when the latest evaluation succeeds and reports
`admitted=True` (or `"admitted": true` in JSON). The preview saves nothing.

```bash
scitex-agentic-journal preprint create aj-0123456789abcdef v1.0.0 --dry-run --json
```

If another evaluation ran during or after your preview, check that it
passed and repeat the preview. The save command reads the admission
record again.

Check the preview. Only run this command if you want to save the immutable
local record. The CLI does not prompt for confirmation.

```bash
scitex-agentic-journal preprint create aj-0123456789abcdef v1.0.0 --yes
```

Reviews require a saved preprint. When only the reviewer supplied their
identity, use `--channel self-declared`. Omitting the option selects
`operator-cli`, which means the operator vouches for that identity.
Neither channel verifies identity automatically.

File the existing report and source declaration, then list the saved reviews.

```bash
scitex-agentic-journal reviews ingest aj-0123456789abcdef report.json source.json --channel self-declared
scitex-agentic-journal reviews list aj-0123456789abcdef
```

To check the recorded channel locally, add `--json` to the list command
and read `attestation.channel`. Keep the full output private because it
includes `source.identity`. Filing the same report for the same reviewer
again preserves the original channel.

Records are written under `$SCITEX_AGENTIC_JOURNAL_HOME/submissions/<id>/`
(default home `~/.scitex/agentic-journal`). The quick start commands
above accept `--json`. See the
[submission guide](src/scitex_agentic_journal/_skills/scitex-agentic-journal/17_contract-submission.md)
for the bundle layout, admission checks and required review fields.
The [examples](examples/README.md) demonstrate the legacy Gate-1 workflow.

### Submit a revision

Keep the previous receipt and leave its `record_dir` untouched. Update
the files in your working folder (`./submission`). In `submission.json`,
set `supersedes` to the previous receipt's `submission_id`. Use the
`aj-` ID here, even if the preprint has a version label such as `v1.0.0`.

Repeat [seal, validate and submit](#prepare-your-submission) in order.
Keep the new receipt and use its ID for admission and the new preprint.

### Look up a local review badge

The Python helper reads local `persistent_id.json` and `decision.json`
records from the legacy publication workflow. Replace the example with
the paper’s saved `persistent_id`. The `aj-` submission ID from the quick
start identifies a submission and cannot provide a badge on its own.

```python
from scitex_agentic_journal import resolve_badge_for_paper

badge = resolve_badge_for_paper("scitex-aj-20260613-sample-paper-a1b2c3")
print(badge.status if badge else "No local decision found")
```

### Submit text files in your browser

If your folder uses `bundle.yaml`, open **Submit** in the journal or run
`scitex-agentic-journal gui open` locally. Choose the YAML file or paste its
contents, then select your text files together. The browser reads them
locally until you choose **Check and submit**.
[Follow the browser steps](docs/dev/author-portal.md#submit-text-files-in-your-browser)
for file limits and help correcting errors.

For a folder with `submission.json`, follow the
[command-line instructions](#prepare-your-submission). For a `bundle.yaml`
folder containing binary files such as a PDF, use
`scitex-agentic-journal submit ./your-bundle/`.

## Architecture

```mermaid
flowchart LR
    subgraph contract["contract path"]
        bundle["submission bundle<br/>(manuscript, evidence report,<br/>review packet, repo commit)"] --> bsubmit["bundle submit"]
        bsubmit --> admission["admission evaluate<br/>(ORCID, repository,<br/>SciTeX form, evidence)"]
        admission --> preprint["preprint create"]
        preprint --> reviews["reviews ingest<br/>(existing report and source)"]
        reviews --> listed["reviews list"]
    end
    subgraph legacy["legacy intake"]
        submit["submit<br/>(Gate-1)"] --> review["review<br/>(default placeholder)"]
        live_record["live review record<br/>for a legacy submission"] --> decide["decide"]
        decide -->|accepted with saved ID| publish["publish<br/>(local handoff)"]
    end
```

<p align="center"><sub><b>Figure 1.</b> How each path handles a review.</sub></p>

For an `aj-` submission, `reviews ingest` files an existing report. It
does not run a reviewer. Use `reviews list` to inspect the filed reports.
Label AI reviews as such. A human editor makes the final decision.

For a legacy `sub_` submission, the default `review` command writes a
placeholder. No model runs. The bundled adapters cannot produce the live
`review.json` that `decide` requires. This rules engine rejects placeholders
and does not read reports filed by `reviews ingest`. For an accepted paper
with a saved persistent ID, `publish` prepares a local handoff.

See the [submission and review design](docs/design/01_contract-submission-and-independent-review.md).

## Five Interfaces

| Interface | Entry point | Current boundary |
|---|---|---|
| CLI | `scitex-agentic-journal` | `bundle`, `admission`, `preprint`, `reviews`, legacy `submit`/`review`/`decide`/`publish`, `gui`; `--help-recursive` lists all |
| Python API | `import scitex_agentic_journal` | `get_submission`, `resolve_badge_for_paper`, `verdict_to_status`, `ReReviewBadge`, `build_hub_resolver`, `HUB_APP_MANIFEST` |
| Django app | `scitex_agentic_journal._django` | Author portal: guidance, text intake, per-user archive, review/decision reads ([contract](docs/dev/author-portal.md)); standalone via `scitex-agentic-journal gui open` |
| MCP | `scitex_agentic_journal._mcp` | With the `[mcp]` extra installed, `scitex-agentic-journal mcp list-tools` lists the local read-only tool `aj_get_submission`. |
| Skills | `scitex-agentic-journal skills list` | Workflow pages for agents, starting at [SKILL.md](src/scitex_agentic_journal/_skills/scitex-agentic-journal/SKILL.md) |

<p align="center"><sub><b>Table 1.</b> Interfaces and their current scope. Fourteen further MCP tools are planned and not served.</sub></p>

## SciTeX Ecosystem

```mermaid
flowchart LR
    clew["scitex-clew"] -->|evidence and rerun schemas| aj["<b>scitex-agentic-journal</b>"]
    lp["scitex-live-paper"] -->|evidence report and review packet| aj
    aj -->|review badge and accepted bundle| lp
    aj -->|optional SAC execution| sac["scitex-agent-container"]
    aj -->|optional direct execution| apptainer["Apptainer"]
    sdk["scitex-sdk"] -->|app runtime and UI shell| aj
    dev["scitex-dev"] -->|repository checks and skills discovery| aj
```

<p align="center"><sub><b>Figure 2.</b> Journal integrations and optional execution paths.</sub></p>

The admission default is `--executor none`. The journal records
executability and reproduction as `not-run`. With `--executor sac`, it
uses **scitex-agent-container** through `sac sandbox exec`. With
`--executor apptainer`, it invokes Apptainer directly. Both paths run
`clew bundle rerun` inside a container when the inputs are ready.

- **scitex-clew** supplies the evidence-bundle and rerun-report formats.
  Journal checks them against bundled schemas. The legacy submission
  command separately calls `clew dag --claims --json`.
- **scitex-live-paper** defines the evidence report and review packet.
  Journal prepares the accepted bundle locally. The host can use
  `build_hub_resolver` to pass a review badge to the viewer.
  Journal uses these formats without importing Live Paper or Clew.
- **scitex-sdk** supplies the UI shell for the Django app mounted by
  **scitex-hub** and the runtime for the standalone GUI.
- **scitex-dev** checks submitted repositories with `linter validate-files`
  and discovers the journal’s skills through the `scitex_dev.skills` entry point.

## Part of SciTeX

`scitex-agentic-journal` is part of [**SciTeX**](https://scitex.ai).

The SciTeX system follows the Four Freedoms for Scientific Research below, inspired by [the Free Software Definition](https://www.gnu.org/philosophy/free-sw.en.html):

>Four Freedoms for Scientific Research
>
>0. The freedom to **run** your research anywhere — your machine, your terms.
>1. The freedom to **study** how every step works — from raw data to final manuscript.
>2. The freedom to **redistribute** your workflows, not just your papers.
>3. The freedom to **modify** any module and share improvements with the community.
>
>AGPL-3.0 — because we believe research infrastructure deserves the same freedoms as the software it runs on.

---

<p align="center">
  <a href="https://scitex.ai" target="_blank"><img src="https://raw.githubusercontent.com/scitex-ai/scitex-dev/main/docs/scitex-icon-navy-inverted.png" alt="SciTeX" width="40"/></a>
</p>
