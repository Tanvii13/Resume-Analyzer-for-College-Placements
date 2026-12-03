import sys
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import app
from app.routers import resumes as resumes_router
from app.services import upload_service

client = TestClient(app)
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "frontend" / "sample_resumes"


class FakeUploadFile:
    def __init__(self, filename: str, content: bytes):
        self.filename = filename
        self._content = content

    async def read(self) -> bytes:
        return self._content

    async def seek(self, offset: int) -> None:
        return None


@pytest.mark.anyio
async def test_validate_and_extract_sample_resume_pdf_with_xref_quirk():
    pdf_bytes = (SAMPLES_DIR / "sample_resume.pdf").read_bytes()
    validated = await upload_service.validate_resume(
        FakeUploadFile("sample_resume.pdf", pdf_bytes)
    )
    assert validated["extension"] == ".pdf"
    assert validated["size_bytes"] == len(pdf_bytes)

    extracted_text = upload_service.extract_resume_text(pdf_bytes, ".pdf")
    assert "Alex Rivera" in extracted_text
    assert "Python" in extracted_text


def test_extract_resume_text_falls_back_to_pypdf_when_pymupdf_unavailable(monkeypatch):
    pdf_bytes = (SAMPLES_DIR / "sample_resume.pdf").read_bytes()

    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "pymupdf":
            raise ImportError("simulated missing pymupdf")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    details = upload_service.extract_resume_details(pdf_bytes, ".pdf")
    assert "Alex Rivera" in details["text"]
    assert details["page_count"] == 1


def test_retrieve_extraction_backfills_contact_and_metadata(monkeypatch):
    app.dependency_overrides[resumes_router.get_current_user] = lambda: SimpleNamespace(
        email="student@example.com"
    )
    try:
        resume_id = str(uuid4())
        user_id = uuid4()
        pdf_bytes = (SAMPLES_DIR / "sample_resume.pdf").read_bytes()
        backfilled = []

        monkeypatch.setattr(resumes_router.ResumeRepository, "get_active_user_id", lambda email: user_id)
        monkeypatch.setattr(
            resumes_router,
            "get_extraction",
            lambda rid, uid: {
                "resume_id": str(rid),
                "skills": ["Python"],
                "education": ["B.Tech"],
                "projects": ["Resume Analyzer"],
                "experience": [],
                "contact": None,
                "word_count": None,
                "pages": None,
            },
        )
        monkeypatch.setattr(
            resumes_router.ResumeRepository,
            "get_resume_file",
            lambda rid, uid: {"storage_key": "stored.pdf", "file_type": "pdf"},
        )
        monkeypatch.setattr(resumes_router, "download_file_from_storage", lambda key: pdf_bytes)
        monkeypatch.setattr(
            resumes_router,
            "save_extraction_metadata",
            lambda rid, uid, **kw: backfilled.append(kw),
        )

        resp = client.get(f"/resumes/extraction/{resume_id}")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["contact"]["name"] == "Alex Rivera"
        assert data["contact"]["email"] == "alex.rivera@dau.ac.in"
        assert "98765" in data["contact"]["phone"]
        assert any("linkedin.com" in link for link in data["contact"]["links"])
        assert data["word_count"] > 50
        assert data["pages"] == 1
        assert len(backfilled) == 1
    finally:
        app.dependency_overrides.pop(resumes_router.get_current_user, None)


def test_supabase_headers_handle_sb_secret_and_jwt_keys():
    secret_headers = upload_service._supabase_headers("sb_secret_abc123", content_type="application/pdf", upsert=True)
    assert secret_headers["apikey"] == "sb_secret_abc123"
    assert "Authorization" not in secret_headers
    assert secret_headers["Content-Type"] == "application/pdf"
    assert secret_headers["x-upsert"] == "true"

    jwt_key = "header.payload.signature"
    jwt_headers = upload_service._supabase_headers(jwt_key)
    assert jwt_headers["apikey"] == jwt_key
    assert jwt_headers["Authorization"] == f"Bearer {jwt_key}"


