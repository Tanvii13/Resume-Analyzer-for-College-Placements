"""Sprint 7 frontend regression tests for error handling and access control."""

import pytest

import app as app_module

STUDENT = "alex.rivera@dau.ac.in"
OFFICER = "officer@dau.ac.in"
ADMIN = "admin@dau.ac.in"
PASSWORD = "Password@123"


@pytest.fixture
def client():
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as test_client:
        yield test_client


def login(client, email, role):
    return client.post(
        "/login",
        data={"email": email, "password": PASSWORD, "role": role},
    )


def test_staff_cannot_view_unknown_student(client):
    login(client, OFFICER, "placement_officer")
    response = client.get(
        "/staff/students/nonexistent@example.com/resumes/missing"
    )
    assert response.status_code == 404


def test_staff_cannot_view_missing_resume(client):
    login(client, OFFICER, "placement_officer")
    response = client.get(
        f"/staff/students/{STUDENT}/resumes/missing"
    )
    assert response.status_code == 404


def test_staff_cannot_review_missing_resume(client):
    login(client, OFFICER, "placement_officer")
    response = client.post(
        f"/staff/students/{STUDENT}/resumes/missing/review",
        data={"decision": "Follow up with student"},
    )
    assert response.status_code == 404


def test_student_cannot_delete_missing_resume(client):
    login(client, STUDENT, "student")
    response = client.post("/resume/missing/delete")
    assert response.status_code == 404


def test_empty_fairness_concern_is_rejected(client):
    login(client, STUDENT, "student")
    before = len(app_module.FAIRNESS_ISSUES)

    response = client.post(
        "/fairness/report",
        data={"concern": "   "},
    )

    assert response.status_code == 302
    assert len(app_module.FAIRNESS_ISSUES) == before


def test_admin_cannot_update_unknown_user(client):
    login(client, ADMIN, "admin")
    response = client.post(
        "/admin/access/nonexistent@example.com",
        data={"role": "student", "active": "on"},
    )
    assert response.status_code == 404


def test_admin_rejects_invalid_role(client):
    login(client, ADMIN, "admin")
    response = client.post(
        f"/admin/access/{STUDENT}",
        data={"role": "invalid_role", "active": "on"},
    )
    assert response.status_code == 400


def test_admin_cannot_resolve_unknown_fairness_issue(client):
    login(client, ADMIN, "admin")
    response = client.post(
        "/admin/fairness/missing/resolve",
        data={"resolution": "Reviewed"},
    )
    assert response.status_code == 404

# ---------------------------------------------------------------------------
# Sprint 7: Resume parser edge-case tests
# ---------------------------------------------------------------------------

import io

from docx import Document
from resume_parser import (
    ResumeParseError,
    validate_file,
    extract_text,
    split_sections,
    MAX_FILE_SIZE,
)


@pytest.mark.parametrize("filename", ["", "resume"])
def test_resume_filename_must_have_extension(filename):
    with pytest.raises(ResumeParseError) as error:
        validate_file(filename, b"%PDF-1.4")
    assert error.value.code == "ERR_NO_FILE"


def test_oversized_resume_is_rejected():
    with pytest.raises(ResumeParseError) as error:
        validate_file("resume.pdf", b"%PDF-" + b"x" * MAX_FILE_SIZE)
    assert error.value.code == "ERR_FILE_TOO_LARGE"


def test_docx_tables_are_extracted(tmp_path):
    document = Document()
    document.add_paragraph("Alex Rivera - Software Engineering Student with experience in Python, SQL, Flask, web development, and database projects.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Python"
    table.cell(0, 1).text = "SQL"

    path = tmp_path / "resume.docx"
    document.save(path)

    text, page_count = extract_text(str(path), "docx")

    assert "Python" in text
    assert "SQL" in text
    assert page_count is None


def test_blank_lines_are_ignored_in_resume_sections():
    parsed = split_sections("Alex Rivera\n\nSKILLS\n\nPython\nSQL")
    assert parsed is not None



# ---------------------------------------------------------------------------
# Sprint 7: Dashboard and job-matching regression tests
# ---------------------------------------------------------------------------

def test_staff_dashboard_redirect(client):
    login(client, OFFICER, "placement_officer")
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/staff/dashboard" in response.location


def test_matching_without_resume(client, monkeypatch):
    monkeypatch.setitem(app_module.RESUMES, STUDENT, [])
    login(client, STUDENT, "student")

    response = client.post(
        "/matching",
        data={"job_description": "Python developer with SQL experience"},
    )

    assert response.status_code == 200


def test_matching_with_valid_resume(client, monkeypatch, tmp_path):
    import io
    from pathlib import Path

    monkeypatch.setitem(app_module.RESUMES, STUDENT, [])
    monkeypatch.setitem(app_module.app.config, "UPLOAD_FOLDER", str(tmp_path))

    sample = Path("frontend/sample_resumes/sample_resume.pdf")
    login(client, STUDENT, "student")

    response = client.post(
        "/upload",
        data={
            "consent": "on",
            "resume": (io.BytesIO(sample.read_bytes()), sample.name),
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 302
    assert app_module.RESUMES[STUDENT][0]["status"] == "Parsed"

    response = client.post(
        "/matching",
        data={"job_description": "Python developer with SQL and Flask skills"},
    )

    assert response.status_code == 200

# ---------------------------------------------------------------------------
# Sprint 7: Staff review and administrator edge cases
# ---------------------------------------------------------------------------

def test_staff_rejects_invalid_review_decision(client, monkeypatch):
    resume_id = "review-test-resume"

    monkeypatch.setitem(
        app_module.RESUMES,
        STUDENT,
        [{"id": resume_id, "status": "Parsed"}],
    )

    login(client, OFFICER, "placement_officer")

    response = client.post(
        f"/staff/students/{STUDENT}/resumes/{resume_id}/review",
        data={"decision": "Automatically reject student"},
    )

    assert response.status_code == 400
    assert resume_id not in app_module.REVIEWS


def test_admin_can_run_retention_purge(client, monkeypatch):
    login(client, ADMIN, "admin")

    calls = []

    def fake_purge():
        calls.append(True)
        return 0

    monkeypatch.setattr(app_module, "purge_expired", fake_purge)

    response = client.post("/admin/data/purge")

    assert response.status_code == 302
    assert "/admin/data" in response.location
    assert len(calls) == 1


def test_unauthenticated_oversized_upload_redirects_to_login(client):
    response = client.post(
        "/upload",
        data=b"x",
        content_type="application/octet-stream",
        headers={"Content-Length": "6000000"},
    )

    assert response.status_code == 302
    assert "/login" in response.location
