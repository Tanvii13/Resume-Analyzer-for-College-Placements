import logging
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from pydantic import BaseModel

from app.repositories.resume_repository import (
    ResumeRepository,
    ResumeNotFoundError as RepositoryResumeNotFoundError,
    UserNotFoundError,
)
from app.routers.auth import UserResponse, get_current_user

from app.schemas.extraction import (
    ExtractionData,
    SkillExtractionResult,
)

from app.schemas.sprint3_schemas import (
    BulletAuditRequest,
    BulletAuditResponse,
    ResumeSuggestionsResponse,
    JDCompareRequest,
    JDCompareResponse,
    SectionSuggestion,
    JDMetadata,
    ImprovementAreasResponse,
    ImprovementAreaItem,
)

from app.schemas.privacy_schemas import (
    AnonymizedResumeResponse,
    DirectMaskRequest,
    DirectMaskResponse,
)

from app.services.upload_service import (
    validate_resume,
    extract_resume_details,
    extract_resume_text,
    upload_file_to_storage,
    download_file_from_storage,
    delete_file_from_storage,
)

from app.services.skill_extractor import SkillExtractor
from app.services.resume_section_extractor import extract_resume_sections

from app.services.persistence_service import (
    save_extraction,
    save_extraction_metadata,
    get_extraction,
    save_resume_analysis,
    get_saved_resume_analysis,
    ResumeNotFoundError,
    ExtractionNotFoundError,
)
from app.nlp.analysis import ResumeAnalysisPipeline
from app.nlp.extractors.contact import ContactExtractor
from app.nlp.preprocessing import segment_text
from app.nlp.sections import classify_sections

from app.services.suggestion_service import SuggestionService
from app.services.jd_matcher import JDMatcherService
from app.services.jd_parser import JDParser
from app.services.improvement_detector import ImprovementDetector
from app.services.privacy_masking_service import PrivacyMaskingService


router = APIRouter(
    prefix="/resumes",
    tags=["Resume Upload"],
)

logger = logging.getLogger(__name__)

STORAGE_DIR = (
    Path(__file__).resolve().parents[2]
    / "storage"
    / "resumes"
)

suggestion_service = SuggestionService()
jd_matcher_service = JDMatcherService()
skill_extractor_service = SkillExtractor()
jd_parser_service = JDParser()
improvement_detector_service = ImprovementDetector()


# ==================================================
# HELPER: VERIFY RESUME OWNERSHIP AND GET DATA
# ==================================================

def _extract_contact_metadata(
    resume_text: str,
    extra_links: list[str] | None = None,
) -> dict:
    """Extract candidate contact details (name, email, phone, profile links)."""
    segmented = segment_text(resume_text)
    section_map = classify_sections(segmented)
    info = ContactExtractor().extract(section_map, segmented)

    name = info.full_name
    if not name:
        import re as _re

        for raw_line in resume_text.splitlines()[:8]:
            for part in _re.split(r"\s*[|•·]\s*", raw_line.strip()):
                candidate = part.strip()
                if (
                    2 <= len(candidate) <= 60
                    and "@" not in candidate
                    and "http" not in candidate.lower()
                    and not _re.search(r"\d", candidate)
                    and 1 <= len(candidate.split()) <= 5
                ):
                    name = candidate
                    break
            if name:
                break

    email = info.email
    links: list[str] = []
    seen_links: set[str] = set()

    def _add_link(url: str | None) -> None:
        if not url:
            return
        cleaned = url.strip().rstrip("/")
        lower = cleaned.lower()
        if not cleaned or lower.startswith("mailto:") or lower in seen_links:
            return
        seen_links.add(lower)
        links.append(cleaned)

    for candidate_url in (
        [info.linkedin_url, info.github_url, info.portfolio_url]
        + list((info.coding_profiles or {}).values())
        + list(info.all_urls or [])
    ):
        _add_link(candidate_url)

    for uri in extra_links or []:
        raw_uri = uri.strip()
        if raw_uri.lower().startswith("mailto:"):
            addr = raw_uri[7:].split("?")[0].strip().lower()
            if addr and "@" in addr and not email:
                email = addr
        elif raw_uri.lower().startswith(("http://", "https://")):
            _add_link(raw_uri)

    return {
        "name": name,
        "email": email,
        "phone": info.phone,
        "links": links,
    }