def test_upload_to_supabase_creates_missing_bucket_and_retries(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co/")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_test123")
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "resumes")

    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        resp = MagicMock()
        if "/storage/v1/bucket" in url:
            resp.status_code = 201
            resp.text = '{"name":"resumes"}'
            return resp
        if len(calls) == 1:
            resp.status_code = 404
            resp.text = '{"statusCode":"404","error":"Bucket not found"}'
            return resp
        resp.status_code = 200
        resp.text = '{"Key":"resumes/test.pdf"}'
        return resp

    monkeypatch.setattr(upload_service.httpx, "post", fake_post)
    upload_service.upload_file_to_storage("test.pdf", b"%PDF-1.4", ".pdf")
    assert len(calls) == 3
    assert calls[1][0].endswith("/storage/v1/bucket")


def test_download_from_supabase_tries_object_endpoint_and_maps_not_found(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_test123")
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "resumes")

    requested_urls = []

    def fake_get(url, **kwargs):
        requested_urls.append(url)
        resp = MagicMock()
        resp.status_code = 200
        resp.content = b"pdf-bytes"
        resp.text = ""
        return resp

    monkeypatch.setattr(upload_service.httpx, "get", fake_get)
    data = upload_service.download_file_from_storage("abc.pdf")
    assert data == b"pdf-bytes"
    assert requested_urls == ["https://example.supabase.co/storage/v1/object/resumes/abc.pdf"]

    def fake_get_400_not_found(url, **kwargs):
        resp = MagicMock()
        resp.status_code = 400
        resp.text = '{"statusCode":"404","error":"not_found","message":"Object not found"}'
        return resp

    monkeypatch.setattr(upload_service.httpx, "get", fake_get_400_not_found)
    with pytest.raises(HTTPException) as exc:
        upload_service.download_file_from_storage("missing.pdf")
    assert exc.value.status_code == 404


