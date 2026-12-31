"""The public read port does not require Django initialization or mutate storage."""

import subprocess
import sys


def test_public_read_is_django_free(tmp_path):
    # Arrange
    code = """import sys
from pathlib import Path
from scitex_agentic_journal import get_submission, resolve_badge_for_paper
result = get_submission("missing", home=Path(sys.argv[1]))
assert result == {"submission_id": "missing", "found": False}
assert not any(name in sys.modules for name in ("django", "fastmcp", "mcp"))
assert not Path(sys.argv[1]).exists()
entry = Path(sys.argv[1]) / "submissions" / "sample"
entry.mkdir(parents=True)
(entry / "persistent_id.json").write_text(
    '{"persistent_id":"example"}', encoding="utf-8"
)
(entry / "decision.json").write_text('{"verdict":"revise"}', encoding="utf-8")
badge = resolve_badge_for_paper("example", home=Path(sys.argv[1]))
assert badge.status == "concerns"
assert not any(name in sys.modules for name in ("django", "fastmcp", "mcp"))
"""
    # Act
    result = subprocess.run(
        [sys.executable, "-B", "-c", code, str(tmp_path / "missing")],
        capture_output=True,
        text=True,
        check=False,
    )
    # Assert
    assert result.returncode == 0, result.stderr
