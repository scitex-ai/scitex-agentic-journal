"""Validate a contract-based submission bundle (design §3).

A bundle is a directory::

    submission.json         journal manifest (schema: submission 1.0)
    manuscript/             at least one file (PDF and/or LaTeX)
    evidence-report.json    scitex-live-paper.evidence-report 1.x
    review-packet/
        review.json         scitex-live-paper.review-packet 1.x
        review.txt          its text rendering
    references.bib

Validation never stops at the first problem: it collects every finding so
an author fixes the bundle in one pass. A bundle is valid only when there
are no findings.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scitex_agentic_journal._contracts import (
    ContractError,
    inline_shared_graphs,
    journal_schema,
    validate,
    vendored_entry,
    vendored_schema,
)
from scitex_agentic_journal._records import (
    canonical_json,
    file_sha256,
    is_submission_id,
    record_lock,
    record_temporaries,
    sha256_hex,
    write_text_atomic,
)

MANIFEST = "submission.json"
EVIDENCE_REPORT = "evidence-report.json"
PACKET_JSON = "review-packet/review.json"
PACKET_TXT = "review-packet/review.txt"
BIBLIOGRAPHY = "references.bib"
MANUSCRIPT_DIR = "manuscript"

LIVE_PAPER = "scitex-live-paper"
PACKET_SCHEMA_FILE = "review-packet.schema.json"
REPORT_SCHEMA_FILE = "evidence-report.schema.json"
SUPPORTED = "supported"
#: A supported claim with a step declared by hand and not re-run (packet 1.6.0).
DECLARED = "declared_exception"
#: The states of a packet that are counted; a newer format may count others too.
STATES = ("not_supported", "not_checkable", "no_evidence_graph", DECLARED, SUPPORTED)
#: Packet list -> does a claim in it still need inspection?
BUCKETS = {"needs_inspection": True, "declared": False, "supported": False}
#: Longest value quoted in a finding; a claim's graph can hold hundreds of files.
QUOTE_LIMIT = 200


@dataclass(frozen=True)
class Finding:
    """One problem with a bundle; ``code`` is stable for programmatic use."""

    code: str
    message: str
    path: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "path": self.path}


@dataclass
class BundleValidation:
    """Outcome of :func:`validate_bundle`."""

    bundle_dir: Path
    findings: list[Finding] = field(default_factory=list)
    manifest: dict[str, Any] | None = None
    evidence_report: dict[str, Any] | None = None
    review_packet: dict[str, Any] | None = None

    @property
    def ok(self) -> bool:
        return not self.findings

    @property
    def manifest_sha256(self) -> str | None:
        if self.manifest is None:
            return None
        return sha256_hex(canonical_json(self.manifest))

    @property
    def submission_id(self) -> str | None:
        digest = self.manifest_sha256
        return None if digest is None else f"aj-{digest[:16]}"

    def add(self, code: str, message: str, path: str | None = None) -> None:
        self.findings.append(Finding(code, message, path))


def _load_object(
    result: BundleValidation, rel: str, schema_code: str
) -> dict[str, Any] | None:
    path = result.bundle_dir / rel
    if not path.is_file():
        result.add("missing-file", f"required file {rel} is missing", rel)
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        result.add("invalid-json", f"{rel} is not valid JSON: {e}", rel)
        return None
    if not isinstance(document, dict):
        result.add(schema_code, f"{rel} must be a JSON object", rel)
        return None
    return document


def _check_files(result: BundleValidation, manifest: dict[str, Any]) -> None:
    root = result.bundle_dir
    listed: dict[str, str] = manifest.get("files", {})
    on_disk: set[str] = set()
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            result.add(
                "symlink", f"{rel} is a symlink; bundles must hold real files", rel
            )
            continue
        if path.is_dir():
            continue
        if not path.is_file():
            result.add(
                "special-file", f"{rel} is not a regular file (fifo/socket/device)", rel
            )
            continue
        if rel != MANIFEST:
            on_disk.add(rel)
    for rel in sorted(on_disk - set(listed)):
        result.add("unlisted-file", f"{rel} is in the bundle but not in files{{}}", rel)
    for rel in sorted(set(listed) - on_disk):
        result.add("listed-file-missing", f"{rel} is listed but not present", rel)
    for rel in sorted(on_disk & set(listed)):
        expected = listed[rel].removeprefix("sha256:")
        actual = file_sha256(root / rel)
        if actual != expected:
            result.add(
                "hash-mismatch",
                f"{rel} sha256 {actual} does not match the manifest {expected}",
                rel,
            )
    if not any(rel.startswith(f"{MANUSCRIPT_DIR}/") for rel in on_disk):
        result.add("missing-manuscript", "manuscript/ holds no file", MANUSCRIPT_DIR)
    for rel in (PACKET_TXT, BIBLIOGRAPHY):
        if rel not in on_disk:
            result.add("missing-file", f"required file {rel} is missing", rel)


def _check_policies(result: BundleValidation, manifest: dict[str, Any]) -> None:
    parent = manifest.get("supersedes")
    if parent is not None and not is_submission_id(parent):
        result.add(
            "invalid-supersedes",
            "supersedes must be the previous submission ID (aj- followed by 16 "
            "lowercase hexadecimal digits). For a first submission, omit it or use null.",
            MANIFEST,
        )
    for i, dataset in enumerate(manifest.get("data", [])):
        if dataset.get("access") != "public":
            result.add(
                "data-not-public",
                f"data[{i}] {dataset.get('name')!r} has access "
                f"{dataset.get('access')!r}; v1 accepts public data only",
                MANIFEST,
            )
    conversion = manifest.get("conversion")
    if conversion and conversion.get("author_confirmed") is not True:
        result.add(
            "conversion-unconfirmed",
            "the project was converted by an agent but the author has not "
            "confirmed the conversion",
            MANIFEST,
        )


def _check_report(result: BundleValidation, report: dict[str, Any]) -> None:
    try:
        schema = vendored_schema(LIVE_PAPER, REPORT_SCHEMA_FILE)
    except ContractError as e:
        result.add("contract-unavailable", str(e), EVIDENCE_REPORT)
        return
    for err in validate(report, schema):
        result.add("evidence-report-schema", err, EVIDENCE_REPORT)
    ids = [c.get("claim_id") for c in report.get("claims", []) if isinstance(c, dict)]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        result.add(
            "duplicate-claim-id", f"evidence report repeats {dupes}", EVIDENCE_REPORT
        )


def _packet_place(claim: dict[str, Any]) -> tuple[str, str]:
    """(state, list) a packet must give a claim of the evidence report."""
    state = str(claim.get("state"))
    if state != SUPPORTED:
        return state, "needs_inspection"
    if claim.get(DECLARED):
        return DECLARED, "declared"
    return state, "supported"


def _packet_reason(claim: dict[str, Any]) -> Any:
    """The reason a packet gives: for a step declared by hand, why it was declared."""
    return (
        claim[DECLARED]["reason"]
        if _packet_place(claim)[0] == DECLARED
        else claim["reason"]
    )


def _packet_entries(packet: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for bucket in BUCKETS:
        for entry in packet.get(bucket) or []:
            if isinstance(entry, dict):
                out.append((bucket, entry))
    return out


def _check_packet(result: BundleValidation, packet: dict[str, Any]) -> None:
    try:
        vendored_entry(LIVE_PAPER, PACKET_SCHEMA_FILE)
    except ContractError:
        schema = None  # not vendored at all: documented-field fallback below
    else:
        try:
            schema = vendored_schema(LIVE_PAPER, PACKET_SCHEMA_FILE)
        except ContractError as e:  # vendored but tampered: never fall back
            result.add("contract-unavailable", str(e), PACKET_JSON)
            return
    if schema is not None:
        for err in validate(packet, schema):
            result.add("review-packet-schema", err, PACKET_JSON)
        return
    # No vendored packet schema: check the documented required fields.
    if packet.get("schema") != "scitex-live-paper.review-packet":
        result.add(
            "review-packet-schema",
            "schema is not scitex-live-paper.review-packet",
            PACKET_JSON,
        )
    version = str(packet.get("schema_version", ""))
    if not version.startswith("1."):
        result.add(
            "review-packet-schema",
            f"schema_version {version!r} is not 1.x",
            PACKET_JSON,
        )
    for key in ("needs_inspection", "supported"):
        if not isinstance(packet.get(key), list):
            result.add("review-packet-schema", f"{key} must be a list", PACKET_JSON)


def _packet_fields() -> set[str] | None:
    """Fields the packet format has for one claim; ``None`` if it is not known."""
    try:
        schema = vendored_schema(LIVE_PAPER, PACKET_SCHEMA_FILE)
        return set(schema["$defs"]["entry"]["properties"])
    except (ContractError, KeyError):
        return None


def _contains(packet_value: Any, report_value: Any) -> bool:
    """True when the packet states everything the report states.

    Objects may gain keys in the packet (e.g. ``source.value_reported``);
    every report key must be present with a contained value. Lists must have
    the same length with contained items; scalars must be equal.
    """
    if isinstance(report_value, dict):
        return isinstance(packet_value, dict) and all(
            k in packet_value and _contains(packet_value[k], v)
            for k, v in report_value.items()
        )
    if isinstance(report_value, list):
        return (
            isinstance(packet_value, list)
            and len(packet_value) == len(report_value)
            and all(_contains(p, r) for p, r in zip(packet_value, report_value))
        )
    return packet_value == report_value


def _quoted(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= QUOTE_LIMIT else f"{text[:QUOTE_LIMIT]}... (cut)"


def _check_consistency(
    result: BundleValidation,
    manifest: dict[str, Any],
    report: dict[str, Any],
    packet: dict[str, Any],
) -> None:
    """The packet is what reviewers read: it must say what the report says.

    Every field of a report claim that the packet format has must appear
    unchanged in its packet entry (the packet may only add presentation fields
    such as ``label`` or ``graph_url``). A claim that rests on a step declared by
    hand has its own state in the packet, and gives the reason of the declaration.
    A provider may write further fields into its report that the packet format
    does not have; the packet may leave those out, but not change them.
    """
    claims = {
        str(c["claim_id"]): c
        for c in report.get("claims", [])
        if isinstance(c, dict) and "claim_id" in c
    }
    entries = _packet_entries(packet)
    packet_ids = sorted(str(e.get("claim_id")) for _, e in entries)
    if packet_ids != sorted(claims):
        result.add(
            "packet-report-claims",
            f"packet claims {packet_ids} differ from the evidence report's "
            f"{sorted(claims)}",
            PACKET_JSON,
        )
    states = [str(e.get("state")) for _, e in entries]
    for state in STATES:
        count = (packet.get("counts") or {}).get(state)
        if count is not None and count != states.count(state):
            result.add(
                "packet-counts",
                f"packet counts {count} claim(s) as {state!r} but lists {states.count(state)}",
                PACKET_JSON,
            )
    packet_fields = _packet_fields()
    for bucket, entry in entries:
        cid = str(entry.get("claim_id"))
        claim = claims.get(cid)
        if claim is None:
            continue
        for key, value in {**claim, "reason": _packet_reason(claim)}.items():
            if key not in entry:
                if packet_fields is not None and key not in packet_fields:
                    continue
                result.add(
                    "packet-report-field",
                    f"claim {cid}: packet entry lacks report field {key!r}",
                    PACKET_JSON,
                )
            elif key == "state":
                continue  # compared below: the packet has a state of its own for a declared step
            elif not _contains(entry[key], value):
                result.add(
                    "packet-report-field",
                    f"claim {cid}: packet {key} {_quoted(entry[key])} != "
                    f"report {_quoted(value)}",
                    PACKET_JSON,
                )
        state, place = _packet_place(claim)
        if "state" in entry and entry["state"] != state:
            result.add(
                "packet-report-state",
                f"claim {cid}: packet state {_quoted(entry['state'])} != "
                f"{_quoted(state)}, which the report gives",
                PACKET_JSON,
            )
        should_inspect = BUCKETS[place]
        if bool(entry.get("needs_inspection")) != should_inspect or bucket != place:
            result.add(
                "packet-inspection-flag",
                f"claim {cid}: must be listed under {place!r} with needs_inspection "
                f"{should_inspect} for state {state!r}",
                PACKET_JSON,
            )
    for cid in manifest.get("main_claims", []):
        if cid not in claims:
            result.add(
                "main-claim-unknown",
                f"main claim {cid!r} is not a registered claim in the evidence report",
                MANIFEST,
            )


def validate_bundle(bundle_dir: Path | str) -> BundleValidation:
    """Validate a bundle directory and return every finding."""
    root = Path(bundle_dir).expanduser().resolve()
    result = BundleValidation(bundle_dir=root)
    if not root.is_dir():
        result.add("not-a-directory", f"bundle path is not a directory: {root}")
        return result
    manifest = _load_object(result, MANIFEST, "manifest-schema")
    if manifest is not None:
        errors = validate(manifest, journal_schema("submission"))
        for err in errors:
            result.add("manifest-schema", err, MANIFEST)
        if not errors:
            result.manifest = manifest
            _check_files(result, manifest)
            _check_policies(result, manifest)
    report = _load_object(result, EVIDENCE_REPORT, "evidence-report-schema")
    contract_ok = report is not None
    if report is not None:
        result.evidence_report = report
        before = len(result.findings)
        _check_report(result, report)
        contract_ok = len(result.findings) == before
        if contract_ok:
            # Packets and later stages read each claim's whole graph.
            report, errors = inline_shared_graphs(report)
            result.evidence_report = report
            for err in errors:
                result.add("evidence-report-graph", err, EVIDENCE_REPORT)
            contract_ok = not errors
    packet = _load_object(result, PACKET_JSON, "review-packet-schema")
    if packet is not None:
        result.review_packet = packet
        before = len(result.findings)
        _check_packet(result, packet)
        contract_ok = contract_ok and len(result.findings) == before
    else:
        contract_ok = False
    # Cross-checks assume both files honour their contracts; a schema
    # failure is already a finding and must not crash the validator.
    if result.manifest is not None and contract_ok:
        _check_consistency(result, result.manifest, report, packet)
    return result


def seal_bundle(bundle_dir: Path | str) -> dict[str, str]:
    """Rewrite ``submission.json``'s ``files`` map from the files on disk.

    Every regular file except the manifest is hashed; nothing else in the
    manifest changes. Symlinks are refused rather than followed. Returns the
    new ``files`` map. Run :func:`validate_bundle` afterwards: sealing does
    not make an otherwise invalid bundle valid.
    """
    root = Path(bundle_dir).expanduser().resolve()
    with record_lock(root, directory_only=True):
        return _seal_locked(root)


def _seal_locked(root: Path) -> dict[str, str]:
    manifest_path = root / MANIFEST
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError(f"{manifest_path} must hold a JSON object")
    files: dict[str, str] = {}
    scratch = root / ("journal-seal-" + sha256_hex(bytes(root)) + ".json")
    partials = set(record_temporaries(scratch))
    for path in sorted(root.rglob("*")):
        if path in partials:
            continue
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError(f"{rel} is a symlink; bundles must hold real files")
        if not path.is_dir() and not path.is_file():
            raise ValueError(f"{rel} is not a regular file (fifo/socket/device)")
        if path.is_file() and rel != MANIFEST:
            files[rel] = "sha256:" + file_sha256(path)
    manifest["files"] = files
    write_text_atomic(
        manifest_path, json.dumps(manifest, indent=1) + "\n", scratch=scratch
    )
    return files