def test_upload_network_error_returns_502_not_500(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_test123")

    def boom(*args, **kwargs):
        raise httpx.ConnectTimeout("timed out")

    monkeypatch.setattr(upload_service.httpx, "post", boom)
    with pytest.raises(HTTPException) as exc:
        upload_service.upload_file_to_storage("test.pdf", b"%PDF-", ".pdf")
    assert exc.value.status_code == 502


def test_upload_endpoint_does_not_mask_502_with_cleanup(monkeypatch):
    app.dependency_overrides[resumes_router.get_current_user] = lambda: SimpleNamespace(
        email="student@example.com"
    )
    delete_called = []
    monkeypatch.setattr(
        resumes_router,
        "upload_file_to_storage",
        MagicMock(side_effect=HTTPException(status_code=502, detail="Failed to upload resume to Supabase Storage (500)")),
    )
    monkeypatch.setattr(
        resumes_router,
        "delete_file_from_storage",
        lambda key: delete_called.append(key),
    )
    try:
        pdf_bytes = (SAMPLES_DIR / "sample_resume.pdf").read_bytes()
        resp = client.post(
            "/resumes/upload",
            files={"file": ("sample_resume.pdf", pdf_bytes, "application/pdf")},
        )
        assert resp.status_code == 502
        assert delete_called == []
    finally:
        app.dependency_overrides.pop(resumes_router.get_current_user, None)


def test_analyze_endpoint_runs_pipeline_and_validates_uuid(monkeypatch):
    app.dependency_overrides[resumes_router.get_current_user] = lambda: SimpleNamespace(
        email="student@example.com"
    )
    try:
        bad = client.post("/resumes/not-a-uuid/analyze")
        assert bad.status_code == 400

        bad_get = client.get("/resumes/not-a-uuid/analysis")
        assert bad_get.status_code == 400

        resume_id = str(uuid4())
        user_id = uuid4()
        pdf_bytes = (SAMPLES_DIR / "sample_resume.pdf").read_bytes()

        monkeypatch.setattr(resumes_router.ResumeRepository, "get_active_user_id", lambda email: user_id)
        monkeypatch.setattr(
            resumes_router.ResumeRepository,
            "get_resume_metadata",
            lambda rid, uid: {
                "storage_key": "stored.pdf",
                "file_type": "pdf",
                "original_filename": "sample_resume.pdf",
            },
        )
        monkeypatch.setattr(resumes_router, "download_file_from_storage", lambda key: pdf_bytes)
        monkeypatch.setattr(
            resumes_router,
            "save_resume_analysis",
            lambda rid, uid, payload: {
                "analysis_id": str(uuid4()),
                "resume_id": str(rid),
                "status": "completed",
                "overall_score": payload["overall_score"],
                "formatting_score": payload["formatting_analysis"]["formatting_score"],
                "completed_at": "2026-12-06T11:00:00Z",
                "modules": {
                    "resume_scoring": {"overall_score": payload["overall_score"]},
                    "formatting_analysis": payload["formatting_analysis"],
                    "content_quality": payload["content_quality_analysis"],
                    "improvement_areas": payload["improvement_areas"],
                },
                "full_analysis": payload,
            },
        )

        resp = client.post(f"/resumes/{resume_id}/analyze")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "completed"
        assert body["overall_score"] is not None
        assert set(body["modules"].keys()) == {
            "resume_scoring",
            "formatting_analysis",
            "content_quality",
            "improvement_areas",
        }
    finally:
        app.dependency_overrides.pop(resumes_router.get_current_user, None)


def test_analyze_endpoint_uses_raw_text_fallback_when_storage_404(monkeypatch):
    app.dependency_overrides[resumes_router.get_current_user] = lambda: SimpleNamespace(
        email="student@example.com"
    )
    try:
        resume_id = str(uuid4())
        user_id = uuid4()
        monkeypatch.setattr(resumes_router.ResumeRepository, "get_active_user_id", lambda email: user_id)
        monkeypatch.setattr(
            resumes_router.ResumeRepository,
            "get_resume_metadata",
            lambda rid, uid: {
                "storage_key": "missing.pdf",
                "file_type": "pdf",
                "original_filename": "sample_resume.pdf",
            },
        )
        monkeypatch.setattr(
            resumes_router,
            "download_file_from_storage",
            MagicMock(side_effect=HTTPException(status_code=404, detail="Uploaded resume file not found in storage.")),
        )
        monkeypatch.setattr(
            resumes_router,
            "save_resume_analysis",
            lambda rid, uid, payload: {
                "analysis_id": str(uuid4()),
                "resume_id": str(rid),
                "status": "completed",
                "overall_score": payload["overall_score"],
                "formatting_score": payload["formatting_analysis"]["formatting_score"],
                "completed_at": "2026-12-06T11:00:00Z",
                "modules": {"resume_scoring": {"overall_score": payload["overall_score"]}},
                "full_analysis": payload,
            },
        )

        no_fallback = client.post(f"/resumes/{resume_id}/analyze")
        assert no_fallback.status_code == 404

        with_fallback = client.post(
            f"/resumes/{resume_id}/analyze",
            json={
                "raw_text": (
                    "Alex Rivera\nalex@dau.ac.in\n+91 9876543210\n"
                    "EDUCATION\nB.Tech Computer Science\n"
                    "SKILLS\nPython, SQL, FastAPI, Git\n"
                    "PROJECTS\nResume Analyzer\nBuilt REST API reducing latency by 30%."
                )
            },
        )
        assert with_fallback.status_code == 200, with_fallback.text
        assert with_fallback.json()["overall_score"] is not None
    finally:
        app.dependency_overrides.pop(resumes_router.get_current_user, None)
