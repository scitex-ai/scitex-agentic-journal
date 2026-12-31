---
description: |
  [TOPIC] MCP and Python API discovery
  [DETAILS] List tools, schemas and Python entry points.
tags: [scitex-agentic-journal-discovery]
---

# MCP and Python API discovery

## `mcp` group

With the optional `[mcp]` extra installed, list tool names or inspect their
input schemas. Neither command reads a submission or starts a network server.

```bash
scitex-agentic-journal mcp list-tools
scitex-agentic-journal mcp list-tools --json
```

The JSON object has a `tools` list. Its single entry, `aj_get_submission`,
takes a `submission_id`. For a local lookup, see the
[Python example](31_mcp-and-agents.md) or open it from the terminal:

```bash
scitex-agentic-journal skills get 31_mcp-and-agents
```

## Python API discovery

```bash
scitex-agentic-journal list-python-apis
scitex-agentic-journal list-python-apis --json
```

The default output lists one name per line. With `--json`, the `apis` array
contains the same sorted `module:name` entries, such as
`scitex_agentic_journal:get_submission`. The list includes internal
modules such as `_cli`. Optional modules can be missing if their
dependencies are unavailable. See [Python API](03_python-api.md)
for examples of imports.
