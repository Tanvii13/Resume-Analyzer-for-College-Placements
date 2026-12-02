import os
import httpx
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile

from docx import Document
from fastapi import HTTPException, UploadFile
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
SUPPORTED_EXTENSIONS = {".pdf", ".docx"}


async def validate_resume(file: UploadFile) -> dict:
    """Validate the filename, size, and readability of a resume."""

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Please select a resume file.",
        )

    filename = Path(file.filename).name.strip()
    extension = Path(filename).suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Unsupported file format. Please upload a PDF or DOCX file.",
        )

    content = await file.read()
    await file.seek(0)

    if not content:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is empty. Please choose another file.",
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="The resume exceeds the 5 MB upload limit.",
        )

    try:
        if extension == ".pdf":
            if not content.startswith(b"%PDF-"):
                raise HTTPException(
                    status_code=400,
                    detail="The file does not appear to be a valid PDF.",
                )

            reader = PdfReader(BytesIO(content), strict=True)

            if reader.is_encrypted:
                raise HTTPException(
                    status_code=400,
                    detail="Password-protected PDFs are not supported.",
                )

            # Force the reader to inspect the document's page structure.
            _ = len(reader.pages)

        elif extension == ".docx":
            if not content.startswith(b"PK"):
                raise HTTPException(
                    status_code=400,
                    detail="The file does not appear to be a valid DOCX document.",
                )

            Document(BytesIO(content))

    except HTTPException:
        raise
    except (PdfReadError, BadZipFile, ValueError, KeyError, OSError) as exc:
        raise HTTPException(
            status_code=400,
            detail="The document is corrupted or unreadable. Please upload another file.",
        ) from exc

    return {
        "filename": filename,
        "extension": extension,
        "size_bytes": len(content),
        "content": content,
    }


def extract_resume_text(content: bytes, extension: str) -> str:
    """
    Extract readable text from PDF or DOCX resume files.
    """

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Resume file is empty.",
        )

    try:
        if extension == ".pdf":
            reader = PdfReader(BytesIO(content), strict=True)

            if reader.is_encrypted:
                raise HTTPException(
                    status_code=400,
                    detail="Password-protected PDFs are not supported.",
                )

            text_parts = []

            for page in reader.pages:
                page_text = page.extract_text()

                if page_text:
                    text_parts.append(page_text)

            extracted_text = "\n".join(text_parts)

        elif extension == ".docx":
            document = Document(BytesIO(content))

            text_parts = []

            # Extract text from paragraphs.
            for paragraph in document.paragraphs:
                if paragraph.text.strip():
                    text_parts.append(paragraph.text)

            # Extract text from tables.
            for table in document.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if cell.text.strip():
                            text_parts.append(cell.text)

            extracted_text = "\n".join(text_parts)

        else:
            raise HTTPException(
                status_code=415,
                detail="Unsupported resume format.",
            )

        if not extracted_text.strip():
            raise HTTPException(
                status_code=422,
                detail="No readable text found in the resume.",
            )

        return extracted_text.strip()

    except HTTPException:
        raise

    except (PdfReadError, BadZipFile, ValueError, KeyError, OSError) as exc:
        raise HTTPException(
            status_code=422,
            detail="Unable to extract text from the resume.",
        ) from exc


# =====================================================================
# Private Supabase Storage Integration (uses httpx — already installed)
# Falls back to local disk ONLY when SUPABASE_URL is unset (for pytest).
# =====================================================================

STORAGE_LOCAL_FALLBACK = Path(__file__).resolve().parents[2] / "storage" / "resumes"


def _supabase_storage_config():
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("SUPABASE_STORAGE_BUCKET", "resumes").strip() or "resumes"
    return url, key, bucket


def _supabase_headers(key: str, content_type: str | None = None) -> dict:
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key,
    }
    if content_type:
        headers["Content-Type"] = content_type
        headers["x-upsert"] = "true"
    return headers


def upload_file_to_storage(storage_key: str, content: bytes, extension: str) -> None:
    """Upload resume bytes to a Private Supabase Storage bucket."""
    url, key, bucket = _supabase_storage_config()
    if not url or not key:
        STORAGE_LOCAL_FALLBACK.mkdir(parents=True, exist_ok=True)
        (STORAGE_LOCAL_FALLBACK / storage_key).write_bytes(content)
        return

    mime = (
        "application/pdf"
        if extension.lower() == ".pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    endpoint = f"{url}/storage/v1/object/{bucket}/{storage_key}"
    resp = httpx.post(
        endpoint,
        content=content,
        headers=_supabase_headers(key, content_type=mime),
        timeout=30.0,
    )
    if resp.status_code not in (200, 201):
        raise HTTPException(
            status_code=502,
            detail=f"Failed to upload resume to Supabase Storage ({resp.status_code}): {resp.text[:200]}",
        )


def download_file_from_storage(storage_key: str) -> bytes:
    """Download resume bytes from the Private Supabase Storage bucket."""
    url, key, bucket = _supabase_storage_config()
    if not url or not key:
        local_path = STORAGE_LOCAL_FALLBACK / storage_key
        if not local_path.is_file():
            raise HTTPException(status_code=404, detail="Uploaded resume file not found.")
        return local_path.read_bytes()

    endpoint = f"{url}/storage/v1/object/authenticated/{bucket}/{storage_key}"
    resp = httpx.get(endpoint, headers=_supabase_headers(key), timeout=30.0)
    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail="Uploaded resume file not found in storage.")
    if resp.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to download resume from Supabase Storage ({resp.status_code}): {resp.text[:200]}",
        )
    return resp.content


def delete_file_from_storage(storage_key: str) -> None:
    """Delete resume bytes from the Private Supabase Storage bucket."""
    url, key, bucket = _supabase_storage_config()
    if not url or not key:
        (STORAGE_LOCAL_FALLBACK / storage_key).unlink(missing_ok=True)
        return

    endpoint = f"{url}/storage/v1/object/{bucket}/{storage_key}"
    resp = httpx.delete(endpoint, headers=_supabase_headers(key), timeout=20.0)
    if resp.status_code not in (200, 204, 404):
        raise HTTPException(
            status_code=502,
            detail=f"Failed to delete resume from Supabase Storage ({resp.status_code}): {resp.text[:200]}",
        )