def get_owned_resume_data(
    resume_id: str,
    current_user: UserResponse,
):
    try:
        parsed_resume_id = UUID(resume_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid resume ID format.",
        )

    try:
        user_id = ResumeRepository.get_active_user_id(
            current_user.email
        )

        resume = ResumeRepository.get_resume_file(
            parsed_resume_id,
            user_id,
        )

    except UserNotFoundError:
        raise HTTPException(
            status_code=401,
            detail="User account not found or inactive.",
        )

    except RepositoryResumeNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Resume not found.",
        )

    storage_key = resume["storage_key"]
    file_type = resume["file_type"]

    if Path(storage_key).name != storage_key:
        raise HTTPException(
            status_code=400,
            detail="Invalid resume storage path.",
        )

    try:
        extracted_data = get_extraction(
            parsed_resume_id,
            user_id,
        )
    except (ResumeNotFoundError, ExtractionNotFoundError):
        extracted_data = None

    resume_text = extract_resume_text(
        download_file_from_storage(storage_key),
        f".{file_type.lower()}",
    )

    return extracted_data, resume_text


# ==================================================
# 1. UPLOAD RESUME API
# ==================================================

@router.post("/upload")
async def upload_resume(
    file: UploadFile = File(...),
    current_user: UserResponse = Depends(get_current_user),
):
    """
    Validate, store, and register an uploaded resume.
    Supports PDF and DOCX files.
    """

    validated_file = await validate_resume(file)

    storage_key = f"{uuid4().hex}{validated_file['extension']}"
    uploaded_to_storage = False

    try:
        upload_file_to_storage(
            storage_key=storage_key,
            content=validated_file["content"],
            extension=validated_file["extension"],
        )
        uploaded_to_storage = True

        user_id = ResumeRepository.get_active_user_id(
            current_user.email
        )

        resume_id = ResumeRepository.create_resume(
            user_id=user_id,
            filename=validated_file["filename"],
            storage_key=storage_key,
            file_type=validated_file["extension"].lstrip("."),
            file_size_bytes=validated_file["size_bytes"],
        )

    except UserNotFoundError:
        if uploaded_to_storage:
            try:
                delete_file_from_storage(storage_key)
            except Exception:
                logger.exception(
                    "Could not remove uploaded resume file."
                )

        raise HTTPException(
            status_code=401,
            detail="User account not found or inactive.",
        )

    except Exception as exc:
        if uploaded_to_storage:
            try:
                delete_file_from_storage(storage_key)
            except Exception:
                logger.exception(
                    "Could not remove uploaded resume file."
                )

        if isinstance(exc, HTTPException):
            raise

        logger.exception(
            "Error while uploading resume."
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to save the resume. Please try again.",
        ) from exc

    return {
        "message": "Resume uploaded successfully.",
        "status": "success",
        "resume_id": str(resume_id),
        "filename": validated_file["filename"],
        "file_type": validated_file["extension"],
        "size_bytes": validated_file["size_bytes"],
        "parsing": {
            "status": "pending",
            "message": "Resume is ready for skill extraction.",
        },
    }


# ==================================================
# 2. EXTRACT RESUME INFORMATION API
# ==================================================

