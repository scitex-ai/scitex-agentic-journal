"""Tests for the live Django submission surface — handlers + real reads.

Covers :func:`handlers.submit` (POST → Gate-1 → persist) and the
real-record :func:`views.submissions_index` /
:func:`views.submission_detail`. Network-free: the failure path uses
a locally-rejected bundle (malformed ORCID, same shape as the CLI
test), and the success path monkeypatches the two ``_submit``
seams the handler calls.
"""

from __future__ import annotations

import cProfile
import json
import os
from pathlib import Path

import re as _re

import pytest


@pytest.fixture(autouse=True, scope="module")
def _configure_django() -> None:
    import django
    from django.conf import settings

    if not settings.configured:
        settings.configure(
            DEBUG=False,
            ALLOWED_HOSTS=["testserver", "localhost"],
            INSTALLED_APPS=[
                "django.contrib.contenttypes",
                "django.contrib.auth",
                "django.contrib.staticfiles",
                "scitex_sdk.app",
                "scitex_sdk.ui",
                "scitex_agentic_journal._django",
            ],
            # The SDK UI config autowires dev middleware/processors in
            # ready() — explicitly off under test.
            SCITEX_UI_AUTOWIRE_INSPECTOR=False,
            STATIC_URL="/static/",
            STORAGES={
                "default": {
                    "BACKEND": "django.core.files.storage.FileSystemStorage",
                },
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
                },
            },
            TEMPLATES=[
                {
                    "BACKEND": "django.template.backends.django.DjangoTemplates",
                    "DIRS": [],
                    "APP_DIRS": True,
                    "OPTIONS": {},
                }
            ],
            DATABASES={
                "default": {
                    "ENGINE": "django.db.backends.sqlite3",
                    "NAME": ":memory:",
                }
            },
            ROOT_URLCONF="tests._django_test_urls",
            USE_TZ=True,
        )
        django.setup()
    elif "testserver" not in settings.ALLOWED_HOSTS:
        settings.ALLOWED_HOSTS = [*settings.ALLOWED_HOSTS, "testserver"]


@pytest.fixture
def _home(tmp_path: Path):
    # Arrange — real env-var swap (NM002-compliant): point persist at tmp.
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(tmp_path / "home")
    try:
        yield tmp_path / "home"
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original


def _client():
    from django.test import Client

    return Client()


def _seed_gate1(home: Path) -> str:
    sid = "sub_2026_10_19_aaaaaa"
    sub = home / "submissions" / sid
    sub.mkdir(parents=True)
    (sub / "gate1.json").write_text(
        json.dumps({"submission_id": sid, "gate": "gate1"}),
        encoding="utf-8",
    )
    return sid


def _seed_decision(home: Path, sid: str, verdict: str = "accept") -> None:
    (home / "submissions" / sid / "decision.json").write_text(
        json.dumps({"record": {"verdict": verdict}}), encoding="utf-8"
    )


# ----- read surface -------------------------------------------------------


