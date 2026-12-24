#!/usr/bin/env python3
"""Check a review report: its form, the paper it names, and that every quote is in the paper.

usage: pdftotext inputs/paper.pdf - | check_report.py outputs/report.json inputs/paper.pdf
"""

import hashlib
import json
import re
import sys
import unicodedata

RESULTS = {"ready", "minor revision", "major revision", "not checkable"}
DEPTHS = {"paper only", "paper and project", "paper, project and evidence"}
SEVERITIES = {"fatal", "major", "minor"}
BASES = {"checked by rule", "judgement"}
TOP = ("format", "paper", "criteria", "depth", "model", "result", "summary", "findings", "not_checked")
FINDING = ("id", "title", "severity", "basis", "place", "quote", "problem", "evidence", "suggestion")
MAX_FINDINGS = 25
MAX_TITLE_WORDS = 12


def squeeze(text):
    """Letters and digits only: line breaks, hyphenation and ligatures do not matter."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text)).lower()


def list_problems(report, paper_text, paper_sha256):
    """Every reason why the report does not pass, as sentences."""
    if not isinstance(report, dict):
        return ["the report is not a JSON object"]
    problems = [f"missing: {key}" for key in TOP if key not in report]
    if problems:
        return problems
    if report["result"] not in RESULTS:
        problems.append(f"result is {report['result']!r}, not one of {sorted(RESULTS)}")
    if report["depth"] not in DEPTHS:
        problems.append(f"depth is {report['depth']!r}, not one of {sorted(DEPTHS)}")
    if report["paper"].get("sha256") != paper_sha256:
        problems.append("paper.sha256 is not that of the paper given")
    findings = report["findings"]
    if len(findings) > MAX_FINDINGS:
        problems.append(f"{len(findings)} findings, at most {MAX_FINDINGS}")
    if any(f.get("severity") == "fatal" for f in findings) and report["result"] in {"ready", "minor revision"}:
        problems.append(f"a fatal finding, but the result is {report['result']!r}")
    haystack = squeeze(paper_text)
    if not haystack:
        problems.append("no text of the paper on standard input")
    seen = set()
    for n, finding in enumerate(findings, 1):
        name = finding.get("id") or f"finding {n}"
        if name in seen:
            problems.append(f"{name}: the id is used twice")
        seen.add(name)
        gaps = [k for k in FINDING if k not in finding or (k != "evidence" and not finding[k])]
        problems += [f"{name}: missing {key}" for key in gaps]
        if len(str(finding.get("title") or "").split()) > MAX_TITLE_WORDS:
            problems.append(f"{name}: the title has more than {MAX_TITLE_WORDS} words")
        if finding.get("severity") not in SEVERITIES:
            problems.append(f"{name}: severity is {finding.get('severity')!r}")
        if finding.get("basis") not in BASES:
            problems.append(f"{name}: basis is {finding.get('basis')!r}")
        if finding.get("basis") == "checked by rule" and not finding.get("evidence"):
            problems.append(f"{name}: checked by rule, but without evidence")
        quote = squeeze(finding.get("quote") or "")
        if finding.get("quote") and (not quote or quote not in haystack):
            problems.append(f"{name}: the quote is not in the paper")
    return problems


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as handle:
        report = json.load(handle)
    with open(sys.argv[2], "rb") as handle:
        sha256 = hashlib.sha256(handle.read()).hexdigest()
    problems = list_problems(report, sys.stdin.read(), sha256)
    end = f"{len(problems)} problem(s)" if problems else "passed"
    sys.stdout.write("\n".join([*problems, end]) + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
