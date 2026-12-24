"""A claim's graph written by reference reads like one written out."""

from __future__ import annotations

import copy

import pytest
from scitex_agentic_journal._contracts import inline_shared_graphs

SHARED = {
    "nodes": [{"id": "p", "kind": "process"}, {"id": "f", "kind": "input"}],
    "edges": [{"source": "f", "target": "p"}],
}
OWN = {
    "ref": "g1",
    "summary": "one run",
    "nodes": [{"id": "c", "kind": "claim"}, {"id": "f", "kind": "input", "state": "x"}],
    "edges": [{"source": "p", "target": "c"}, {"source": "f", "target": "p"}],
}


@pytest.fixture
def report():
    return {
        "schema_version": "1.6.0",
        "graphs": {"g1": copy.deepcopy(SHARED)},
        "claims": [{"claim_id": "a", "graph": copy.deepcopy(OWN)}],
    }


def test_a_reference_becomes_the_whole_graph(report):
    # Arrange
    expected = {
        "summary": "one run",
        "nodes": [SHARED["nodes"][0], OWN["nodes"][1], OWN["nodes"][0]],
        "edges": [SHARED["edges"][0], OWN["edges"][0]],
    }
    # Act
    inlined, _ = inline_shared_graphs(report)
    # Assert
    assert inlined["claims"][0]["graph"] == expected


def test_the_given_report_is_not_changed(report):
    # Arrange
    before = copy.deepcopy(report)
    # Act
    inline_shared_graphs(report)
    # Assert
    assert report == before


def test_an_unknown_reference_is_an_error(report):
    # Arrange
    report["claims"][0]["graph"]["ref"] = "g2"
    # Act
    _, errors = inline_shared_graphs(report)
    # Assert
    assert errors == ["claim a: graph ref 'g2' names no entry of graphs"]


def test_a_report_with_whole_graphs_comes_back_equal():
    # Arrange
    report = {"claims": [{"claim_id": "a", "graph": SHARED}, {"claim_id": "b"}]}
    # Act
    inlined, _ = inline_shared_graphs(report)
    # Assert
    assert inlined == report
