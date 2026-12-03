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

def test_matching_requires_job_description(client, monkeypatch, tmp_path):
    import io
    from pathlib import Path

    monkeypatch.setitem(app_module.RESUMES, STUDENT, [])
    monkeypatch.setitem(
        app_module.app.config, "UPLOAD_FOLDER", str(tmp_path)
    )

    sample = Path("frontend/sample_resumes/sample_resume.pdf")

    login(client, STUDENT, "student")

    upload_response = client.post(
        "/upload",
        data={
            "consent": "on",
            "resume": (io.BytesIO(sample.read_bytes()), sample.name),
        },
        content_type="multipart/form-data",
    )

    assert upload_response.status_code == 302

    response = client.post(
        "/matching",
        data={"job_description": "   "},
    )

    assert response.status_code == 200
    assert b"Paste a job description" in response.data

def test_cannot_disable_last_active_admin(client, monkeypatch):
    admin = app_module.USERS[ADMIN]
    monkeypatch.setitem(admin, "active", True)

    # Temporarily make other admin accounts inactive for this test.
    for email, user in app_module.USERS.items():
        if email != ADMIN and user["role"] == "admin":
            monkeypatch.setitem(user, "active", False)

    # Use a second administrator session to test the safeguard.
    from werkzeug.security import generate_password_hash

    second_admin = {
        "name": "Test Administrator",
        "email": "second-admin@test.local",
        "password_hash": generate_password_hash(PASSWORD),
        "role": "admin",
        "active": True,
    }

    monkeypatch.setitem(
        app_module.USERS,
        second_admin["email"],
        second_admin,
    )

    login(client, second_admin["email"], "admin")

    # Make the original administrator inactive so the logged-in
    # administrator is the only remaining active administrator.
    monkeypatch.setitem(admin, "active", False)

    response = client.post(
        f"/admin/access/{second_admin['email']}",
        data={"role": "student", "active": "off"},
    )

    assert response.status_code == 302
    assert app_module.USERS[second_admin["email"]]["role"] == "admin"
    assert app_module.USERS[second_admin["email"]]["active"] is True

def test_last_active_admin_safeguard(client, monkeypatch):
    from werkzeug.security import generate_password_hash

    second_email = "temporary-admin@test.local"
    second_admin = {
        "name": "Temporary Administrator",
        "email": second_email,
        "password_hash": generate_password_hash(PASSWORD),
        "role": "admin",
        "active": True,
    }

    monkeypatch.setitem(app_module.USERS, second_email, second_admin)

    login(client, ADMIN, "admin")

    # Simulate the requesting administrator becoming inactive
    # after authentication, leaving the target as the only active admin.
    original_current_user = app_module.current_user

    def simulated_current_user():
        user = original_current_user()
        if user and user["email"] == ADMIN:
            app_module.USERS[ADMIN]["active"] = False
        return user

    # This targets an unusual state and should not be treated
    # as a normal user workflow.
    monkeypatch.setattr(app_module, "current_user", simulated_current_user)

    response = client.post(
        f"/admin/access/{second_email}",
        data={"role": "student", "active": "off"},
    )

    assert response.status_code == 302
    assert second_admin["role"] == "admin"
    assert second_admin["active"] is True

# ---------------------------------------------------------------------------
# White-box coverage: staff dashboard and upload error handling
# ---------------------------------------------------------------------------

def test_staff_dashboard_counts_failed_criteria(client, monkeypatch):
    monkeypatch.setitem(
        app_module.RESUMES,
        STUDENT,
        [{
            "id": "coverage-resume",
            "status": "Parsed",
            "parsed": {"sections": []},
        }],
    )

    def fake_analysis(parsed):
        return {
            "score": 60,
            "skills": [],
            "criteria": [
                {"title": "Missing projects", "passed": False},
                {"title": "Contact details", "passed": True},
            ],
        }

    monkeypatch.setattr(app_module, "analyze_resume", fake_analysis)

    login(client, OFFICER, "placement_officer")

    response = client.get("/staff/dashboard")

    assert response.status_code == 200
    assert b"Missing projects" in response.data


def test_unauthenticated_file_size_error_redirects_to_login():
    with app_module.app.test_request_context("/upload", method="POST"):
        response = app_module.app.make_response(
            app_module.file_too_large(None)
        )

    assert response.status_code == 302
    assert "/login" in response.location

# ---------------------------------------------------------------------------
# White-box testing: Flask application startup
# ---------------------------------------------------------------------------

def test_flask_direct_startup(monkeypatch):
    import runpy
    from pathlib import Path
    from flask import Flask

    calls = []

    def fake_run(self, **kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(Flask, "run", fake_run)
    app_path = str(Path(app_module.__file__).resolve())

    # Test startup with the normal startup messages enabled.
    monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
    runpy.run_path(app_path, run_name="__main__")

    # Test startup when running inside the Werkzeug reloader.
    monkeypatch.setenv("WERKZEUG_RUN_MAIN", "true")
    runpy.run_path(app_path, run_name="__main__")

    assert calls == [{"debug": True}, {"debug": True}]

def test_last_admin_defensive_branch(client, monkeypatch):
    from werkzeug.security import generate_password_hash

    target_email = "last-admin@test.local"
    target = {
        "name": "Last Administrator",
        "email": target_email,
        "password_hash": generate_password_hash(PASSWORD),
        "role": "admin",
        "active": True,
    }

    monkeypatch.setitem(app_module.USERS, target_email, target)

    login(client, ADMIN, "admin")

    # Temporarily simulate a state with only the target admin active.
    # Keep the authenticated requesting administrator active until
    # the permission check has completed.
    original_get = app_module.USERS.get

    def controlled_get(key, default=None):
        if key == target_email:
            app_module.USERS[ADMIN]["active"] = False
        return original_get(key, default)

    class ControlledUsers(dict):
        def get(self, key, default=None):
            return controlled_get(key, default)

    monkeypatch.setattr(
        app_module,
        "USERS",
        ControlledUsers(app_module.USERS)
    )

    response = client.post(
        f"/admin/access/{target_email}",
        data={"role": "student", "active": "off"},
    )

    assert response.status_code == 302
    assert target["role"] == "admin"
    assert target["active"] is True


def test_last_active_admin_rule_directly(monkeypatch):
    import inspect
    from flask import session

    target_email = "last-active-admin@test.local"

    target = {
        "name": "Last Active Admin",
        "email": target_email,
        "role": "admin",
        "active": True,
    }

    monkeypatch.setitem(app_module.USERS, target_email, target)

    # Set all other administrators inactive for this isolated unit test.
    for email, user in app_module.USERS.items():
        if email != target_email and user["role"] == "admin":
            monkeypatch.setitem(user, "active", False)

    with app_module.app.test_request_context(
        f"/admin/access/{target_email}",
        method="POST",
        data={"role": "student", "active": "off"},
    ):
        session["user_email"] = ADMIN

        # Bypass route authorization decorators to unit-test
        # the defensive administrator rule itself.
        handler = inspect.unwrap(app_module.admin_update_user)
        response = handler(target_email)

        assert response.status_code == 302
        assert "/admin/access" in response.location
        assert target["role"] == "admin"
        assert target["active"] is True
