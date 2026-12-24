"""Run a check script of the reviewer the way the reviewer runs it."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys

from tests.scitex_agentic_journal._exchange import test__check as cases

PAPER = b"%PDF-1.4 a paper"
SHA = hashlib.sha256(PAPER).hexdigest()


def run_script(script, folder, *documents):
    """Exit status of ``script`` on ``documents`` about a small paper."""
    paper = folder / "paper.pdf"
    paper.write_bytes(PAPER)
    names = []
    for n, document in enumerate(documents):
        path = folder / f"{n}.json"
        path.write_text(json.dumps(document).replace(cases.SHA, SHA))
        names.append(str(path))
    done = subprocess.run(
        [sys.executable, "-I", str(script), *names, str(paper)],
        input=cases.TEXT,
        capture_output=True,
        text=True,
    )
    return done.returncode


# EOF
