"""Installed leaf metadata registers guidance with the shared dispatcher."""

from __future__ import annotations

import os
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib


@pytest.mark.parametrize("group", ["scitex_dev.docs", "scitex_dev.skills"])
def test_source_declares_skill_discovery(group):
    # Arrange
    source = Path(__file__).resolve().parents[2] / "pyproject.toml"
    project = tomllib.loads(source.read_text(encoding="utf-8"))["project"]
    # Act
    entries = project["entry-points"][group]
    # Assert
    assert entries.get("scitex-agentic-journal") == "scitex_agentic_journal"


@pytest.fixture
def installed_journal():
    try:
        return distribution("scitex-agentic-journal")
    except PackageNotFoundError:
        if os.environ.get("SCITEX_AGENTIC_JOURNAL_SOURCE_ONLY") != "1":
            raise
        pytest.skip("Source-only run without installed journal metadata")


@pytest.mark.parametrize("group", ["scitex_dev.docs", "scitex_dev.skills"])
def test_installed_metadata_registers_skill_discovery(group, installed_journal):
    # Arrange
    installed = installed_journal
    # Act
    entries = {
        entry.name: entry.value
        for entry in installed.entry_points
        if entry.group == group
    }
    # Assert
    assert entries.get("scitex-agentic-journal") == "scitex_agentic_journal"
