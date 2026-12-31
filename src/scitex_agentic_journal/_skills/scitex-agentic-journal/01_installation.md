---
description: |
  [TOPIC] Installation
  [DETAILS] `pip install scitex-agentic-journal` (+ optional [mcp] / [dev] extras) and a smoke verify via `scitex-agentic-journal --version`.
tags: [scitex-agentic-journal-installation]
---

# Installation

## Basic install

This source tree declares `requires-python = ">=3.10"`. Use Python 3.10
or newer in the environment where you want to run the journal.

```bash
python -m pip install scitex-agentic-journal
```

This installs the `scitex-agentic-journal` command and the
`scitex_agentic_journal` Python package. If you use `uv` and want all
optional dependencies, run the following command in your active environment.

```bash
uv pip install 'scitex-agentic-journal[all]'
```

## Optional extras

Choose one extra. Quote the brackets so the shell passes them to pip.

```bash
python -m pip install 'scitex-agentic-journal[mcp]'   # + fastmcp for the MCP server
python -m pip install 'scitex-agentic-journal[dev]'   # + pytest, pytest-cov, fastmcp
python -m pip install 'scitex-agentic-journal[all]'   # everything above
```

| Extra   | Provides                                            |
|---------|-----------------------------------------------------|
| `mcp`   | `fastmcp>=2.14.0` for the read-only local tool `aj_get_submission` |
| `dev`   | `pytest`, `pytest-cov`, `pytest-django`, `fastmcp`  |
| `all`   | `dev` + `mcp` (alias used by ecosystem CI template) |

## From source (contributors)

```bash
git clone https://github.com/ywatanabe1989/scitex-agentic-journal.git
cd scitex-agentic-journal
python -m pip install -e '.[dev]'
python -m pytest tests/
```

## Smoke verify

```bash
scitex-agentic-journal --version
scitex-agentic-journal --help
```

Check the installed version and look for `bundle`, `admission`,
`preprint` and `reviews` in the help. For a new submission, follow
[Contract submission](17_contract-submission.md).

## Configuration

See [Environment variables](20_env-vars.md) for more settings.

| Variable | Purpose |
|---|---|
| `SCITEX_AGENTIC_JOURNAL_HOME` | Folder of submissions and records; default `~/.scitex/agentic-journal`. |
| `SCITEX_AGENTIC_JOURNAL_SKILLS_DEST` | Default destination for `scitex-agentic-journal skills install` (overrides `~/.claude/skills/scitex-agentic-journal/`). |
