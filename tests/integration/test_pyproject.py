"""Installation metadata used when building from a source distribution."""

from pathlib import Path

from packaging.requirements import Requirement

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib


def test_static_spdx_metadata_has_a_compatible_build_requirement():
    # Arrange
    source = Path(__file__).resolve().parents[2] / "pyproject.toml"
    metadata = tomllib.loads(source.read_text(encoding="utf-8"))
    # Act
    requirements = {
        req.name: req.specifier
        for req in map(Requirement, metadata["build-system"]["requires"])
    }
    # Assert
    assert (
        "77.0.2" in requirements["setuptools"],
        "77.0.3" in requirements["setuptools"],
        "setuptools-scm" in requirements,
    ) == (False, True, False)
