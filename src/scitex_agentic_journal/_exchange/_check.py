"""Check a reviewer's files against the paper: form, version, and every quote.

``load_document`` accepts what can be posted. These checks ask for more, and are
meant to run once more after the reviewer has finished, outside its container:
the file names the paper it was given, nothing is missing, and each quote is
really in the paper. They cannot tell whether a finding is right.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ._documents import REPORT, VERDICTS, ExchangeError

RESULTS = ("ready", "minor revision", "major revision", "not checkable")
DEPTHS = ("paper only", "paper and project", "paper, project and evidence")
SEVERITIES = ("fatal", "major", "minor")
BASES = ("checked by rule", "judgement")
JUDGED = ("resolved", "not resolved", "withdrawn")
MAX_FINDINGS = 25
MAX_TITLE_WORDS = 12
PDF_TIMEOUT_S = 120

_REPORT_KEYS = (
    "paper",
    "criteria",
    "depth",
    "model",
    "result",
    "summary",
    "findings",
    "not_checked",
)
_VERDICT_KEYS = ("paper", "round", "model", "verdicts", "new_findings")
_FINDING_KEYS = (
    "id",
    "title",
    "severity",
    "basis",
    "place",
    "quote",
    "problem",
    "suggestion",
)


def squeeze(text: Any) -> str:
    """Letters and digits only: line breaks, hyphens and ligatures do not matter."""
    plain = unicodedata.normalize("NFKC", str(text))
    return re.sub(r"[\W_]+", "", plain).lower()


def read_paper(paper: Path | str, *more: Path | str) -> tuple[str, str]:
    """``(sha256 of the paper, text of the paper and of every further PDF)``."""
    texts = []
    for pdf in (paper, *more):
        try:
            done = subprocess.run(
                ["pdftotext", str(Path(pdf).resolve()), "-"],
                capture_output=True,
                timeout=PDF_TIMEOUT_S,
                check=True,
            )
        except FileNotFoundError:
            raise ExchangeError("pdftotext (poppler) is not installed") from None
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise ExchangeError(f"{pdf}: no text could be read ({exc})") from None
        texts.append(done.stdout.decode("utf-8", "replace"))
    text = "\n".join(texts)
    if not squeeze(text):
        raise ExchangeError(f"{paper}: the PDF holds no text, so no quote can be found")
    return hashlib.sha256(Path(paper).read_bytes()).hexdigest(), text


def _head(data: Any, expected: str, keys: Iterable[str], lists: Iterable[str]) -> list:
    """What is wrong with the outer form; later checks need it to be right."""
    if not isinstance(data, dict):
        return ["the file is not a JSON object"]
    if data.get("format") != expected:
        return [f"format is {data.get('format')!r}, not {expected!r}"]
    problems = [f"missing: {key}" for key in keys if key not in data]
    if "paper" in data and not isinstance(data["paper"], dict):
        problems.append("paper is not an object")
    for key in lists:
        rows = data.get(key, [])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            problems.append(f"{key} is not a list of objects")
    return problems


def _repeated(ids: list) -> list[str]:
    names = [str(i) for i in ids]
    return sorted({name for name in names if names.count(name) > 1})


def _quote_problem(name: str, quote: Any, haystack: str) -> list[str]:
    needle = squeeze(quote)
    if not quote or (needle and needle in haystack):
        return []  # an absent quote is reported as missing
    return [f"{name}: the quote is not in the paper"]


def _finding_problems(name: str, finding: dict, haystack: str) -> list[str]:
    problems = [f"{name}: missing {k}" for k in _FINDING_KEYS if not finding.get(k)]
    if "evidence" not in finding:
        problems.append(f"{name}: missing evidence")
    for key, allowed in (("severity", SEVERITIES), ("basis", BASES)):
        if finding.get(key) and finding[key] not in allowed:
            problems.append(f"{name}: {key} is {finding[key]!r}")
    if len(str(finding.get("title") or "").split()) > MAX_TITLE_WORDS:
        problems.append(f"{name}: the title has more than {MAX_TITLE_WORDS} words")
    if finding.get("basis") == "checked by rule" and not finding.get("evidence"):
        problems.append(f"{name}: checked by rule, but without evidence")
    return problems + _quote_problem(name, finding.get("quote"), haystack)


def report_problems(report: Any, paper_sha256: str, paper_text: str) -> list[str]:
    """Every reason why a review report does not pass, as sentences."""
    problems = _head(report, REPORT, _REPORT_KEYS, ("findings",))
    if problems:
        return problems
    for key, allowed in (("result", RESULTS), ("depth", DEPTHS)):
        if report[key] not in allowed:
            problems.append(f"{key} is {report[key]!r}, not one of {list(allowed)}")
    if report["paper"].get("sha256") != paper_sha256:
        problems.append("paper.sha256 is not that of the paper given")
    findings = report["findings"]
    if len(findings) > MAX_FINDINGS:
        problems.append(f"{len(findings)} findings, at most {MAX_FINDINGS}")
    if report["result"] in ("ready", "minor revision") and any(
        f.get("severity") == "fatal" for f in findings
    ):
        problems.append(f"a fatal finding, but the result is {report['result']!r}")
    problems += [
        f"{i}: the id is used twice" for i in _repeated([f.get("id") for f in findings])
    ]
    haystack = squeeze(paper_text)
    for n, finding in enumerate(findings, 1):
        name = str(finding.get("id") or f"finding {n}")
        problems += _finding_problems(name, finding, haystack)
    return problems


def _one_verdict_each(judged: list, answered: list, known: list) -> list[str]:
    return (
        [f"{i}: answered, but not in the previous review" for i in answered if i not in known]
        + [f"{i}: the answers leave it out" for i in known if i not in answered]
        + [f"{i}: more than one verdict" for i in _repeated(judged)]
        + [f"{i}: no verdict" for i in known if i not in judged]
        + [f"{i}: a verdict, but not in the previous review" for i in judged if i not in known]
    )


def verdict_problems(
    verdicts: Any, answers: dict, previous: dict, paper_sha256: str, paper_text: str
) -> list[str]:
    """Every reason why the verdicts on the authors' answers do not pass.

    ``answers`` and ``previous`` are the files the reviewer was given, already
    read with ``load_document``.
    """
    problems = _head(verdicts, VERDICTS, _VERDICT_KEYS, ("verdicts", "new_findings"))
    if problems:
        return problems
    if verdicts["paper"].get("sha256") != paper_sha256:
        problems.append("paper.sha256 is not that of the paper given")
    if (answers.get("paper") or {}).get("sha256") != paper_sha256:
        problems.append("the answers are about another version of the paper")
    if verdicts["round"] != answers["round"]:
        problems.append("round is not that of the answers")
    known = [f["id"] for f in previous["findings"]]
    problems += _one_verdict_each(
        [v.get("id") for v in verdicts["verdicts"]],
        [a["id"] for a in answers["answers"]],
        known,
    )
    haystack = squeeze(paper_text)
    for n, row in enumerate(verdicts["verdicts"], 1):
        name = str(row.get("id") or f"verdict {n}")
        if row.get("verdict") not in JUDGED:
            problems.append(f"{name}: verdict is {row.get('verdict')!r}")
        problems += [
            f"{name}: missing {k}" for k in ("reason", "quote", "evidence") if not row.get(k)
        ]
        if (row.get("verdict") == "not resolved") != bool(row.get("still_missing")):
            problems.append(f"{name}: still_missing belongs to 'not resolved' only")
        problems += _quote_problem(name, row.get("quote"), haystack)
    new = verdicts["new_findings"]
    problems += [
        f"{i}: the id is already used"
        for i in _repeated([*known, *(f.get("id") for f in new)])
    ]
    for n, finding in enumerate(new, 1):
        name = str(finding.get("id") or f"new finding {n}")
        if finding.get("caused_by") not in known:
            problems.append(
                f"{name}: caused_by is {finding.get('caused_by')!r}, "
                "not a finding of the previous review"
            )
        problems += _finding_problems(name, finding, haystack)
    return problems


# EOF