def test_index_empty_home_submissions(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = json.loads(_client().get("/aj/archive/").content)
    # Assert
    assert body["submissions"] == []


def test_index_empty_home_placeholder(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = json.loads(_client().get("/aj/archive/").content)
    # Assert
    assert body["placeholder"] is True


def test_index_lists_persisted_submission_not_placeholder(_home: Path) -> None:
    # Arrange
    _seed_gate1(_home)
    # Act
    body = json.loads(_client().get("/aj/archive/").content)
    # Assert
    assert body["placeholder"] is False


def test_index_lists_persisted_submission_id(_home: Path) -> None:
    # Arrange
    sid = _seed_gate1(_home)
    # Act
    body = json.loads(_client().get("/aj/archive/").content)
    # Assert
    assert [r["submission_id"] for r in body["submissions"]] == [sid]


def test_contract_archive_and_detail_follow_intake_commit(_home: Path) -> None:
    # Arrange
    sid = "aj-0123456789abcdef"
    folder = _home / "submissions" / sid
    (folder / "bundle").mkdir(parents=True)
    pending = folder / ".intake.json.tmp-123"
    pending.write_text(json.dumps({"submission_id": sid}), encoding="utf-8")
    client = _client()
    detail = f"/aj/submissions/{sid}/"
    # Act
    before = client.get("/aj/archive/")
    missing = client.get(detail)
    pending.rename(folder / "intake.json")
    after = client.get("/aj/archive/")
    found = client.get(detail)
    # Assert
    assert (
        before.status_code == after.status_code == found.status_code == 200
        and before.json()["submissions"] == []
        and missing.status_code == 404
        and missing.json() == {"submission_id": sid, "found": False}
        and [row["submission_id"] for row in after.json()["submissions"]] == [sid]
        and found.json()["found"] is True
        and found.json()["submission_id"] == sid
    )


def test_share_reads_only_intake_identifier_and_decision(_home: Path) -> None:
    # Arrange
    sid = "aj-0123456789abcdef"
    folder = _home / "submissions" / sid
    folder.mkdir(parents=True)
    _seed_decision(_home, sid, "revise")
    url = f"/aj/submissions/{sid}/share/"
    client = _client()
    profile = cProfile.Profile()
    # Act
    pending = client.get(url)
    (folder / "intake.json").write_text(
        json.dumps({"submission_id": sid}), encoding="utf-8"
    )
    fallback = client.get(url)
    (folder / "persistent_id.json").write_text(
        json.dumps({"record": {"persistent_id": "pid-1"}}), encoding="utf-8"
    )
    response = profile.runcall(client.get, url)
    # Assert
    assert (
        pending.status_code == 404
        and pending.json() == {"submission_id": sid, "found": False}
        and fallback.json()["share"] == {"submission_id": sid}
        and response.status_code == 200
        and response.json()
        == {
            "submission_id": sid,
            "persistent_id": "pid-1",
            "verdict": "revise",
            "share": {"persistent_id": "pid-1"},
        }
        and _json_reads(profile) == 3
    )


def test_validator_reads_each_record_once(_home: Path) -> None:
    # Arrange
    sid = "aj-0123456789abcdef"
    folder = _home / "submissions" / sid
    folder.mkdir(parents=True)
    gate = {"submission_id": sid, "gate": "gate1"}
    review = {"record": {"adapter": "sample-review"}}
    (folder / "gate1.json").write_text(json.dumps(gate), encoding="utf-8")
    (folder / "review.json").write_text(json.dumps(review), encoding="utf-8")
    url = f"/aj/submissions/{sid}/validator/"
    client = _client()
    profile = cProfile.Profile()
    # Act
    pending = client.get(url)
    (folder / "intake.json").write_text(
        json.dumps({"submission_id": sid}), encoding="utf-8"
    )
    response = profile.runcall(client.get, url)
    # Assert
    assert (
        pending.status_code == 404
        and pending.json() == {"error": "submission-not-found"}
        and response.status_code == 200
        and response.json()["gate1_record"] == gate
        and response.json()["review_record"] == review
        and response.json()["recorded"] is True
        and _json_reads(profile) == 3
    )


def test_detail_unknown_status_404(_home: Path) -> None:
    # Arrange
    _home
    # Act
    response = _client().get("/aj/submissions/nope/")
    # Assert
    assert response.status_code == 404


def test_detail_unknown_found_false(_home: Path) -> None:
    # Arrange
    _home
    # Act
    response = _client().get("/aj/submissions/nope/")
    # Assert
    assert json.loads(response.content)["found"] is False


def test_detail_known_status_200(_home: Path) -> None:
    # Arrange
    sub = _home / "submissions" / "sub_1"
    sub.mkdir(parents=True)
    (sub / "gate1.json").write_text(json.dumps({"gate": "gate1"}), encoding="utf-8")
    _seed_decision(_home, "sub_1")
    # Act
    response = _client().get("/aj/submissions/sub_1/")
    # Assert
    assert response.status_code == 200


def test_detail_known_found_true(_home: Path) -> None:
    # Arrange
    sub = _home / "submissions" / "sub_1"
    sub.mkdir(parents=True)
    (sub / "gate1.json").write_text(json.dumps({"gate": "gate1"}), encoding="utf-8")
    _seed_decision(_home, "sub_1")
    # Act
    response = _client().get("/aj/submissions/sub_1/")
    # Assert
    assert json.loads(response.content)["found"] is True


def test_detail_known_verdict(_home: Path) -> None:
    # Arrange
    sub = _home / "submissions" / "sub_1"
    sub.mkdir(parents=True)
    (sub / "gate1.json").write_text(json.dumps({"gate": "gate1"}), encoding="utf-8")
    _seed_decision(_home, "sub_1")
    # Act
    response = _client().get("/aj/submissions/sub_1/")
    # Assert
    assert json.loads(response.content)["verdict"] == "accept"


# ----- hub mounting contract ----------------------------------------------


def test_urlconf_flat_for_hub_gating() -> None:
    # Arrange
    # hub wraps every URLPattern; a nested include() would slip
    # the gate, and the leaf urlconf must not be empty.
    from django.urls import URLPattern

    from scitex_agentic_journal._django import urls as leaf_urls

    # Act
    flat = bool(leaf_urls.urlpatterns) and all(
        isinstance(entry, URLPattern) for entry in leaf_urls.urlpatterns
    )
    # Assert
    assert flat


def test_submit_route_reverses() -> None:
    # Arrange
    from django.urls import reverse

    # Act
    url = reverse("scitex_agentic_journal:submit")
    # Assert
    assert url.endswith("/submit/")


# ----- plugin app page (views.index) ----


@pytest.fixture
def _persisted(_home: Path) -> Path:
    # Arrange
    # one persisted accept submission.
    sub = _home / "submissions" / "sub_2026_10_19_aaaaaa"
    sub.mkdir(parents=True)
    (sub / "gate1.json").write_text(
        json.dumps({"submission_id": "sub_2026_10_19_aaaaaa", "gate": "gate1"}),
        encoding="utf-8",
    )
    (sub / "decision.json").write_text(
        json.dumps({"record": {"verdict": "accept"}}), encoding="utf-8"
    )
    return _home


def _body(section="authors") -> str:
    # Act
    # GET the plugin page and decode.
    return _client().get(f"/aj/app/?section={section}").content.decode("utf-8")


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        ({"verdict": ["accept"]}, "Verdict unavailable"),
        ({"verdict": {"value": "reject"}}, "Verdict unavailable"),
        ({}, "Verdict unavailable"),
        ({"verdict": "revise"}, "revise"),
    ],
)
def test_app_recorded_verdict_display(_home: Path, record: dict, expected: str) -> None:
    # Arrange
    sid = _seed_gate1(_home)
    decision = _home / "submissions" / sid / "decision.json"
    decision.write_text(json.dumps({"record": record}), encoding="utf-8")
    # Act
    archive = _body("archive")
    detail = _body(f"review&submission={sid}")
    # Assert
    assert (
        f"<td>{expected}</td>" in archive
        and f"Recorded decision: {expected}</h3>" in detail
        and "Read complete decision record" in detail
    )


def test_demo_decision_labels(_home: Path) -> None:
    # Arrange
    sid = _seed_gate1(_home)
    decision = _home / "submissions" / sid / "decision.json"
    record = {"example": True, "verdict": "accept"}
    decision.write_text(json.dumps({"record": record}), encoding="utf-8")
    # Act
    archive = _body("archive")
    detail = _body(f"review&submission={sid}")
    # Assert
    assert (
        "<td>Demo (accept)</td>" in archive
        and "Example decision (accept)</h3>" in detail
        and "No editorial decision was made." in detail
        and "Recorded decision: accept" not in detail
    )


def _json_reads(profile: cProfile.Profile) -> int:
    from scitex_agentic_journal._django import _leaf

    return sum(
        entry.callcount
        for entry in profile.getstats()
        if entry.code is _leaf._safe_read_json.__code__
    )


