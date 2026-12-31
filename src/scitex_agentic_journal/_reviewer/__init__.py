"""The paper reviewer: its role, criteria and checks, as files for an agent.

``definition/`` holds plain files that any agent runner can use: ``AGENTS.md``
(the role), ``skills/`` (procedure, criteria, report form, checks),
``settings.yaml`` and ``mcp.yaml``. The two check scripts there need only
Python and ``pdftotext``, because a closed reviewer has no packages at hand;
``tickets validate-report`` and ``validate-verdicts`` ask the same outside.
"""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

from scitex_agentic_journal._records import export_tree, record_lock

DEFAULT_CRITERIA = "default"
DEFAULT_LANGUAGE = "en"
_LANGUAGE = re.compile(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})*")


class ReviewerError(Exception):
    """The reviewer cannot be written as asked, with the reason."""


def _definition():
    return resources.files(__name__).joinpath("definition")


def list_criteria() -> list[str]:
    """Names that ``export_reviewer`` accepts as criteria."""
    prefix = "criteria-"
    skills = _definition().joinpath("skills").iterdir()
    return sorted(s.name[len(prefix) :] for s in skills if s.name.startswith(prefix))


def _set(text: str, name: str, value: str) -> str:
    text, count = re.subn(rf"(?m)^(  {name}: )\S+", rf"\g<1>{value}", text)
    if count != 1:
        raise ReviewerError(f"settings.yaml has no single {name}")
    return text


def export_reviewer(
    out: Path | str,
    *,
    criteria: str = DEFAULT_CRITERIA,
    language: str = DEFAULT_LANGUAGE,
    dry_run: bool = False,
) -> list[str]:
    """Write the reviewer to the new folder ``out``; return its files.

    With ``dry_run`` the choices are checked and nothing is written.
    """
    out = Path(out)
    if out.exists() or out.is_symlink():
        raise ReviewerError(
            f"{out} exists already. Inspect it or choose a new directory."
        )
    if criteria not in list_criteria():
        raise ReviewerError(
            f"no criteria {criteria!r}; there are {', '.join(list_criteria())}"
        )
    if not _LANGUAGE.fullmatch(language):
        raise ReviewerError(f"{language!r} is not a language code such as en or ja")
    with resources.as_file(_definition()) as source:
        files = sorted(
            p.relative_to(source).as_posix()
            for p in source.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        )
        if dry_run:
            return files
        with record_lock(out.parent, directory_only=True):
            if out.exists() or out.is_symlink():
                raise ReviewerError(f"{out} exists already. Choose a new directory.")
            sources = {name: source / name for name in files}
            text = _set(
                sources["settings.yaml"].read_text(encoding="utf-8"),
                "REVIEW_CRITERIA",
                criteria,
            )
            sources["settings.yaml"] = _set(text, "REVIEW_LANGUAGE", language).encode()
            export_tree(out, sources, empty=("inputs", "outputs"), executable=True)
    return files


__all__ = ["ReviewerError", "export_reviewer", "list_criteria"]

# EOF
