"""The open-review domain is reachable from the package top and framework-free."""

from __future__ import annotations

import subprocess
import sys

_PROBE = """
import sys
import scitex_agentic_journal
before = {m for m in sys.modules if m == "django" or m.startswith("django.")}
from scitex_agentic_journal import open_review
store = open_review.MemoryReviewStore()
owner = open_review.Viewer("o", authenticated=True, can_view=True, is_owner=True)
open_review.submit(store, owner, paper_title="p", live_paper_path="/l/")
after = {m for m in sys.modules if m == "django" or m.startswith("django.")}
print(sorted(after - before))
"""


def test_open_review_is_a_package_top_attribute():
    # Arrange
    import scitex_agentic_journal as aj

    # Act
    module = aj.open_review
    # Assert
    assert "open_review" in aj.__all__ and module.CONTRACT_VERSION


def test_using_the_domain_imports_no_django():
    # Arrange
    argv = [sys.executable, "-c", _PROBE]
    # Act
    out = subprocess.run(argv, capture_output=True, text=True, check=True).stdout
    # Assert
    assert out.strip() == "[]"


def test_no_domain_module_imports_django():
    # Arrange
    import re
    from pathlib import Path

    import scitex_agentic_journal._open_review as pkg

    sources = Path(pkg.__file__).parent.glob("*.py")
    pattern = re.compile(r"^\s*(import|from)\s+django\b", re.MULTILINE)
    # Act
    offenders = [p.name for p in sources if pattern.search(p.read_text("utf-8"))]
    # Assert
    assert offenders == []


# EOF
