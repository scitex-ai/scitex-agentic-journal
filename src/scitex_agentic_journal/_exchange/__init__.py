"""Exchange between a sealed reviewer and the review tickets of a paper.

A reviewer without network writes files: a report (``paper-review/0.2``) and
later verdicts (``paper-review-verdicts/0.1``). The authors write answers
(``paper-review-answers/0.1``). This package turns those files into review
tickets, replies and closed tickets on a SciTeX Hub, and back into files.

``_inputs`` writes the folder a reviewer reads; ``_check`` holds a reviewer's file against the paper; ``_plan`` decides what to post, as plain data; ``_hub`` talks to the Hub;
``_apply`` carries a plan out. Posting the same file twice posts nothing new.
"""

from __future__ import annotations

from ._apply import apply
from ._check import read_paper, report_problems, verdict_problems
from ._documents import (
    ANSWERS,
    REPORT,
    VERDICTS,
    ExchangeError,
    load_document,
    new_findings,
    next_review,
)
from ._hub import HubTickets, read_key
from ._inputs import Reading, prepare_inputs
from ._plan import Action, plan_answers, plan_findings, plan_verdicts

__all__ = [
    "ANSWERS",
    "REPORT",
    "VERDICTS",
    "Action",
    "ExchangeError",
    "HubTickets",
    "Reading",
    "apply",
    "load_document",
    "new_findings",
    "next_review",
    "plan_answers",
    "plan_findings",
    "plan_verdicts",
    "prepare_inputs",
    "read_key",
    "read_paper",
    "report_problems",
    "verdict_problems",
]

# EOF
