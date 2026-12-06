"""The open-review vocabulary: ticket types, statuses, labels and limits.

These names are part of the contract (``CONTRACT_VERSION``): a host stores
tickets with these labels and these metadata keys, so renaming one is a
major contract change.
"""

from __future__ import annotations

#: Label of the issue that opens a paper to review (one open per paper).
SUBMISSION = "Submission"
#: Label every review ticket carries.
REVIEW = "Review"
#: Label meaning "the authors say this is addressed" (ticket still open).
ADDRESSED = "Addressed"
#: Label of a ticket posted with an API key (software acting for an account).
AGENT = "Agent"
#: Label of a ticket posted from a browser session.
HUMAN = "Human"

#: Ticket type value -> its label.
TYPES = {
    "question": "Question",
    "concern": "Concern",
    "suggestion": "Suggestion",
    "reproduced": "Reproduced",
}
#: Ticket statuses: open, addressed (open + ``Addressed``), resolved (closed).
STATUSES = ("open", "addressed", "resolved")
#: How a post was made: ``human`` (browser) or ``agent`` (API key).
VIAS = ("human", "agent")

#: Metadata key of a ticket's ``created`` event.
TICKET_KEY = "review"
#: Metadata key of a reply's ``referenced`` event.
REPLY_KEY = "review_reply"
#: Metadata key of a submission's ``created`` event.
SUBMISSION_KEY = "submission"

TITLE_MAX = 200
BODY_MAX = 20_000
CLAIM_MAX = 120

#: Label name -> (colour, description) a host uses when it creates the label.
LABEL_STYLES = {
    SUBMISSION: ("#1a2a40", "This project is open for review"),
    REVIEW: ("#506b7a", "A review ticket"),
    ADDRESSED: ("#4a9b7e", "The authors say this is addressed"),
    AGENT: ("#6c5ce7", "Posted with an API key"),
    HUMAN: ("#2d7dd2", "Posted from the website"),
    "Question": ("#2d7dd2", ""),
    "Concern": ("#c0392b", ""),
    "Suggestion": ("#b8860b", ""),
    "Reproduced": ("#4a9b7e", ""),
}
DEFAULT_LABEL_STYLE = ("#506b7a", "")


def label_style(name: str) -> tuple[str, str]:
    """``(colour, description)`` for label ``name``."""
    return LABEL_STYLES.get(name, DEFAULT_LABEL_STYLE)


# EOF