def test_app_review_reads_selected_records_once(_home: Path) -> None:
    # Arrange
    sid = _seed_gate1(_home)
    folder = _home / "submissions" / sid
    record = {
        "verdict": "revise",
        "rule_hits": [{"message": "Explain the sample size."}],
    }
    (folder / "decision.json").write_text(
        json.dumps({"record": record}), encoding="utf-8"
    )
    (folder / "review.json").write_text('{"adapter": "sample-review"}', encoding="utf-8")
    (folder / "persistent_id.json").write_text(
        json.dumps({"persistent_id": "pid-1"}), encoding="utf-8"
    )
    (_home / "submissions" / "other").mkdir()
    _seed_decision(_home, "other", "reject")
    profile = cProfile.Profile()
    # Act
    body = profile.runcall(_body, f"review&submission={sid}")
    reads = _json_reads(profile)
    # Assert
    assert (
        reads == 4  # gate1, review, decision and persistent identifier
        and "Recorded decision: revise" in body
        and "Explain the sample size." in body
        and "sample-review" in body
    )


def test_app_missing_decision_display(_home: Path) -> None:
    # Arrange
    sid = _seed_gate1(_home)
    # Act
    archive = _body("archive")
    detail = _body(f"review&submission={sid}")
    # Assert
    assert (
        "<td>Not recorded</td><td>—</td>" in archive
        and "No decision record has been written for this submission." in detail
    )


def test_app_page_status_ok(_home: Path) -> None:
    # Arrange
    _home
    # Act
    response = _client().get("/aj/app/")
    # Assert
    assert response.status_code == 200


def _tab_query(body: str, section: str) -> str:
    from html import unescape

    (href,) = _re.findall(rf'id="journal-tab-{section}"[^>]*href="([^"]+)"', body)
    return unescape(href)


@pytest.mark.parametrize("section", ["authors", "prepare", "submit", "archive", "publication"])
def test_tab_round_trip_keeps_submission(_home: Path, section: str) -> None:
    # Arrange
    sid = _seed_gate1(_home)
    _seed_decision(_home, sid, "revise")
    review = _body(f"review&submission={sid}&extra=ignored")
    client = _client()
    # Act
    away = client.get("/aj/app/" + _tab_query(review, section)).content.decode()
    back = _tab_query(away, "review")
    detail = client.get("/aj/app/" + back).content.decode()
    # Assert
    assert (
        back == f"?section=review&submission={sid}"
        and "Recorded decision: revise" in detail
    )


def test_tab_without_submission_keeps_plain_link(_home: Path) -> None:
    # Arrange
    body = _body("authors")
    # Act
    target = _tab_query(body, "review")
    # Assert
    assert target == "?section=review"


@pytest.mark.parametrize(
    ("section", "target"),
    [("authors", "prepare"), ("authors", "archive"), ("prepare", "submit")],
)
@pytest.mark.parametrize("selected", [False, True])
def test_guidance_action_matches_tab(_home: Path, section, target, selected) -> None:
    # Arrange
    sid = _seed_gate1(_home)
    suffix = f"&submission={sid}" if selected else ""
    body = _body(section + suffix)
    # Act
    panel = body.split('id="journal-content"', 1)[1]
    href = f"?section={target}" + suffix.replace("&", "&amp;")
    # Assert
    assert (
        f'href="{href}"' in panel
        and _tab_query(body, target) == f"?section={target}{suffix}"
    )


def test_archive_row_changes_selected_submission(_home: Path) -> None:
    # Arrange
    from html import unescape

    first = _seed_gate1(_home)
    second = "sub_2026_10_19_bbbbbb"
    (_home / "submissions" / second).mkdir()
    _seed_decision(_home, second, "revise")
    archive = _body(f"archive&submission={first}")
    # Act
    (href,) = _re.findall(rf'<a href="([^"]+)">{second}</a>', archive)
    detail = _client().get("/aj/app/" + unescape(href)).content.decode()
    # Assert
    assert (
        _tab_query(detail, "archive") == f"?section=archive&submission={second}"
        and "Recorded decision: revise" in detail
    )


