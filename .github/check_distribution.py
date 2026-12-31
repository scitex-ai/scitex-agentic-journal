# stx-allow-file: STX-S001 (reason: CI scanner must not record private matches in a session)
"""Scan tracked files or an unpacked release without logging matched values."""

import hashlib
import subprocess
import sys
from pathlib import Path

from detect_secrets.core.scan import scan_file
from detect_secrets.settings import default_settings


def main(root: Path, layout: str) -> int:
    # The reviewed lines are vendor revisions, synthetic evidence hashes,
    # a synthetic process ID and two invalid URL examples. A change to any
    # line, its number or its package path requires a fresh review.
    reviewed = Path(__file__).with_name("reviewed-lines.txt").read_text().splitlines()
    if layout == "git":
        tracked = subprocess.check_output(["git", "-C", root, "ls-files", "-z"])
        files = [root / name for name in tracked.decode().split("\0") if name]
    else:
        files = [item for item in root.rglob("*") if item.is_file()]
    if not files:
        raise ValueError("No files to scan")
    unknown = 0
    total = 0
    for file in files:
        if file.is_symlink() or not file.is_file():
            raise ValueError("Expected regular files")
        hits = list(scan_file(str(file)))
        if not hits:
            continue
        path = file.relative_to(root)
        lines = file.read_bytes().splitlines()
        if layout == "wheel":
            path = Path("src") / path
        elif layout == "sdist" and len(path.parts) > 1:
            path = Path(*path.parts[1:])
        for hit in hits:
            total += 1
            number = hit.line_number
            digest = hashlib.sha256(lines[number - 1]).hexdigest()
            if f"{digest} {path}:{number}" not in reviewed:
                unknown += 1
    print(f"{layout}: {total} matches, {unknown} unreviewed")
    return int(unknown != 0)


if __name__ == "__main__":
    # Default local detectors only. Never verify matches against online services.
    with default_settings():
        sys.exit(main(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "tree"))