@router.post(
    "/extract/{resume_id}",
    response_model=SkillExtractionResult,
)
async def extract_resume(
    resume_id: str,
    current_user: UserResponse = Depends(get_current_user),
):
    """
    Extract skills, education, projects, and experience
    from an uploaded resume and save them in PostgreSQL.
    """

    try:
        resume_id = UUID(resume_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid resume ID format.",
        )

    user_id = None

    try:
        user_id = ResumeRepository.get_active_user_id(
            current_user.email
        )

        resume = ResumeRepository.get_resume_file(
            resume_id,
            user_id,
        )

        storage_key = resume["storage_key"]
        file_type = resume["file_type"]

        ResumeRepository.update_status(
            resume_id=resume_id,
            user_id=user_id,
            new_status="processing",
            error_message=None,
        )

        if Path(storage_key).name != storage_key:
            raise ValueError(
                "Invalid resume storage path."
            )

        content = download_file_from_storage(storage_key)

        details = extract_resume_details(
            content,
            f".{file_type.lower()}",
        )
        resume_text = details["text"]

        extractor = SkillExtractor()

        skill_result = extractor.extract_skills(
            resume_text
        )

        all_skills = list(
            dict.fromkeys(
                skill_result["technical_skills"]
                + skill_result["soft_skills"]
            )
        )

        section_result = extract_resume_sections(
            resume_text
        )
        contact = _extract_contact_metadata(
            resume_text,
            details.get("links"),
        )

        extracted_data = {
            "skills": all_skills,
            "education": section_result["education"],
            "projects": section_result["projects"],
            "experience": section_result["experience"],
            "contact": contact,
            "word_count": len(resume_text.split()),
            "pages": details.get("page_count"),
        }

        save_extraction(
            resume_id,
            user_id,
            extracted_data,
        )

        return SkillExtractionResult(
            technical_skills=skill_result["technical_skills"],
            soft_skills=skill_result["soft_skills"],
            total_count=skill_result["total_count"],
        )

    except HTTPException as exc:
        if user_id is not None:
            try:
                ResumeRepository.update_status(
                    resume_id=resume_id,
                    user_id=user_id,
                    new_status="failed",
                    error_message=str(exc.detail)[:1000],
                )
            except Exception:
                logger.exception(
                    "Could not update failed resume status."
                )

        raise

    except UserNotFoundError:
        raise HTTPException(
            status_code=401,
            detail="User account not found or inactive.",
        )

    except RepositoryResumeNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Resume not found.",
        )

    except Exception as exc:
        logger.exception(
            "Resume extraction failed."
        )

        if user_id is not None:
            try:
                ResumeRepository.update_status(
                    resume_id=resume_id,
                    user_id=user_id,
                    new_status="failed",
                    error_message="Resume extraction failed.",
                )
            except Exception:
                logger.exception(
                    "Could not update failed resume status."
                )

        raise HTTPException(
            status_code=500,
            detail="Resume extraction failed. Please try again.",
        ) from exc


# ==================================================
# 3. GET SAVED EXTRACTION API
# ==================================================

@router.get(
    "/extraction/{resume_id}",
    response_model=ExtractionData,
)
async def retrieve_extraction(
    resume_id: str,
    current_user: UserResponse = Depends(get_current_user),
):
    """
    Retrieve previously saved extraction data
    for the authenticated user.
    """

    try:
        resume_id = UUID(resume_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid resume ID format.",
        )

    try:
        user_id = ResumeRepository.get_active_user_id(
            current_user.email
        )

        extracted_data = get_extraction(
            resume_id,
            user_id,
        )

        contact = extracted_data.get("contact")
        word_count = extracted_data.get("word_count")
        pages = extracted_data.get("pages")

        # Best-effort backfill for resumes extracted before contact/metadata persistence.
        if (
            not isinstance(contact, dict)
            or not any(contact.get(k) for k in ("name", "email", "phone", "links"))
            or word_count is None
        ):
            try:
                resume_file = ResumeRepository.get_resume_file(resume_id, user_id)
                content = download_file_from_storage(resume_file["storage_key"])
                details = extract_resume_details(
                    content,
                    f".{resume_file['file_type'].lower()}",
                )
                contact = _extract_contact_metadata(
                    details["text"],
                    details.get("links"),
                )
                word_count = len(details["text"].split())
                pages = details.get("page_count")
                save_extraction_metadata(
                    resume_id,
                    user_id,
                    contact=contact,
                    word_count=word_count,
                    pages=pages,
                )
            except Exception:
                pass

        return {
            "skills": extracted_data["skills"],
            "education": extracted_data["education"],
            "projects": extracted_data["projects"],
            "experience": extracted_data["experience"],
            "contact": contact,
            "word_count": word_count,
            "pages": pages,
        }

    except ResumeNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Resume not found.",
        )

    except ExtractionNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Extraction data not found for this resume.",
        )

    except UserNotFoundError:
        raise HTTPException(
            status_code=401,
            detail="User account not found or inactive.",
        )

    except RepositoryResumeNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Resume not found.",
        )

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Unable to retrieve extraction data."
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve extraction data.",
        ) from exc