def test_app_page_shows_label(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = _body()
    # Assert
    assert "Agentic Journal" in body


@pytest.mark.parametrize("section", ["authors", "prepare", "submit", "publication"])
def test_guidance_checks_only_selected_intake(_home: Path, section: str) -> None:
    # Arrange
    sid = "aj-0000000000000001"
    folder = _home / "submissions" / sid
    folder.mkdir(parents=True)
    url = f"/aj/app/?section={section}&submission={sid}"
    client = _client()
    profile = cProfile.Profile()
    # Act
    pending = client.get(url)
    (folder / "intake.json").write_text(
        json.dumps({"submission_id": sid}), encoding="utf-8"
    )
    response = profile.runcall(client.get, url)
    reads = _json_reads(profile)
    # Assert
    assert (
        pending.status_code == 404
        and pending.json() == {"error": "submission-not-found"}
        and response.status_code == 200
        and b"No submissions yet" not in response.content
        and reads == 1
    )


def test_authors_page_uses_first_visible_intake(_home: Path) -> None:
    # Arrange
    sid = "aj-0000000000000001"
    folder = _home / "submissions" / sid
    folder.mkdir(parents=True)
    profile = cProfile.Profile()
    # Act
    pending = _body()
    (folder / "intake.json").write_text(
        json.dumps({"submission_id": sid}), encoding="utf-8"
    )
    (_home / "submissions" / "aj-0000000000000002").mkdir()
    recorded = profile.runcall(_body)
    reads = _json_reads(profile)
    # Assert
    assert (
        "No submissions yet" in pending
        and "No submissions yet" not in recorded
        and "Prepare your submission" in recorded
        and reads == 1
    )


def test_app_page_shows_empty_state(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = _body()
    # Assert
    assert "No submissions yet" in body


def test_app_page_empty_state_names_example_project(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = _body()
    # Assert
    assert "example-project-mnist" in body


def test_app_page_empty_state_form_posts_to_loader(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = _body()
    # Assert
    assert 'action="/aj/examples/example-project-mnist/load/"' in body


def test_demo_button_disabled_without_manifest(_home, tmp_path, process):
    # Arrange
    process.environ["SCITEX_AGENTIC_JOURNAL_EXAMPLE_BUNDLE"] = str(tmp_path)
    # Act
    body = _body()
    # Assert
    assert _re.search(r"<button[^>]* disabled[^>]*>Load example-project-mnist", body)


def test_demo_button_enabled_with_manifest(_home, tmp_path, process):
    # Arrange
    process.environ["SCITEX_AGENTIC_JOURNAL_EXAMPLE_BUNDLE"] = str(tmp_path)
    (tmp_path / "bundle.yaml").write_text("{}", encoding="utf-8")
    # Act
    body = _body()
    # Assert
    assert _re.search(r"<button(?![^>]*disabled)[^>]*>Load example-project-mnist", body)


def test_app_page_links_leaf_stylesheet(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = _body()
    # Assert
    assert "scitex_agentic_journal/css/app.css" in body


def test_app_page_declares_panes_unused(_home: Path) -> None:
    # Arrange
    # the shell hides each side pane behind a ws-pane-unused marker;
    # all three must carry it (scholar pattern: app is the whole page).
    _home
    # Act
    body = _body()
    # Assert
    assert all(
        marker in body
        for marker in (
            "ws-ai-pane ws-pane-unused",
            "ws-worktree-pane ws-pane-unused",
            "ws-viewer-pane ws-pane-unused",
        )
    )


def test_app_page_renders_sdk_favicon(_home: Path) -> None:
    # Arrange
    # the shared favicon from `_branding_head.html` proves the
    # real `app_shell.html` resolved, not a stub.
    _home
    # Act
    body = _body()
    # Assert
    assert "scitex-favicon.svg" in body


def test_app_page_renders_main_landmark(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = _body()
    # Assert
    assert "<main" in body


def test_app_page_lists_persisted_submission(_persisted: Path) -> None:
    # Arrange
    _persisted
    # Act
    body = _body("archive")
    # Assert
    assert "sub_2026_10_19_aaaaaa" in body


def test_app_page_lists_persisted_verdict(_persisted: Path) -> None:
    # Arrange
    _persisted
    # Act
    body = _body("archive")
    # Assert
    assert "accept" in body


def test_app_page_mounts_shared_app_header(_home: Path) -> None:
    # Arrange
    # One SDK-owned mount declaration, rather than a copied server row.
    _home
    # Act
    body = _body()
    # Assert
    assert (
        'data-stx-app-header' in body
        and "scitex_sdk/ui/css/app/app-header.css" in body
    )


def test_app_page_header_shows_title(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = _body()
    # Assert
    assert 'data-app-title="SciTeX Agentic Journal"' in body


def test_user_scoped_header_opts_into_shared_scope_picker(_home: Path) -> None:
    # Arrange
    _home
    # Act
    from django.test import override_settings
    with override_settings(SCITEX_PROJECT_PROVIDER_URL="/aj/api/projects"):
        body = _body()
    # Assert
    assert body.count("data-stx-project-picker") == 1 and 'data-allow-user-scope="true"' in body


def test_app_page_header_uses_sdk_mount_and_package_version(_home: Path) -> None:
    # Arrange
    # One SDK declaration receives the installed leaf package identity.
    _home
    # Act
    body = _body()
    # Assert
    from scitex_agentic_journal import __version__

    assert (
        body.count("data-stx-app-header") == 1
        and f'data-app-version="{__version__}"' in body
        and "scitex_sdk/ui/js/app/app-header.js" in body
        and '<header class="stx-app-header"' not in body
    )


def test_app_page_template_wires_picker_tag() -> None:
    # Arrange
    source = _template_source()
    # Act
    wired = "scitex_project_picker" in source
    # Assert
    assert wired


@pytest.fixture
def _projects(tmp_path: Path):
    # Arrange — real env-var swap (NM002-compliant): point the
    # standalone picker at a tmp projects folder with one project.
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_PROJECTS_DIR")
    root = tmp_path / "projects"
    (root / "example-project-mnist").mkdir(parents=True)
    os.environ["SCITEX_AGENTIC_JOURNAL_PROJECTS_DIR"] = str(root)
    try:
        yield root
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_PROJECTS_DIR", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_PROJECTS_DIR"] = original


def test_project_scope_falls_back_to_scitex_dir(tmp_path: Path, process):
    # Arrange
    process.environ.pop("SCITEX_AGENTIC_JOURNAL_PROJECTS_DIR", None)
    process.environ["SCITEX_DIR"] = str(tmp_path)
    process.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(tmp_path / "records")
    (tmp_path / "agentic-journal" / "projects" / "demo-project").mkdir(parents=True)
    # Act
    body = json.loads(_client().get("/aj/api/projects").content)
    # Assert
    assert [project["id"] for project in body["projects"]] == ["demo-project"]


def test_project_scope_lists_local_projects(_projects: Path) -> None:
    # Arrange
    _projects
    # Act
    body = json.loads(_client().get("/aj/api/projects").content)
    # Assert
    assert [p["id"] for p in body["projects"]] == ["example-project-mnist"]


def test_project_scope_post_remembers_project(_projects: Path) -> None:
    # Arrange
    _projects
    # Act
    body = json.loads(
        _client()
        .post(
            "/aj/api/projects",
            data=json.dumps({"id": "example-project-mnist"}),
            content_type="application/json",
        )
        .content
    )
    # Assert
    assert body["current"] == "example-project-mnist"


def test_app_page_accepts_project_param(_projects: Path) -> None:
    # Arrange
    _projects
    # Act
    response = _client().get("/aj/app/?project=example-project-mnist")
    # Assert
    assert response.status_code == 200


def test_app_page_has_one_content_heading_and_sdk_header(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = _body()
    # Assert
    assert body.count("<h1") == 1 and 'data-stx-app-header' in body


def test_app_page_has_no_template_comment_leak(_home: Path) -> None:
    # Arrange
    # Django only strips single-line {# #}; a multi-line block
    # would leak raw into the page (measured 2026-10-22: it did).
    _home
    # Act
    body = _body()
    # Assert
    assert "{#" not in body


def _template_source() -> str:
    # Arrange
    # contract anchor independent of rendering.
    from django.template import engines

    template = engines["django"].get_template("scitex_agentic_journal/app.html")
    return Path(template.template.origin.name).read_text(encoding="utf-8")


def test_app_page_template_extends_sdk_shell() -> None:
    # Arrange
    source = _template_source()
    # Act
    extends = '{% extends "scitex_sdk/app/app_shell.html" %}' in source
    # Assert
    assert extends


def test_app_page_template_fills_content_block() -> None:
    # Arrange
    source = _template_source()
    # Act
    fills = "{% block scitex_app_content %}" in source
    # Assert
    assert fills


def test_app_page_template_has_no_real_url_tags() -> None:
    # Arrange
    # prefix/namespace-agnostic: no real `{% url %}` tags (the
    # word only appears inside comments).
    source = _template_source()
    # Act
    code = _re.sub(r"\{#.*?#\}", "", source, flags=_re.S)
    code = _re.sub(r"{%\s*comment\s*%}.*?{%\s*endcomment\s*%}", "", code, flags=_re.S)
    # Assert
    assert "{% url " not in code


def test_app_page_route_reverses() -> None:
    # Arrange
    from django.urls import reverse

    # Act
    url = reverse("scitex_agentic_journal:app-page")
    # Assert
    assert url.endswith("/app/")


def test_portal_content_does_not_nest_main_landmarks(_home: Path) -> None:
    # Arrange
    _home
    # Act
    body = _body()
    # Assert
    assert body.count("<main") == 1 and '<section class="aj-page" id="journal-content" role="tabpanel"' in body


@pytest.fixture
def _tab_page(_home: Path, request):
    from django.contrib.staticfiles import finders

    playwright = pytest.importorskip("playwright.sync_api")
    section, width = getattr(request, "param", ("review", 390))
    sid = _seed_gate1(_home)
    body = _body(f"{section}&submission={sid}")
    (nav,) = _re.findall(r"<nav[^>]*data-journal-tabs[^>]*>.*?</nav>", body, _re.S)
    (panel,) = _re.findall(r'<section[^>]*id="journal-content"[^>]*>', body)
    with playwright.sync_playwright() as driver:
        executable = os.environ.get("CHROMIUM_EXECUTABLE", driver.chromium.executable_path)
        if not Path(executable).is_file():
            pytest.skip("A local Chromium executable is required")
        browser = driver.chromium.launch(executable_path=executable)
        page = browser.new_page(viewport={"width": width, "height": 844})
        forms = _re.findall(r"<form[^>]*data-journal-submit[^>]*>.*?</form>", body, _re.S)
        page.set_content(nav + panel + "".join(forms) + "</section>")
        page.add_style_tag(path=finders.find("scitex_sdk/ui/css/app/content-tabs.css"))
        page.add_script_tag(path=finders.find("scitex_agentic_journal/js/author-portal.js"))
        yield page
        browser.close()


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_intake_receipt_updates_tab_links(_tab_page) -> None:
    # Arrange
    page = _tab_page
    sid = "sub_2026_10_19_bbbbbb"
    sections = ("authors", "prepare", "submit", "archive", "review", "publication")
    # Act
    page.locator("[data-journal-submit-status]").evaluate(
        """(status, sid) => showIntakeResponse(status, Response.json(
            {ok: true, submission_id: sid}, {status: 201}
        ))""",
        sid,
    )
    links = page.locator("[data-journal-tabs] a").evaluate_all(
        "tabs => tabs.map(tab => tab.getAttribute('href'))"
    )
    receipt = page.locator("[data-journal-submit-status] a").get_attribute("href")
    # Assert
    assert (
        links == [f"?section={key}&submission={sid}" for key in sections]
        and receipt == f"?section=review&submission={sid}"
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
@pytest.mark.parametrize(
    "payload", ["{", "null", '{"ok": true}', '{"ok": true, "submission_id": " "}']
)
def test_unconfirmed_intake_keeps_previous_selection(_tab_page, payload) -> None:
    # Arrange
    page = _tab_page
    status = page.locator("[data-journal-submit-status]")
    review = page.locator("#journal-tab-review")
    previous = review.get_attribute("href")
    # Act
    status.evaluate(
        """(status, body) => showIntakeResponse(status, new Response(body, {
            status: 201, headers: {"Content-Type": "application/json"}
        }))""",
        payload,
    )
    # Assert
    assert (
        review.get_attribute("href") == previous
        and "before retrying" in status.inner_text()
        and status.locator("a").get_attribute("href") == "?section=archive"
        and status.locator("a").get_attribute("target") == "_blank"
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_intake_rejection_preserves_reason(_tab_page) -> None:
    # Arrange
    status = _tab_page.locator("[data-journal-submit-status]")
    # Act
    status.evaluate(
        """status => showIntakeResponse(status, Response.json(
            {ok: false, reason: "Missing manifest field."}, {status: 422}
        ))"""
    )
    # Assert
    assert status.inner_text() == "Missing manifest field."


def test_submit_distinguishes_manifest_formats(_home: Path) -> None:
    # Arrange
    section = "submit"
    # Act
    body = _body(section)
    # Assert
    assert (
        "submission.json" in body
        and "scitex-agentic-journal bundle validate ./submission" in body
        and "scitex-agentic-journal bundle submit ./submission --json" in body
        and "bundle.yaml" in body
        and "scitex-agentic-journal submit ./your-bundle/" in body
    )


def test_author_guide_matches_form(_home: Path) -> None:
    # Arrange
    root = Path(__file__).resolve().parents[3]
    guide = (root / "docs/dev/author-portal.md").read_text(encoding="utf-8")
    steps = guide.split("## Submit text files in your browser", 1)[1].split("\n## ", 1)[0]
    labels = (
        "Choose bundle.yaml",
        "Add text files (optional)",
        "Clear selected files",
        "Advanced options for files in subfolders",
        "Check and submit",
    )
    # Act
    body = _body("submit")
    # Assert
    assert all(label in steps and label in body for label in labels)


def test_author_submit_wording(_home: Path) -> None:
    # Arrange
    section = "submit"
    # Act
    body = _body(section)
    # Assert
    assert (
        "Submit your files" in body
        and "Check and submit" in body
        and "saves your files and the results" in body
        and "Run structural intake" not in body
        and "Text-bundle intake" not in body
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_author_pickers_read_locally(_tab_page) -> None:
    # Arrange
    page = _tab_page
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    page.context.set_offline(True)
    manifest = "orcid_id: '0000-0000-0000-000X'\ncode_repo_url: https://example.invalid/repo"
    # Act
    page.locator("#journal-yaml-picker").set_input_files(
        {"name": "bundle.yaml", "mimeType": "text/plain", "buffer": manifest.encode("utf-8-sig")}
    )
    page.locator("#journal-extra-picker").set_input_files([
        {"name": name, "mimeType": "text/plain", "buffer": text.encode()}
        for name, text in [("a.txt", "\ufeff例"), ("b.md", "two")]
    ])
    page.wait_for_function("document.querySelector('#journal-manifest').value.length > 0")
    page.get_by_text("2 files ready", exact=False).wait_for(timeout=3000)
    # Assert
    assert (
        page.locator("#journal-manifest").input_value() == manifest
        and not page.locator("#journal-files").is_visible()
        and page.evaluate("submissionFiles()") == {"a.txt": "\ufeff例", "b.md": "two"}
        and not requests
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
@pytest.mark.parametrize(
    ("count", "size", "expected"),
    [(51, 1, "f50.txt"), (1, 262145, "f0.txt"), (8, 262144, "f7.txt")],
)
def test_author_picker_names_overflow(_tab_page, count, size, expected) -> None:
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    page.locator("#journal-manifest").fill("title: 例")
    # Act
    page.locator("#journal-extra-picker").evaluate(
        """(input, [count, size]) => {
            const transfer = new DataTransfer();
            for (let i = 0; i < count; i++)
                transfer.items.add(new File(['a'.repeat(size)], 'f' + i + '.txt'));
            input.files = transfer.files;
            input.dispatchEvent(new Event('change'));
        }""", [count, size]
    )
    # Assert
    assert expected in page.locator("#journal-file-error").inner_text()


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
@pytest.mark.parametrize(
    "document",
    [
        "orcid_id:\n  '0000-0000-0000-000X'\ncode_repo_url:\n  https://example.invalid/r\n",
        "orcid_id: # identifier\n  0000-0000-0000-000X\ncode_repo_url: >-\n  https://example.invalid/r\n",
        'orcid_id: "0000-0000-0000-000\\u0058"\ncode_repo_url: https://example.invalid/r\n',
    ],
)
def test_author_can_submit_yaml_accepted_by_loader(_tab_page, tmp_path, document):
    # Arrange
    from scitex_agentic_journal._submit._loader import load_submission

    page = _tab_page
    page.context.set_offline(True)
    field = page.locator("#journal-manifest")
    field.fill(document)
    page.locator('input[name="confirm"]').check()
    (tmp_path / "bundle.yaml").write_text(field.input_value(), encoding="utf-8")
    # Act
    submission = load_submission(tmp_path)
    sending = field.evaluate("el => { el.form.requestSubmit(); return el.disabled; }")
    # Assert
    assert (
        submission.orcid_id == "0000-0000-0000-000X"
        and submission.code_repo_url == "https://example.invalid/r"
        and not page.locator("#journal-line-errors").inner_text()
        and sending
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_manifest_hints_allow_server_validation(_tab_page):
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    field = page.locator("#journal-manifest")
    field.fill("orcid_id: bad\ncode_repo_url: owner/repo")
    page.locator('input[name="confirm"]').check()
    # Act
    sending = field.evaluate("el => { el.form.requestSubmit(); return el.disabled; }")
    # Assert
    assert sending and page.locator("#journal-line-errors button").count() == 2


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_author_manifest_lines(_tab_page) -> None:
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    field = page.locator("#journal-manifest")
    # Act
    field.fill("# example\norcid_id: bad\ncode_repo_url: 'not a URL'")
    notes = page.locator("#journal-line-errors")
    errors = notes.inner_text()
    notes.locator("button").last.click()
    selected = field.evaluate("el => el.value.slice(el.selectionStart, el.selectionEnd)")
    field.fill("orcid_id: '0000-0000-0000-000X'\ncode_repo_url: https://example.invalid/r")
    # Assert
    assert (
        "Line 2" in errors and "ORCID" in errors and "Line 3" in errors
        and "HTTPS" in errors and selected.startswith("code_repo_url:")
        and not notes.inner_text()
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_author_bad_encoding_and_clear(_tab_page) -> None:
    # Arrange
    page = _tab_page
    picker = page.locator("#journal-extra-picker")
    # Act
    picker.set_input_files({"name": "bad.txt", "mimeType": "text/plain", "buffer": b"\xff"})
    note = page.locator("#journal-file-error")
    note.filter(has_text="bad.txt").wait_for(timeout=3000)
    error = note.inner_text()
    page.locator("#journal-clear-files").click()
    # Assert
    assert "UTF-8" in error and not note.inner_text() and page.evaluate("submissionFiles()") == {}


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_author_combines_selected_and_advanced_files(_tab_page) -> None:
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    page.locator("#journal-manifest").fill("title: Example")
    page.locator("#journal-extra-picker").set_input_files(
        {"name": "a.txt", "mimeType": "text/plain", "buffer": b"first"}
    )
    page.get_by_text("1 file ready", exact=False).wait_for(timeout=3000)
    page.locator("#journal-advanced summary").click()
    advanced = page.locator("#journal-files")
    # Act
    advanced.fill('{"a.txt": "second"}')
    error = page.locator("#journal-file-error").inner_text()
    advanced.fill('{"notes/a.txt": "second"}')
    # Assert
    assert "Duplicate file name: a.txt" in error and page.evaluate("submissionFiles()") == {
        "a.txt": "first",
        "notes/a.txt": "second",
    }


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_author_yaml_size_error_preserves_paste(_tab_page) -> None:
    # Arrange
    page = _tab_page
    field = page.locator("#journal-manifest")
    field.fill("title: Draft")
    # Act
    page.locator("#journal-yaml-picker").set_input_files(
        {"name": "large.yaml", "mimeType": "text/plain", "buffer": b"a" * 262145}
    )
    issue = page.locator("#journal-line-errors").inner_text()
    original = field.input_value()
    field.fill("title: Updated")
    # Assert
    assert (
        "large.yaml exceeds 256 KiB" in issue
        and original == "title: Draft"
        and not page.locator("#journal-line-errors").inner_text()
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_author_total_recovers_after_edit(_tab_page) -> None:
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    manifest = page.locator("#journal-manifest")
    manifest.fill("title: 例x")
    picker = page.locator("#journal-extra-picker")
    picker.evaluate(
        """input => {
            const transfer = new DataTransfer();
            for (let i = 0; i < 8; i++) {
                const bytes = i === 7 ? 262144 - 10 : 262144;
                transfer.items.add(new File(['a'.repeat(bytes)], 'f' + i + '.txt'));
            }
            input.files = transfer.files;
            input.dispatchEvent(new Event('change'));
        }"""
    )
    error = page.locator("#journal-file-error")
    initial = error.inner_text()
    # Act
    manifest.fill("title: 例")
    page.wait_for_function("!document.querySelector('#journal-extra-picker').disabled")
    # Assert
    assert (
        "f7.txt" in initial
        and not error.inner_text()
        and page.evaluate("Object.keys(submissionFiles()).length") == 8
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_author_replaces_selection(_tab_page) -> None:
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    picker = page.locator("#journal-extra-picker")
    picker.set_input_files({"name": "old.txt", "mimeType": "text/plain", "buffer": b"old"})
    page.locator("#journal-file-list").filter(has_text="old.txt").wait_for(timeout=3000)
    # Act
    picker.set_input_files({"name": "new.txt", "mimeType": "text/plain", "buffer": b"new"})
    page.locator("#journal-file-list").filter(has_text="new.txt").wait_for(timeout=3000)
    # Assert
    assert page.evaluate("submissionFiles()") == {"new.txt": "new"}


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_author_inputs_locked_only_while_sending(_tab_page) -> None:
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    page.locator("#journal-manifest").fill("title: Example")
    page.locator('input[name="confirm"]').check()
    form = page.locator("[data-journal-submit]")
    controls = 'textarea, input:not([type="hidden"]), button'
    # Act
    locked = form.evaluate(
        """(form, selector) => {
            form.requestSubmit();
            return Array.from(form.querySelectorAll(selector), el => el.matches(':disabled'));
        }""",
        controls,
    )
    form.locator("[data-journal-submit-status] a").wait_for(timeout=3000)
    # Assert
    assert (
        len(locked) >= 7
        and all(locked)
        and form.locator(controls).evaluate_all("els => els.every(el => el.matches(':enabled'))")
        and page.locator("#journal-manifest").input_value() == "title: Example"
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_author_quoted_manifest_lines(_tab_page) -> None:
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    field = page.locator("#journal-manifest")
    notes = page.locator("#journal-line-errors")
    # Act
    field.fill(
        "# orcid_id: ignored\n"
        "'orcid_id': bad  # example\n"
        '"code_repo_url": "owner/repo"  # replace\n'
    )
    errors = notes.inner_text()
    field.fill(
        'orcid_id: " 0000-0000-0000-000X "  # example\n'
        "code_repo_url: ' https://example.invalid/repo '  # 'repository'\n"
    )
    # Assert
    assert "Line 2" in errors and "Line 3" in errors and not notes.inner_text()


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
def test_author_rechecks_file_identity_before_sending(_tab_page) -> None:
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    page.locator("#journal-manifest").fill("title: Example")
    picker = page.locator("#journal-extra-picker")
    picker.set_input_files({"name": "a.txt", "mimeType": "text/plain", "buffer": b"old"})
    page.locator("#journal-file-list").filter(has_text="a.txt").wait_for(timeout=3000)
    page.locator('input[name="confirm"]').check()
    # Act
    picker.evaluate(
        """input => {
            const transfer = new DataTransfer();
            transfer.items.add(new File(['new'], 'a.txt'));
            input.files = transfer.files;
        }"""
    )
    page.locator('button[type="submit"]').click()
    # Assert
    assert (
        "Choose the files again" in page.locator("[data-journal-submit-status]").inner_text()
        and picker.evaluate("el => el === document.activeElement")
        and not page.locator("#journal-file-list").is_visible()
    )


def test_manifest_byte_guidance(_home: Path) -> None:
    # Arrange
    from scitex_agentic_journal._django import handlers

    limit = handlers._MAX_BUNDLE_YAML_BYTES
    # Act
    body = _body("submit")
    # Assert
    assert (
        f'data-max-bytes="{limit}"' in body
        and f"up to {limit // 1024} KiB of UTF-8 text" in body
        and 'aria-describedby="journal-manifest-help journal-line-errors"' in body
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
@pytest.mark.parametrize("case", ["blank", "exact", "over"])
def test_manifest_byte_check(_tab_page, case) -> None:
    # Arrange
    from scitex_agentic_journal._django import handlers

    page = _tab_page
    page.context.set_offline(True)
    manifest = page.locator("#journal-manifest")
    limit = handlers._MAX_BUNDLE_YAML_BYTES
    text = "title: " + "a" * (limit - 10) + "例"
    values = {"blank": "   ", "exact": text, "over": text + "x"}
    expected = {
        "blank": "Enter the contents of bundle.yaml",
        "exact": "before retrying",
        "over": "bundle.yaml exceeds",
    }
    manifest.evaluate("(field, value) => { field.value = value; }", values[case])
    page.locator('input[name="confirm"]').check()
    # Act
    page.locator('button[type="submit"]').click()
    status = page.locator("[data-journal-submit-status]")
    status.filter(has_text=expected[case]).wait_for(timeout=3000)
    # Assert
    assert (
        manifest.input_value() == values[case]
        and (case == "exact" or manifest.evaluate("el => el === document.activeElement"))
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("exact", "before retrying"),
        ("count", "too many files"),
        ("single", "note0.txt exceeds"),
        ("total", "including bundle.yaml"),
    ],
)
def test_optional_file_limits(_tab_page, case, message) -> None:
    # Arrange
    from scitex_agentic_journal._django import handlers

    page = _tab_page
    page.context.set_offline(True)
    page.locator("#journal-advanced summary").click()
    page.locator("#journal-manifest").fill("title: 例")
    field = page.locator("#journal-files")
    field.evaluate(
        """(field, [mode, count, size, total]) => {
            const files = {};
            let remaining = total - 10;
            for (let i = 0; i < count; i++) {
                const bytes = Math.min(size, remaining);
                files['note' + i + '.txt'] = bytes ? 'a'.repeat(bytes - 3) + '例' : '';
                remaining -= bytes;
            }
            if (mode === 'count') files['extra.txt'] = '';
            if (mode === 'single') {
                files['note0.txt'] += 'x';
                files['note1.txt'] = '';
            }
            if (mode === 'total') files['note' + (count - 1) + '.txt'] += 'x';
            field.value = JSON.stringify(files);
        }""",
        [
            case,
            handlers._MAX_EXTRA_FILES,
            handlers._MAX_EXTRA_FILE_BYTES,
            handlers._MAX_TOTAL_BYTES,
        ],
    )
    page.locator('input[name="confirm"]').check()
    # Act
    page.locator('button[type="submit"]').click()
    status = page.locator("[data-journal-submit-status]")
    status.filter(has_text=message).wait_for(timeout=3000)
    # Assert
    assert message.lower() in status.inner_text().lower() and (
        case == "exact" or field.evaluate("el => el === document.activeElement")
    )


def test_optional_file_guidance(_home: Path) -> None:
    # Arrange
    from scitex_agentic_journal._django import handlers

    # Act
    body = _body("submit")
    # Assert
    assert (
        f"up to {handlers._MAX_EXTRA_FILES} extra files" in body
        and f"{handlers._MAX_EXTRA_FILE_BYTES // 1024} KiB per file" in body
        and f"{handlers._MAX_TOTAL_BYTES // 1024**2} MiB including bundle.yaml" in body
        and 'aria-describedby="journal-files-help"' in body
        and 'id="journal-files-help"' in body
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
@pytest.mark.parametrize("files", ['{"note.txt": 4}', '{"note.txt": null}', "[]", "{"])
def test_optional_file_requires_text(_tab_page, files) -> None:
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    page.locator("#journal-advanced summary").click()
    page.locator("#journal-manifest").fill("title: Example")
    page.locator("#journal-files").fill(files)
    page.locator('input[name="confirm"]').check()
    # Act
    page.locator('button[type="submit"]').click()
    status = page.locator("[data-journal-submit-status]")
    # Assert
    assert (
        "file names and text" in status.inner_text()
        and page.locator("#journal-files").input_value() == files
        and page.evaluate("document.activeElement.id") == "journal-files"
    )


@pytest.mark.parametrize("_tab_page", [("submit", 390)], indirect=True)
@pytest.mark.parametrize("files", ["", "   ", '{"note.txt": "example"}'])
def test_offline_intake_offers_archive(_tab_page, files) -> None:
    # Arrange
    page = _tab_page
    page.context.set_offline(True)
    page.locator("#journal-advanced summary").click()
    page.locator("#journal-manifest").fill("title: Example")
    page.locator("#journal-files").fill(files)
    page.locator('input[name="confirm"]').check()
    # Act
    page.locator('button[type="submit"]').click()
    status = page.locator("[data-journal-submit-status]")
    status.locator("a").wait_for(timeout=3000)
    # Assert
    assert (
        "before retrying" in status.inner_text()
        and page.locator("#journal-manifest").input_value() == "title: Example"
        and page.locator('button[type="submit"]').is_enabled()
    )


@pytest.mark.parametrize("_tab_page", [("review", 390), ("review", 1024)], indirect=True)
def test_selected_tab_visible_on_mobile(_tab_page) -> None:
    # Arrange
    page = _tab_page
    # Act
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate(
        "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
    )
    visible = page.locator('#journal-tab-review[aria-selected="true"]').evaluate(
        """tab => {
            const bar = tab.parentElement.getBoundingClientRect();
            const rect = tab.getBoundingClientRect();
            return rect.left >= bar.left && rect.right <= bar.right
                && document.activeElement === document.body && window.scrollY === 0;
        }"""
    )
    # Assert
    assert visible


def test_tab_leaves_journal_strip_after_home(_tab_page) -> None:
    # Arrange
    page = _tab_page
    page.locator("#journal-tab-review").focus()
    # Act
    page.keyboard.press("Home")
    first = page.evaluate("document.activeElement.id")
    page.keyboard.press("Tab")
    outside = page.evaluate("document.activeElement.id")
    page.keyboard.press("Shift+Tab")
    returned = page.evaluate("document.activeElement.id")
    # Assert
    assert (first, outside, returned) == (
        "journal-tab-authors", "journal-content", "journal-tab-review"
    )


def test_portal_assets_use_actual_sdk_content_fingerprints(_home: Path) -> None:
    # Arrange
    _home
    from scitex_sdk.ui.templatetags.scitex_static import app_static

    css = app_static("scitex_agentic_journal/css/app.css")
    js = app_static("scitex_agentic_journal/js/author-portal.js")
    # Act
    body = _body()
    # Assert
    assert css in body and js in body and "?v=" in css and "?v=" in js
