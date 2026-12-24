#!/usr/bin/env python3
"""Check the verdicts on the authors' answers: form, paper, and one verdict per finding.

usage: { pdftotext inputs/paper.pdf -; pdftotext inputs/supplement.pdf -; } |
       check_verdicts.py outputs/verdicts.json inputs/answers.json inputs/previous-review.json inputs/paper.pdf

Standard input is the text in which quotes are looked up; the last argument is the paper itself.
"""

import hashlib
import json
import re
import sys
import unicodedata

FORMAT = "paper-review-verdicts/0.1"
VERDICTS = {"resolved", "not resolved", "withdrawn"}
SEVERITIES = {"fatal", "major", "minor"}
BASES = {"checked by rule", "judgement"}
TOP = ("format", "paper", "round", "model", "verdicts", "new_findings")
FINDING = ("id", "title", "severity", "basis", "place", "quote", "problem", "evidence", "suggestion")


def squeeze(text):
    """Letters and digits only: line breaks, hyphenation and ligatures do not matter."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", str(text))).lower()


def is_in(quote, haystack):
    return bool(squeeze(quote)) and squeeze(quote) in haystack


def list_form_problems(report, answers, sha256):
    problems = []
    if report["format"] != FORMAT:
        problems.append(f"format is {report['format']!r}, not {FORMAT!r}")
    if report["paper"].get("sha256") != sha256:
        problems.append("paper.sha256 is not that of the paper given")
    if answers["paper"].get("sha256") != sha256:
        problems.append("the answers are about another version of the paper")
    if report["round"] != answers.get("round"):
        problems.append("round is not that of the answers")
    return problems


def list_verdict_problems(verdicts, answered, known, haystack):
    problems = [f"{i}: answered, but it is not in the previous review" for i in answered if i not in known]
    problems += [f"{i}: the answers leave it out" for i in known if i not in answered]
    ids = [v.get("id") for v in verdicts]
    problems += [f"{i}: more than one verdict" for i in sorted({str(i) for i in ids if ids.count(i) > 1})]
    problems += [f"{i}: no verdict" for i in known if i not in ids]
    problems += [f"{i}: a verdict, but not in the previous review" for i in ids if i not in known]
    for v in verdicts:
        name = v.get("id")
        if v.get("verdict") not in VERDICTS:
            problems.append(f"{name}: verdict is {v.get('verdict')!r}")
        problems += [f"{name}: missing {key}" for key in ("reason", "quote", "evidence") if not v.get(key)]
        if v.get("quote") and not is_in(v["quote"], haystack):
            problems.append(f"{name}: the quote is not in the paper")
        if (v.get("verdict") == "not resolved") != bool(v.get("still_missing")):
            problems.append(f"{name}: still_missing belongs to 'not resolved', and only to it")
    return problems


def list_finding_problems(findings, known, haystack):
    problems = []
    seen = set(known)
    for n, finding in enumerate(findings, 1):
        name = finding.get("id") or f"new finding {n}"
        if name in seen:
            problems.append(f"{name}: the id is already used")
        seen.add(name)
        problems += [f"{name}: missing {key}" for key in FINDING if not finding.get(key)]
        if finding.get("caused_by") not in known:
            problems.append(f"{name}: caused_by is {finding.get('caused_by')!r}, not a finding of the previous review")
        if finding.get("severity") not in SEVERITIES:
            problems.append(f"{name}: severity is {finding.get('severity')!r}")
        if finding.get("basis") not in BASES:
            problems.append(f"{name}: basis is {finding.get('basis')!r}")
        if finding.get("quote") and not is_in(finding["quote"], haystack):
            problems.append(f"{name}: the quote is not in the paper")
    return problems


def list_problems(report, answers, previous, paper_text, sha256):
    """Every reason why the verdicts do not pass, as sentences."""
    if not isinstance(report, dict):
        return ["the verdicts are not a JSON object"]
    missing = [f"missing: {key}" for key in TOP if key not in report]
    if missing:
        return missing
    haystack = squeeze(paper_text)
    if not haystack:
        return ["no text of the paper on standard input"]
    known = [f["id"] for f in previous["findings"]]
    answered = [a["id"] for a in answers["answers"]]
    return (
        list_form_problems(report, answers, sha256)
        + list_verdict_problems(report["verdicts"], answered, known, haystack)
        + list_finding_problems(report["new_findings"], known, haystack)
    )


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    with open(sys.argv[4], "rb") as handle:
        sha256 = hashlib.sha256(handle.read()).hexdigest()
    problems = list_problems(*(load(p) for p in sys.argv[1:4]), sys.stdin.read(), sha256)
    end = f"{len(problems)} problem(s)" if problems else "passed"
    sys.stdout.write("\n".join([*problems, end]) + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