# ==================================================
# 4. BULLET POINT AUDIT API - US-09
# ==================================================

@router.post(
    "/feedback/bullet-audit",
    response_model=BulletAuditResponse,
    status_code=status.HTTP_200_OK,
)
def audit_single_bullet(
    payload: BulletAuditRequest,
):
    """
    US-09: Evaluates a single resume bullet point
    against the STAR formula and returns suggestions.
    """

    try:
        result = suggestion_service.analyze_bullet_point(
            payload.bullet_text
        )

        return BulletAuditResponse(**result)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )


# ==================================================
# 5. RESUME SUGGESTIONS API - US-09
# ==================================================

@router.get(
    "/{resume_id}/suggestions",
    response_model=ResumeSuggestionsResponse,
    status_code=status.HTTP_200_OK,
)
def get_resume_suggestions(
    resume_id: str,
    current_user: UserResponse = Depends(get_current_user),
):
    """
    US-09: Returns contextual improvement suggestions
    for a specific authenticated user's resume.
    """

    try:
        extracted_data, raw_text = get_owned_resume_data(
            resume_id,
            current_user,
        )

        dynamic_skills = skill_extractor_service.extract_skills(raw_text)

        raw_suggestions = (
            suggestion_service.generate_resume_suggestions(
                extracted_skills=dynamic_skills,
                raw_text=raw_text,
            )
        )

        priority_counts = {
            "High": 0,
            "Medium": 0,
            "Low": 0,
        }

        for suggestion in raw_suggestions:
            priority = suggestion.get(
                "priority",
                "Medium",
            )

            priority_counts[priority] = (
                priority_counts.get(priority, 0) + 1
            )

        formatted_suggestions = [
            SectionSuggestion(**suggestion)
            for suggestion in raw_suggestions
        ]

        return ResumeSuggestionsResponse(
            resume_id=UUID(resume_id),
            suggestions_count=len(formatted_suggestions),
            priority_breakdown=priority_counts,
            suggestions=formatted_suggestions,
        )

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Failed to generate resume suggestions."
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to generate resume suggestions.",
        ) from exc


# ==================================================
# 6. JOB DESCRIPTION COMPARISON API - US-11
# ==================================================

@router.post(
    "/{resume_id}/compare-jd",
    response_model=JDCompareResponse,
    status_code=status.HTTP_200_OK,
)
def compare_resume_with_job_description(
    resume_id: str,
    payload: JDCompareRequest,
    current_user: UserResponse = Depends(get_current_user),
):
    """
    US-11: Sanitizes and parses a job description,
    extracts its metadata, and compares its skills
    against the authenticated user's resume.
    """

    try:
        extracted_data, raw_text = get_owned_resume_data(
            resume_id,
            current_user,
        )

        resume_skills = []

        if extracted_data is not None:
            if isinstance(extracted_data, dict):
                resume_skills = extracted_data.get("skills", [])
            else:
                resume_skills = getattr(
                    extracted_data,
                    "skills",
                    [],
                )

        if not resume_skills and raw_text:
            extracted = skill_extractor_service.extract_skills(
                raw_text
            )

            resume_skills = (
                extracted.get("technical_skills", [])
                + extracted.get("soft_skills", [])
            )

        parsed_jd = jd_parser_service.parse_job_description(
            payload.jd_text
        )

        match_result = jd_matcher_service.match_resume_with_jd(
            resume_skills=resume_skills,
            jd_text=parsed_jd.clean_text,
        )

        target_role = (
            payload.target_role.strip()
            if payload.target_role and payload.target_role.strip()
            else parsed_jd.title
        )

        return JDCompareResponse(
            resume_id=UUID(resume_id),
            target_role=target_role,
            jd_metadata=JDMetadata(
                title=parsed_jd.title,
                experience_level=parsed_jd.experience_level,
                minimum_experience_years=parsed_jd.minimum_experience_years,
                required_degrees=parsed_jd.required_degrees,
                required_disciplines=parsed_jd.required_disciplines,
                word_count=parsed_jd.word_count,
                clean_text=parsed_jd.clean_text,
            ),
            **match_result,
        )

    except HTTPException:
        raise

    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    except Exception as exc:
        logger.exception(
            "Job description comparison failed."
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to compare resume with job description.",
        ) from exc


