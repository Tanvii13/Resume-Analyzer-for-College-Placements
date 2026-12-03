import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

REPO_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = REPO_ROOT / "frontend"
SAMPLES_DIR = FRONTEND_DIR / "sample_resumes"


@pytest.fixture
def fe(monkeypatch, tmp_path):
    for key in list(sys.modules):
        if key == "app" or key.startswith("app."):
            del sys.modules[key]
    sys.path.insert(0, str(FRONTEND_DIR))
    import app as frontend_app

    frontend_app.app.config.update(
        TESTING=True,
        CSRF_ENABLED=False,
        UPLOAD_FOLDER=str(tmp_path),
    )
    frontend_app.RESUMES.clear()
    yield frontend_app


class FakeResp:
    def __init__(self, status_code: int, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.is_redirect = 300 <= status_code < 400

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def _auth_session(client, fe, monkeypatch, api_handler):
    user_payload = {
        "email": "student@dau.ac.in",
        "role": "student",
        "name": "Alex Rivera",
        "consent_at": "2026-12-01T10:00:00Z",
    }

    def fake_request(method, url, **kwargs):
        path = url.replace(fe.app.config["BACKEND_URL"], "")
        if method == "GET" and path == "/auth/me":
            return FakeResp(200, user_payload, {"X-Session-Token": "tok-2"})
        return api_handler(method, path, **kwargs)

    monkeypatch.setattr(fe.requests, "request", fake_request)
    with client.session_transaction() as sess:
        sess["access_token"] = "tok-1"
        sess["user_email"] = "student@dau.ac.in"


def test_upload_and_run_analysis_end_to_end(fe, monkeypatch):
    backend_id = "11111111-1111-1111-1111-111111111111"
    state = {"status": "uploaded", "analyzed": False}

    def handler(method, path, **kwargs):
        if method == "POST" and path == "/resumes/upload":
            assert kwargs["timeout"] == (10, 60)
            return FakeResp(200, {"resume_id": backend_id, "status": "success"})
        if method == "POST" and path == f"/resumes/extract/{backend_id}":
            state["status"] = "processed"
            return FakeResp(200, {"technical_skills": ["Python"], "soft_skills": [], "total_count": 1})
        if method == "GET" and path == "/resumes":
            return FakeResp(
                200,
                {
                    "resumes": [
                        {
                            "id": backend_id,
                            "original_filename": "sample_resume.pdf",
                            "file_size_bytes": 12000,
                            "status": state["status"],
                            "uploaded_at": "2026-12-06T10:00:00Z",
                            "overall_score": 85.98 if state["analyzed"] else None,
                        }
                    ]
                },
            )
        if method == "GET" and path == f"/resumes/extraction/{backend_id}":
            return FakeResp(
                200,
                {
                    "skills": ["Python"],
                    "education": ["B.Tech"],
                    "projects": ["App"],
                    "experience": [],
                    "contact": {
                        "name": "Alex Rivera",
                        "email": "alex.rivera@dau.ac.in",
                        "phone": "+91 98765 43210",
                        "links": ["https://github.com/alexrivera"],
                    },
                    "word_count": 120,
                    "pages": 1,
                },
            )
        if method == "GET" and path == f"/resumes/{backend_id}/analysis":
            if not state["analyzed"]:
                return FakeResp(404, {"detail": "Analysis not found"})
            return FakeResp(
                200,
                {
                    "status": "completed",
                    "overall_score": 85.98,
                    "modules": {
                        "resume_scoring": {"overall_score": 85.98, "max_score": 100.0, "score_label": "Excellent"},
                        "formatting_analysis": {"formatting_score": 95.0, "strengths": ["Clear headings"]},
                        "content_quality": {"overall_content_quality_score": 80.0},
                        "improvement_areas": {"total_issues": 1, "summary": "Good"},
                    },
                },
            )
        if method == "POST" and path == f"/resumes/{backend_id}/analyze":
            assert kwargs["timeout"] == (10, 60)
            assert "raw_text" in kwargs["json"]
            state["analyzed"] = True
            return FakeResp(200, {"status": "completed", "overall_score": 85.98})
        raise AssertionError(f"Unexpected call: {method} {path}")

    with fe.app.test_client() as client:
        _auth_session(client, fe, monkeypatch, handler)

        pdf_bytes = (SAMPLES_DIR / "sample_resume.pdf").read_bytes()
        upload_resp = client.post(
            "/upload",
            data={"resume": (io.BytesIO(pdf_bytes), "sample_resume.pdf")},
            content_type="multipart/form-data",
        )
        assert upload_resp.status_code == 302
        assert upload_resp.location.endswith(f"/resume/{backend_id}")

        # Local resume ID matches backend_id, so view_resume renders full local + backend view
        view_before = client.get(f"/resume/{backend_id}")
        assert view_before.status_code == 200
        assert b"Analysis pending" in view_before.data
        assert b"Generate Detailed Analysis" in view_before.data

        # Run detailed analysis
        run_resp = client.post(f"/resume/{backend_id}/run-analysis")
        assert run_resp.status_code == 302
        assert run_resp.location.endswith(f"/resume/{backend_id}")

        # Simulate a fresh stateless Vercel worker (in-memory RESUMES empty)
        fe.RESUMES.clear()
        view_after = client.get(f"/resume/{backend_id}")
        assert view_after.status_code == 200
        assert b"Overall Score:" in view_after.data
        assert b"85.98" in view_after.data
        assert b"Analysis pending" not in view_after.data
        assert b"None" not in view_after.data  # p.word_count should show integer or dash, not "None"
        assert b"Alex Rivera" in view_after.data
        assert b"alex.rivera@dau.ac.in" in view_after.data
        assert b"+91 98765 43210" in view_after.data
        assert b"https://github.com/alexrivera" in view_after.data

        # Check dashboard rendering (no duplicate Key Sections)
        dash = client.get("/dashboard")
        assert dash.status_code == 200
        assert dash.data.count(b"Key Sections") <= 1


def test_upload_backend_timeout_shows_friendly_error_not_account_503(fe, monkeypatch):
    def handler(method, path, **kwargs):
        if method == "POST" and path == "/resumes/upload":
            raise requests.exceptions.ReadTimeout("timed out")
        if method == "GET" and path == "/resumes":
            return FakeResp(200, {"resumes": []})
        raise AssertionError(f"Unexpected call: {method} {path}")

    with fe.app.test_client() as client:
        _auth_session(client, fe, monkeypatch, handler)
        pdf_bytes = (SAMPLES_DIR / "sample_resume.pdf").read_bytes()
        resp = client.post(
            "/upload",
            data={"resume": (io.BytesIO(pdf_bytes), "sample_resume.pdf")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"The account service is temporarily unavailable" not in resp.data
        assert b"temporarily unavailable" in resp.data or b"timed out" in resp.data


def test_run_analysis_failure_surfaces_visible_error_toast(fe, monkeypatch):
    backend_id = "22222222-2222-2222-2222-222222222222"

    def handler(method, path, **kwargs):
        if method == "GET" and path == "/resumes":
            return FakeResp(
                200,
                {
                    "resumes": [
                        {
                            "id": backend_id,
                            "original_filename": "sample_resume.pdf",
                            "file_size_bytes": 12000,
                            "status": "processed",
                            "uploaded_at": "2026-12-06T10:00:00Z",
                            "overall_score": None,
                        }
                    ]
                },
            )
        if method == "POST" and path == f"/resumes/{backend_id}/analyze":
            return FakeResp(404, {"detail": "Uploaded resume file not found in storage."})
        if method == "GET" and path == f"/resumes/extraction/{backend_id}":
            return FakeResp(200, {"skills": ["Python"], "education": [], "projects": [], "experience": []})
        if method == "GET" and path == f"/resumes/extraction/{backend_id}":
            return FakeResp(
                200,
                {
                    "skills": ["Python"],
                    "education": ["B.Tech"],
                    "projects": ["App"],
                    "experience": [],
                    "contact": {
                        "name": "Alex Rivera",
                        "email": "alex.rivera@dau.ac.in",
                        "phone": "+91 98765 43210",
                        "links": ["https://github.com/alexrivera"],
                    },
                    "word_count": 120,
                    "pages": 1,
                },
            )
        if method == "GET" and path == f"/resumes/{backend_id}/analysis":
            return FakeResp(404, {"detail": "Not found"})
        raise AssertionError(f"Unexpected call: {method} {path}")

    with fe.app.test_client() as client:
        _auth_session(client, fe, monkeypatch, handler)
        resp = client.post(f"/resume/{backend_id}/run-analysis", follow_redirects=True)
        assert resp.status_code == 200
        assert b"Uploaded resume file not found in storage." in resp.data


def test_delete_backend_resume_succeeds_from_stateless_worker(fe, monkeypatch):
    backend_id = "33333333-3333-3333-3333-333333333333"
    erased = []

    def handler(method, path, **kwargs):
        if method == "GET" and path == "/resumes":
            return FakeResp(
                200,
                {
                    "resumes": [
                        {
                            "id": backend_id,
                            "original_filename": "sample_resume.pdf",
                            "file_size_bytes": 12000,
                            "status": "processed",
                            "uploaded_at": "2026-12-06T10:00:00Z",
                            "overall_score": None,
                        }
                    ]
                },
            )
        if method == "DELETE" and path == f"/resumes/{backend_id}/erase":
            erased.append(backend_id)
            return FakeResp(200, {"status": "success"})
        raise AssertionError(f"Unexpected call: {method} {path}")

    with fe.app.test_client() as client:
        _auth_session(client, fe, monkeypatch, handler)
        resp = client.post(f"/resume/{backend_id}/delete", follow_redirects=True)
        assert resp.status_code == 200
        assert erased == [backend_id]
        assert b"The resume and its analysis were deleted." in resp.data


def test_first_upload_with_consent_and_stuck_uploaded_recovery(fe, monkeypatch):
    backend_id = "44444444-4444-4444-4444-444444444444"
    state = {"consent_at": None, "status": "uploaded", "extract_calls": 0}

    def fake_request(method, url, **kwargs):
        path = url.replace(fe.app.config["BACKEND_URL"], "")
        if method == "GET" and path == "/auth/me":
            return FakeResp(
                200,
                {
                    "email": "student@dau.ac.in",
                    "role": "student",
                    "name": "Alex Rivera",
                    "consent_at": state["consent_at"],
                },
                {"X-Session-Token": "tok-2"},
            )
        if method == "POST" and path == "/auth/consent":
            state["consent_at"] = "2026-12-06T10:00:00Z"
            return FakeResp(200, {"consent_at": state["consent_at"]})
        if method == "POST" and path == "/resumes/upload":
            return FakeResp(200, {"resume_id": backend_id, "status": "success"})
        if method == "POST" and path == f"/resumes/extract/{backend_id}":
            state["extract_calls"] += 1
            if state["extract_calls"] == 1:
                raise requests.exceptions.ReadTimeout("extract timed out")
            state["status"] = "processed"
            return FakeResp(200, {"technical_skills": ["Python"], "soft_skills": [], "total_count": 1})
        if method == "GET" and path == "/resumes":
            return FakeResp(
                200,
                {
                    "resumes": [
                        {
                            "id": backend_id,
                            "original_filename": "sample_resume.pdf",
                            "file_size_bytes": 12000,
                            "status": state["status"],
                            "uploaded_at": "2026-12-06T10:00:00Z",
                            "overall_score": None,
                        }
                    ]
                },
            )
        if method == "GET" and path == f"/resumes/extraction/{backend_id}":
            return FakeResp(200, {"skills": ["Python"], "education": ["B.Tech"], "projects": [], "experience": []})
        if method == "GET" and path == f"/resumes/{backend_id}/analysis":
            return FakeResp(404, {"detail": "Not found"})
        raise AssertionError(f"Unexpected call: {method} {path}")

    monkeypatch.setattr(fe.requests, "request", fake_request)
    with fe.app.test_client() as client:
        with client.session_transaction() as sess:
            sess["access_token"] = "tok-1"
            sess["user_email"] = "student@dau.ac.in"

        pdf_bytes = (SAMPLES_DIR / "sample_resume.pdf").read_bytes()
        upload_resp = client.post(
            "/upload",
            data={"consent": "on", "resume": (io.BytesIO(pdf_bytes), "sample_resume.pdf")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        assert upload_resp.status_code == 200
        assert b"Process &amp; View" in upload_resp.data

        # Clicking Process & View recovers by automatically retrying extraction
        recovered = client.get(f"/resume/{backend_id}")
        assert recovered.status_code == 200
        assert b"sample_resume.pdf" in recovered.data
        assert state["extract_calls"] == 2


def test_invalid_resume_rejected_before_backend_upload(fe, monkeypatch):
    backend_calls = []

    def handler(method, path, **kwargs):
        backend_calls.append((method, path))
        return FakeResp(200, {"resumes": []})

    with fe.app.test_client() as client:
        _auth_session(client, fe, monkeypatch, handler)
        scanned = (SAMPLES_DIR / "scanned_resume.pdf").read_bytes()
        resp = client.post(
            "/upload",
            data={"resume": (io.BytesIO(scanned), "scanned_resume.pdf")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"ERR_NO_TEXT" in resp.data
        assert all(path == "/resumes" for _, path in backend_calls)
