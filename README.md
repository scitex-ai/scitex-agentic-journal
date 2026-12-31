# SciTeX Agentic Journal (<code>scitex-agentic-journal</code>)

<p align="center">
  <a href="https://scitex.ai">
    <img src="https://raw.githubusercontent.com/scitex-ai/.github/7dcc33cc93d44983710e5e3b19a73853766c2483/profile/assets/scitex-icon.png" alt="SciTeX" width="80">
  </a>
</p>

<p align="center"><b>A journal substrate where submissions are checked against their own evidence, and reviews from any source are filed per claim.</b></p>

<p align="center">
  <a href="src/scitex_agentic_journal/_skills/scitex-agentic-journal/SKILL.md">Full Documentation</a> · <code>uv pip install "scitex-agentic-journal[all]"</code>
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

## Quick Start

```bash
scitex-agentic-journal bundle seal     ./submission      # hash every file into submission.json
scitex-agentic-journal bundle validate ./submission      # check against the submission contract
scitex-agentic-journal bundle submit   ./submission      # record it as aj-<16 hex digits>
scitex-agentic-journal admission evaluate aj-0123456789abcdef
scitex-agentic-journal preprint create   aj-0123456789abcdef v1.0.0 --dry-run
scitex-agentic-journal reviews ingest    aj-0123456789abcdef report.json source.json
```

Records are written under `$SCITEX_AGENTIC_JOURNAL_HOME/submissions/<id>/`
(default `~/.scitex/agentic-journal`). Every command takes `--json`. The bundle
layout and admission checks are described in the
[contract-submission skill](src/scitex_agentic_journal/_skills/scitex-agentic-journal/17_contract-submission.md);
runnable Gate-1 demos live in [`examples/`](examples/README.md).

From Python, a host reads the paper-level verdict for a persistent ID:

```python
from scitex_agentic_journal import resolve_badge_for_paper

badge = resolve_badge_for_paper("scitex-aj-20260613-sample-paper-a1b2c3")
print(badge.status if badge else "No local decision found")
```

## Installation

```bash
uv pip install "scitex-agentic-journal[all]"
```

Requires Python >= 3.10. Running author code during admission additionally
needs `scitex-agent-container>=0.42.0` (`--executor sac`) or Apptainer
(`--executor apptainer`).

## Architecture

```mermaid
flowchart LR
    subgraph contract["contract path"]
        bundle["submission bundle<br/>(manuscript, evidence report,<br/>review packet, repo commit)"] --> bsubmit["bundle submit"]
        bsubmit --> admission["admission evaluate<br/>(ORCID, repository,<br/>SciTeX form, evidence)"]
        admission --> preprint["preprint create"]
        preprint --> reviews["reviews ingest<br/>(per-claim findings)"]
    end
    subgraph legacy["legacy intake"]
        submit["submit<br/>(Gate-1)"] --> review["review"]
        review --> decide["decide"]
        decide --> publish["publish<br/>(persistent ID, hand-off)"]
        decide --> badge["re-review badge"]
    end
```

<p align="center"><sub><b>Figure 1.</b> The two intake paths. Each stage writes a record under <code>$SCITEX_AGENTIC_JOURNAL_HOME/submissions/&lt;id&gt;/</code>.</sub></p>

The contract path covers the stages before review. The legacy intake carries
a submission through review, decision and publish; `decide` refuses review
records that do not come from a live adapter. The design is in
[docs/design/01_contract-submission-and-independent-review.md](docs/design/01_contract-submission-and-independent-review.md).

## Four Interfaces

| Interface | Entry point | Current boundary |
|---|---|---|
| CLI | `scitex-agentic-journal` | `bundle`, `admission`, `preprint`, `reviews`, legacy `submit`/`review`/`decide`/`publish`, `gui`; `--help-recursive` lists all |
| Python API | `import scitex_agentic_journal` | `get_submission`, `resolve_badge_for_paper`, `verdict_to_status`, `ReReviewBadge`, `build_hub_resolver`, `HUB_APP_MANIFEST` |
| Django app | `scitex_agentic_journal._django` | Author portal: guidance, text intake, per-user archive, review/decision reads ([contract](docs/dev/author-portal.md)); standalone via `scitex-agentic-journal gui open` |
| MCP | `scitex_agentic_journal._mcp` | One read-only tool, `aj_get_submission`, on the local archive; `mcp list-tools` shows it |
| Skills | `scitex-agentic-journal skills list` | Workflow pages for agents, starting at [SKILL.md](src/scitex_agentic_journal/_skills/scitex-agentic-journal/SKILL.md) |

<p align="center"><sub><b>Table 1.</b> Interfaces and their current scope. Fourteen further MCP tools are planned and not served.</sub></p>

## SciTeX Ecosystem

```mermaid
flowchart LR
    clew["scitex-clew"] -->|evidence-bundle, rerun-report<br/>vendored schema; clew CLI, no import| aj["<b>scitex-agentic-journal</b>"]
    lp["scitex-live-paper"] -->|evidence-report, review-packet<br/>vendored schema, no import| aj
    aj -->|re-review badge, accepted bundle<br/>no import| lp
    aj -->|sac sandbox exec<br/>CLI| sac["scitex-agent-container"]
    sdk["scitex-sdk"] -->|app runtime, UI shell| aj
    dev["scitex-dev"] -->|linter validate-files<br/>skills entry point| aj
```

<p align="center"><sub><b>Figure 2.</b> scitex-agentic-journal and the packages it is most often used with.</sub></p>

- **scitex-clew** owns the claim and provenance model. The journal validates its released evidence-bundle and rerun-report formats from vendored schemas, runs `clew dag --claims --json` at Gate-1 and `clew bundle rerun` inside the sandbox; it never imports clew.
- **scitex-live-paper** owns the evidence-report and review-packet contracts the bundle carries, and the viewer. The journal produces the paper-level re-review badge (`ReReviewBadge`, handed to live-paper's `BundleContext.re_review_badge` by the host resolver) and the accepted-bundle envelope; neither package imports the other.
- **scitex-agent-container** runs author code for the executability and reproduction checks through its public `sac sandbox exec` CLI.
- **scitex-sdk** supplies the app runtime and UI shell for the Django app and the standalone GUI; **scitex-hub** mounts that app.
- **scitex-dev** runs the SciTeX-form lint on submitted repositories and discovers this package's skills through the `scitex_dev.skills` entry point.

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