# ==================================================
# 7. IMPROVEMENT AREAS API - US-08
# ==================================================

@router.get(
    "/{resume_id}/improvement-areas",
    response_model=ImprovementAreasResponse,
    status_code=status.HTTP_200_OK,
)
def get_resume_improvement_areas(
    resume_id: str,
    current_user: UserResponse = Depends(get_current_user),
):
    """
    US-08: Detect weak and missing resume areas,
    explain their importance, and rank them by priority.
    """

    try:
        extracted_data, raw_text = get_owned_resume_data(
            resume_id,
            current_user,
        )

        structured_data = None

        if extracted_data is not None:
            if isinstance(extracted_data, dict):
                structured_data = extracted_data
            else:
                structured_data = (
                    extracted_data.model_dump()
                    if hasattr(extracted_data, "model_dump")
                    else None
                )

        report = improvement_detector_service.detect_improvements(
            raw_text=raw_text,
            structured_data=structured_data,
        )

        return ImprovementAreasResponse(
            resume_id=UUID(resume_id),
            total_issues_count=report.total_issues,
            priority_breakdown=report.priority_breakdown,
            improvement_areas=[
                ImprovementAreaItem(
                    id=issue.id,
                    section=issue.section,
                    priority=issue.priority,
                    issue=issue.issue,
                    reason=issue.reason,
                    remediation=issue.remediation,
                )
                for issue in report.improvement_areas
            ],
        )

    except HTTPException:
        raise

    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    except Exception as exc:
        logger.exception("Failed to detect resume improvement areas.")

        raise HTTPException(
            status_code=500,
            detail="Unable to detect resume improvement areas.",
        ) from exc


# ==================================================
# 8. ANONYMIZED RESUME VIEW API - US-17
# ==================================================

@router.get(
    "/{resume_id}/anonymized-view",
    response_model=AnonymizedResumeResponse,
    status_code=status.HTTP_200_OK,
)
def get_anonymized_resume_view(
    resume_id: str,
    mask_style: str = "tag",
    current_user: UserResponse = Depends(get_current_user),
):
    """
    US-17: Returns a privacy-compliant, anonymized view of a resume
    for blind candidate screening by placement officers and recruiters.
    Contact PII (email, phone, pincode) is redacted while preserving technical
    skills, academic scores, and project metrics intact.
    """
    try:
        extracted_data, raw_text = get_owned_resume_data(
            resume_id,
            current_user,
        )

        candidate_name = None
        if extracted_data is not None:
            if isinstance(extracted_data, dict):
                candidate_name = extracted_data.get("candidate_name")
            else:
                candidate_name = getattr(extracted_data, "candidate_name", None)

        masked_text, pii_stats, masked_fields = PrivacyMaskingService.anonymize_text(
            text=raw_text,
            candidate_name=candidate_name,
            style=mask_style,
        )

        skills = []
        if extracted_data is not None:
            if isinstance(extracted_data, dict):
                skills = extracted_data.get("skills", [])
            else:
                skills = getattr(extracted_data, "skills", [])

        if not skills and raw_text:
            extracted_skills_dict = skill_extractor_service.extract_skills(raw_text)
            tech = extracted_skills_dict.get("technical_skills", [])
            soft = extracted_skills_dict.get("soft_skills", [])
            skills = list(dict.fromkeys(tech + soft))

        candidate_hash = PrivacyMaskingService.generate_candidate_hash(
            str(current_user.email)
        )

        exp_years = None
        cgpa = None
        degree = None
        if extracted_data is not None:
            if isinstance(extracted_data, dict):
                exp_years = extracted_data.get("experience_years")
                cgpa = extracted_data.get("cgpa")
                degree = extracted_data.get("degree")
            else:
                exp_years = getattr(extracted_data, "experience_years", None)
                cgpa = getattr(extracted_data, "cgpa", None)
                degree = getattr(extracted_data, "degree", None)

        return AnonymizedResumeResponse(
            resume_id=resume_id,
            candidate_id_hash=candidate_hash,
            anonymized_text=masked_text,
            skills=skills,
            experience_years=exp_years,
            cgpa=cgpa,
            degree=degree,
            masked_fields=masked_fields,
            detected_pii_counts=pii_stats,
            is_anonymized=True,
            status="success",
        )

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception("Failed to generate anonymized resume view.")
        raise HTTPException(
            status_code=500,
            detail="Unable to generate anonymized resume view.",
        ) from exc


