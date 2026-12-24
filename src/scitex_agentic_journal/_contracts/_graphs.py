"""Resolve the shared graphs of an evidence report (contract 1.5.0 and later).

A report may write a graph that many claims share once, in its top-level
``graphs`` map; a claim's ``graph`` then names it by ``ref`` and adds its own
nodes and edges. A review packet holds the resolved graph of every claim, so a
report has to be resolved before the two are compared or a graph is read.
"""

from __future__ import annotations

import json
from typing import Any


def _resolved(base: dict[str, Any], own: dict[str, Any]) -> dict[str, Any]:
    """The contract's rule: own nodes replace shared ones of the same id."""
    own_nodes = own.get("nodes", [])
    by_id = {n["id"]: n for n in own_nodes}
    base_ids = {n["id"] for n in base["nodes"]}
    nodes = [by_id.get(n["id"], n) for n in base["nodes"]]
    nodes += [n for n in own_nodes if n["id"] not in base_ids]
    edges: dict[str, Any] = {}
    for edge in [*base["edges"], *own.get("edges", [])]:
        edges.setdefault(json.dumps(edge, sort_keys=True), edge)
    graph = {k: v for k, v in base.items() if k not in ("nodes", "edges")}
    graph.update({k: v for k, v in own.items() if k not in ("ref", "nodes", "edges")})
    graph.update(nodes=nodes, edges=list(edges.values()))
    return graph


def inline_shared_graphs(
    report: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Return a copy of ``report`` with every graph written out, and the errors.

    ``report`` must have passed its schema. A ``ref`` that names no entry of
    ``graphs`` is an error, and that claim keeps its graph as it was. A report
    without shared graphs comes back unchanged.
    """
    graphs = report.get("graphs") or {}
    errors: list[str] = []
    claims = []
    for claim in report.get("claims", []):
        graph = claim.get("graph")
        if isinstance(graph, dict) and "ref" in graph:
            if graph["ref"] in graphs:
                claim = {**claim, "graph": _resolved(graphs[graph["ref"]], graph)}
            else:
                errors.append(
                    f"claim {claim.get('claim_id')}: graph ref {graph['ref']!r} "
                    "names no entry of graphs"
                )
        claims.append(claim)
    inlined = {k: v for k, v in report.items() if k != "graphs"}
    if "claims" in report:
        inlined["claims"] = claims
    return inlined, errors
