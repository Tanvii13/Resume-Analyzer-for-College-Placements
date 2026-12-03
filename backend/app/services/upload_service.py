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

            reader = PdfReader(BytesIO(content), strict=False)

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


def _extract_pypdf_links(reader: PdfReader) -> list[str]:
    links: list[str] = []
    for page in reader.pages:
        try:
            annots = page.get("/Annots") or []
            for annot in annots:
                obj = annot.get_object()
                action = obj.get("/A")
                if action and "/URI" in action:
                    uri = str(action["/URI"]).strip()
                    if uri and uri not in links:
                        links.append(uri)
        except Exception:
            continue
    return links


def extract_resume_details(content: bytes, extension: str) -> dict:
    """
    Extract readable text, page count, and embedded URI links from PDF or DOCX resumes.
    """

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Resume file is empty.",
        )

    ext = extension.lower()
    page_count: int | None = None
    links: list[str] = []
    extracted_text = ""

    try:
        if ext == ".pdf":
            # Prefer PyMuPDF when available for accurate word spacing and link annotations.
            pymupdf_error: Exception | None = None
            try:
                import pymupdf

                with pymupdf.open(stream=content, filetype="pdf") as doc:
                    if doc.is_encrypted:
                        raise HTTPException(
                            status_code=400,
                            detail="Password-protected PDFs are not supported.",
                        )
                    page_count = len(doc)
                    text_parts = []
                    for page in doc:
                        page_text = page.get_text("text") or ""
                        if page_text.strip():
                            text_parts.append(page_text)
                        for link in page.get_links() or []:
                            uri = (link.get("uri") or "").strip()
                            if uri and uri not in links:
                                links.append(uri)
                    extracted_text = "\n".join(text_parts)
            except ImportError:
                pass
            except HTTPException:
                raise
            except Exception as exc:
                pymupdf_error = exc

            # Fallback to pypdf when PyMuPDF is unavailable, failed, or yielded no text.
            if not extracted_text.strip():
                try:
                    reader = PdfReader(BytesIO(content), strict=False)

                    if reader.is_encrypted:
                        raise HTTPException(
                            status_code=400,
                            detail="Password-protected PDFs are not supported.",
                        )

                    page_count = len(reader.pages)
                    text_parts = []
                    for page in reader.pages:
                        page_text = page.extract_text()
                        if page_text:
                            text_parts.append(page_text)

                    extracted_text = "\n".join(text_parts)
                    for uri in _extract_pypdf_links(reader):
                        if uri not in links:
                            links.append(uri)
                except HTTPException:
                    raise
                except Exception:
                    if pymupdf_error is not None:
                        raise ValueError("Unable to read PDF.") from pymupdf_error
                    raise

        elif ext == ".docx":
            document = Document(BytesIO(content))

            text_parts = []

            for section in document.sections:
                for paragraph in section.header.paragraphs:
                    if paragraph.text.strip():
                        text_parts.append(paragraph.text)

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

            for section in document.sections:
                for paragraph in section.footer.paragraphs:
                    if paragraph.text.strip():
                        text_parts.append(paragraph.text)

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

        return {
            "text": extracted_text.strip(),
            "page_count": page_count,
            "links": links,
        }

    except HTTPException:
        raise

    except (PdfReadError, BadZipFile, ValueError, KeyError, OSError) as exc:
        raise HTTPException(
            status_code=422,
            detail="Unable to extract text from the resume.",
        ) from exc


def extract_resume_text(content: bytes, extension: str) -> str:
    """
    Extract readable text from PDF or DOCX resume files.
    """
    return extract_resume_details(content, extension)["text"]


# =====================================================================
# Private Supabase Storage Integration (uses httpx — already installed)
# Falls back to local disk ONLY when SUPABASE_URL is unset (for pytest).
# =====================================================================

STORAGE_LOCAL_FALLBACK = Path(__file__).resolve().parents[2] / "storage" / "resumes"


def _supabase_storage_config():
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("SUPABASE_STORAGE_BUCKET", "resumes").strip() or "resumes"
    return url, key, bucket


def _is_jwt_key(key: str) -> bool:
    return key.count(".") == 2 and not key.startswith("sb_secret_")


def _supabase_headers(
    key: str,
    content_type: str | None = None,
    *,
    upsert: bool = False,
) -> dict:
    headers = {"apikey": key}
    if _is_jwt_key(key):
        headers["Authorization"] = f"Bearer {key}"
    if content_type:
        headers["Content-Type"] = content_type
    if upsert:
        headers["x-upsert"] = "true"
    return headers


def _ensure_private_bucket(url: str, key: str, bucket: str) -> bool:
    """Create the private Supabase Storage bucket if it does not exist."""
    try:
        resp = httpx.post(
            f"{url}/storage/v1/bucket",
            json={"id": bucket, "name": bucket, "public": False},
            headers=_supabase_headers(key, content_type="application/json"),
            timeout=15.0,
        )
        return resp.status_code in (200, 201, 409)
    except httpx.HTTPError:
        return False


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
    headers = _supabase_headers(key, content_type=mime, upsert=True)
    try:
        resp = httpx.post(endpoint, content=content, headers=headers, timeout=30.0)
        if resp.status_code in (400, 404) and "bucket not found" in resp.text.lower():
            if _ensure_private_bucket(url, key, bucket):
                resp = httpx.post(endpoint, content=content, headers=headers, timeout=30.0)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to upload resume to Supabase Storage ({type(exc).__name__}).",
        ) from exc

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

    headers = _supabase_headers(key)
    primary_endpoint = f"{url}/storage/v1/object/{bucket}/{storage_key}"
    fallback_endpoint = f"{url}/storage/v1/object/authenticated/{bucket}/{storage_key}"
    try:
        resp = httpx.get(primary_endpoint, headers=headers, timeout=30.0)
        if resp.status_code in (401, 403):
            resp = httpx.get(fallback_endpoint, headers=headers, timeout=30.0)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to download resume from Supabase Storage ({type(exc).__name__}).",
        ) from exc

    body_lower = resp.text.lower()
    if resp.status_code == 404 or (
        resp.status_code == 400
        and any(marker in body_lower for marker in ("not_found", "object not found", "nosuchkey", '"404"'))
    ):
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
    try:
        resp = httpx.delete(endpoint, headers=_supabase_headers(key), timeout=20.0)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to delete resume from Supabase Storage ({type(exc).__name__}).",
        ) from exc
    if resp.status_code not in (200, 204, 404):
        raise HTTPException(
            status_code=502,
            detail=f"Failed to delete resume from Supabase Storage ({resp.status_code}): {resp.text[:200]}",
        )