# ==================================================
# 9. DIRECT RESUME TEXT MASKING API - US-17
# ==================================================

@router.post(
    "/privacy/mask-text",
    response_model=DirectMaskResponse,
    status_code=status.HTTP_200_OK,
)
def mask_resume_text_directly(
    payload: DirectMaskRequest,
    current_user: UserResponse = Depends(get_current_user),
):
    """
    US-17: Utility endpoint for sanitizing and anonymizing raw resume text on demand.
    """
    try:
        masked_text, pii_stats, _ = PrivacyMaskingService.anonymize_text(
            text=payload.raw_text,
            candidate_name=payload.candidate_name,
            style=payload.mask_style or "tag",
        )

        is_safe = PrivacyMaskingService.is_properly_anonymized(masked_text)

        return DirectMaskResponse(
            original_length=len(payload.raw_text),
            masked_length=len(masked_text),
            masked_text=masked_text,
            detected_pii_counts=pii_stats,
            is_safe=is_safe,
        )

    except Exception as exc:
        logger.exception("Direct text masking failed.")
        raise HTTPException(
            status_code=500,
            detail="Unable to mask text.",
        ) from exc


# ==================================================
# 10. SECURE RESUME ERASURE API - US-17
# ==================================================

@router.delete("/{resume_id}/erase")
def erase_resume(
    resume_id: str,
    current_user: UserResponse = Depends(get_current_user),
):
    """Erase a resume owned by the authenticated student."""

    try:
        parsed_resume_id = UUID(resume_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid resume ID format.",
        )

    pending_path = None
    database_committed = False

    try:
        user_id = ResumeRepository.get_active_user_id(
            current_user.email
        )

        storage_key = ResumeRepository.get_resume_storage_key(
            parsed_resume_id,
            user_id,
        )

        if Path(storage_key).name != storage_key:
            raise HTTPException(
                status_code=400,
                detail="Invalid resume storage path.",
            )

        stored_path = STORAGE_DIR / storage_key

        if stored_path.is_file():
            pending_path = stored_path.with_name(
                stored_path.name + ".deletion_pending"
            )

            if pending_path.exists():
                raise HTTPException(
                    status_code=409,
                    detail="Resume deletion is already pending.",
                )

            stored_path.replace(pending_path)

        ResumeRepository.delete_resume_records(
            parsed_resume_id,
            user_id,
        )

        database_committed = True
        delete_file_from_storage(storage_key)

        if pending_path is not None:
            try:
                pending_path.unlink(missing_ok=True)
            except OSError:
                logger.exception(
                    "Resume database record deleted, but pending file cleanup failed."
                )
                raise HTTPException(
                    status_code=500,
                    detail="Resume record deleted, but file cleanup is pending.",
                )

        return {
            "message": "Resume erased successfully.",
            "resume_id": str(parsed_resume_id),
            "status": "success",
        }

    except UserNotFoundError:
        raise HTTPException(
            status_code=401,
            detail="User account not found or inactive.",
        )

    except RepositoryResumeNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Resume not found.",
        )

    except HTTPException:
        raise

    except Exception as exc:
        if not database_committed and pending_path is not None:
            try:
                original_path = pending_path.with_name(
                    pending_path.name.removesuffix(".deletion_pending")
                )

                if pending_path.exists():
                    pending_path.replace(original_path)

            except OSError:
                logger.exception(
                    "Could not restore resume file after failed deletion."
                )

        logger.exception("Resume erasure failed.")

        raise HTTPException(
            status_code=500,
            detail="Unable to erase resume. Please try again.",
        ) from exc


# ==================================================
# STUDENT RESUME LISTING & SPRINT 3 ANALYSIS APIS
# ==================================================

@router.get("")
def list_my_resumes(
    current_user: UserResponse = Depends(get_current_user),
):
    """List all saved resumes from PostgreSQL for the logged-in student."""
    try:
        user_id = ResumeRepository.get_active_user_id(current_user.email)
        resumes = ResumeRepository.list_resumes_by_user(user_id)
        return {
            "status": "success",
            "count": len(resumes),
            "resumes": resumes,
        }
    except UserNotFoundError:
        raise HTTPException(
            status_code=401,
            detail="User account not found or inactive.",
        )


class AnalyzeResumeRequest(BaseModel):
    raw_text: str | None = None


@router.post("/{resume_id}/analyze")
def analyze_resume_modules(
    resume_id: str,
    body: AnalyzeResumeRequest | None = Body(default=None),
    current_user: UserResponse = Depends(get_current_user),
):
    """Run Sprint 3 NLP pipeline (Modules A-D) and save results in resume_analyses."""
    try:
        parsed_resume_id = UUID(resume_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid resume ID format.",
        )

    try:
        user_id = ResumeRepository.get_active_user_id(current_user.email)
        meta = ResumeRepository.get_resume_metadata(parsed_resume_id, user_id)

        try:
            content = download_file_from_storage(meta["storage_key"])
            resume_text = extract_resume_text(content, f".{meta['file_type'].lower()}")
        except HTTPException as storage_exc:
            fallback_text = body.raw_text.strip() if body and body.raw_text else ""
            if storage_exc.status_code == 404 and fallback_text:
                resume_text = fallback_text
            else:
                raise

        payload = ResumeAnalysisPipeline().analyze_text(
            resume_text,
            meta["original_filename"],
            resume_id=str(parsed_resume_id),
        ).model_dump(mode="json")
        saved = save_resume_analysis(parsed_resume_id, user_id, payload)
        return {"status": "success", **saved}
    except HTTPException:
        raise
    except UserNotFoundError:
        raise HTTPException(
            status_code=401,
            detail="User account not found or inactive.",
        )
    except (RepositoryResumeNotFoundError, ResumeNotFoundError):
        raise HTTPException(
            status_code=404,
            detail="Resume not found.",
        )
    except Exception as exc:
        logger.exception("Failed to analyze resume.")
        raise HTTPException(
            status_code=500,
            detail="Unable to generate resume analysis. Please try again.",
        ) from exc


@router.get("/{resume_id}/analysis")
def get_resume_analysis_modules(
    resume_id: str,
    current_user: UserResponse = Depends(get_current_user),
):
    """Retrieve saved Sprint 3 analysis results for Modules A-D."""
    try:
        parsed_resume_id = UUID(resume_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid resume ID format.",
        )

    try:
        user_id = ResumeRepository.get_active_user_id(current_user.email)
        saved = get_saved_resume_analysis(parsed_resume_id, user_id)
        return {"status": "success", **saved}
    except UserNotFoundError:
        raise HTTPException(
            status_code=401,
            detail="User account not found or inactive.",
        )
    except (RepositoryResumeNotFoundError, ResumeNotFoundError, ExtractionNotFoundError):
        raise HTTPException(
            status_code=404,
            detail="Analysis not found yet. Call POST /resumes/{resume_id}/analyze first.",
        )


@router.get('/access-history')
def own_access_history(current_user: UserResponse = Depends(get_current_user)):
    from app.services.admin_records import access_history
    return {'views': access_history(current_user.email)}
