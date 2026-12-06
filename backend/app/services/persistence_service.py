
import json
from uuid import UUID

from app.database import get_connection


class ResumeNotFoundError(Exception):
    """Resume does not exist or does not belong to the user."""


class ExtractionNotFoundError(Exception):
    """No saved extraction exists for this resume."""


REQUIRED_FIELDS = ("skills", "education", "projects", "experience")


def _validate_extracted_data(extracted_data):
    """Validate extracted resume data before saving."""

    if not isinstance(extracted_data, dict):
        raise ValueError("Extracted data must be a dictionary.")

    for field in REQUIRED_FIELDS:
        if field not in extracted_data:
            raise ValueError(f"Missing field: {field}")

        if not isinstance(extracted_data[field], list):
            raise ValueError(f"{field} must be a list.")

    for skill in extracted_data["skills"]:
        if not isinstance(skill, str) or not skill.strip():
            raise ValueError("Every skill must be a non-empty string.")


def save_extraction(resume_id, user_id, extracted_data):
    """
    Save extracted resume information using the project database schema.
    Preserve manually added skills and replace previous extracted skills.
    """

    _validate_extracted_data(extracted_data)

    resume_id = UUID(str(resume_id))
    user_id = UUID(str(user_id))

    # Remove duplicate skills while preserving their original order.
    unique_skills = list(
        dict.fromkeys(
            skill.strip()
            for skill in extracted_data["skills"]
        )
    )

    with get_connection() as connection:
        with connection.transaction():

            # Verify that the resume belongs to the current user.
            resume = connection.execute(
                """
                SELECT id
                FROM resumes
                WHERE id = %s AND user_id = %s
                FOR UPDATE
                """,
                (resume_id, user_id),
            ).fetchone()

            if resume is None:
                raise ResumeNotFoundError(
                    "Resume not found or access denied."
                )

            # Save education, projects, and experience sections.
            for section_name in ("education", "projects", "experience"):
                section_content = json.dumps(
                    extracted_data[section_name],
                    ensure_ascii=False,
                )

                connection.execute(
                    """
                    INSERT INTO resume_sections (
                        resume_id,
                        section_name,
                        content
                    )
                    VALUES (%s, %s, %s)
                    ON CONFLICT (resume_id, section_name)
                    DO UPDATE SET
                        content = EXCLUDED.content
                    """,
                    (resume_id, section_name, section_content),
                )

            if isinstance(extracted_data.get("contact"), dict):
                connection.execute(
                    """
                    INSERT INTO resume_sections (
                        resume_id,
                        section_name,
                        content
                    )
                    VALUES (%s, 'contact', %s)
                    ON CONFLICT (resume_id, section_name)
                    DO UPDATE SET
                        content = EXCLUDED.content
                    """,
                    (
                        resume_id,
                        json.dumps(extracted_data["contact"], ensure_ascii=False),
                    ),
                )

            if "word_count" in extracted_data or "pages" in extracted_data:
                meta_payload = {
                    "word_count": extracted_data.get("word_count"),
                    "pages": extracted_data.get("pages"),
                }
                connection.execute(
                    """
                    INSERT INTO resume_sections (
                        resume_id,
                        section_name,
                        content
                    )
                    VALUES (%s, 'metadata', %s)
                    ON CONFLICT (resume_id, section_name)
                    DO UPDATE SET
                        content = EXCLUDED.content
                    """,
                    (resume_id, json.dumps(meta_payload, ensure_ascii=False)),
                )

            # Delete previous extracted skills.
            # Manually added skills remain untouched.
            connection.execute(
                """
                DELETE FROM resume_skills
                WHERE resume_id = %s
                  AND source = 'extracted'
                """,
                (resume_id,),
            )

            # Save unique skills and link them to the resume in batched queries.
            if unique_skills:
                connection.execute(
                    """
                    INSERT INTO skills (name)
                    SELECT unnest(%s::text[])
                    ON CONFLICT (name) DO NOTHING
                    """,
                    (unique_skills,),
                )

                # Do not overwrite an existing manual skill link.
                connection.execute(
                    """
                    INSERT INTO resume_skills (
                        resume_id,
                        skill_id,
                        source,
                        confidence
                    )
                    SELECT %s, id, 'extracted', NULL
                    FROM skills
                    WHERE name = ANY(%s)
                    ON CONFLICT (resume_id, skill_id)
                    DO NOTHING
                    """,
                    (resume_id, unique_skills),
                )

            # Mark the resume as successfully processed.
            connection.execute(
                """
                UPDATE resumes
                SET status = 'processed',
                    error_message = NULL,
                    processed_at = NOW()
                WHERE id = %s AND user_id = %s
                """,
                (resume_id, user_id),
            )

    return {
        "resume_id": str(resume_id),
        "message": "Extraction saved successfully",
    }


def get_extraction(resume_id, user_id):
    """Retrieve saved extraction data for the resume owner."""

    resume_id = UUID(str(resume_id))
    user_id = UUID(str(user_id))

    with get_connection() as connection:

        # Verify resume ownership.
        resume = connection.execute(
            """
            SELECT id
            FROM resumes
            WHERE id = %s AND user_id = %s
            """,
            (resume_id, user_id),
        ).fetchone()

        if resume is None:
            raise ResumeNotFoundError(
                "Resume not found or access denied."
            )

        # Retrieve extracted and manually added skills.
        skills = connection.execute(
            """
            SELECT s.name
            FROM resume_skills AS rs
            JOIN skills AS s
                ON s.id = rs.skill_id
            WHERE rs.resume_id = %s
            ORDER BY s.name
            """,
            (resume_id,),
        ).fetchall()

        # Retrieve saved resume sections.
        sections = connection.execute(
            """
            SELECT section_name, content
            FROM resume_sections
            WHERE resume_id = %s
            """,
            (resume_id,),
        ).fetchall()

    section_data = {
        section_name: json.loads(content)
        for section_name, content in sections
    }

    if not skills and not section_data:
        raise ExtractionNotFoundError(
            "Saved extraction not found."
        )

    contact_data = section_data.get("contact")
    meta_data = section_data.get("metadata")
    if not isinstance(meta_data, dict):
        meta_data = {}

    return {
        "resume_id": str(resume_id),
        "skills": [row[0] for row in skills],
        "education": section_data.get("education", []),
        "projects": section_data.get("projects", []),
        "experience": section_data.get("experience", []),
        "contact": contact_data if isinstance(contact_data, dict) else None,
        "word_count": meta_data.get("word_count"),
        "pages": meta_data.get("pages"),
    }


def save_extraction_metadata(
    resume_id,
    user_id,
    *,
    contact: dict | None = None,
    word_count: int | None = None,
    pages: int | None = None,
) -> None:
    """Persist contact details and document metadata for an existing resume."""
    resume_id = UUID(str(resume_id))
    user_id = UUID(str(user_id))

    with get_connection() as connection:
        with connection.transaction():
            resume = connection.execute(
                "SELECT id FROM resumes WHERE id = %s AND user_id = %s FOR UPDATE",
                (resume_id, user_id),
            ).fetchone()
            if resume is None:
                raise ResumeNotFoundError("Resume not found or access denied.")

            if isinstance(contact, dict):
                connection.execute(
                    """
                    INSERT INTO resume_sections (resume_id, section_name, content)
                    VALUES (%s, 'contact', %s)
                    ON CONFLICT (resume_id, section_name)
                    DO UPDATE SET content = EXCLUDED.content
                    """,
                    (resume_id, json.dumps(contact, ensure_ascii=False)),
                )

            if word_count is not None or pages is not None:
                connection.execute(
                    """
                    INSERT INTO resume_sections (resume_id, section_name, content)
                    VALUES (%s, 'metadata', %s)
                    ON CONFLICT (resume_id, section_name)
                    DO UPDATE SET content = EXCLUDED.content
                    """,
                    (
                        resume_id,
                        json.dumps({"word_count": word_count, "pages": pages}, ensure_ascii=False),
                    ),
                )


def _extract_modules(analysis_payload: dict) -> dict:
    """Build standardized Modules A-D from Sprint3AnalysisResult dict."""
    return {
        "resume_scoring": {
            "overall_score": analysis_payload.get("overall_score"),
            "max_score": analysis_payload.get("max_score", 100.0),
            "score_label": analysis_payload.get("score_label"),
            "component_scores": analysis_payload.get("component_scores") or {},
            "strengths": analysis_payload.get("strengths") or [],
        },
        "formatting_analysis": analysis_payload.get("formatting_analysis") or {},
        "content_quality": analysis_payload.get("content_quality_analysis") or {},
        "improvement_areas": analysis_payload.get("improvement_areas") or {},
    }


def _clamp_score(value) -> float | None:
    if value is None:
        return None
    return round(max(0.0, min(100.0, float(value))), 2)


def save_resume_analysis(resume_id, user_id, analysis_payload: dict) -> dict:
    """Save Sprint 3 NLP Modules A-D results into resume_analyses."""
    resume_id = UUID(str(resume_id))
    user_id = UUID(str(user_id))

    modules = _extract_modules(analysis_payload)
    comp = analysis_payload.get("component_scores") or {}
    formatting = modules["formatting_analysis"]
    improvement = modules["improvement_areas"]

    overall_score = _clamp_score(analysis_payload.get("overall_score"))
    skills_score = _clamp_score((comp.get("skill_visibility") or {}).get("score"))
    projects_score = _clamp_score((comp.get("content_quality") or {}).get("score"))
    education_score = _clamp_score((comp.get("section_completeness") or {}).get("score"))
    formatting_score = _clamp_score(formatting.get("formatting_score"))

    serialized_payload = json.dumps(analysis_payload, ensure_ascii=False)
    strengths_text = json.dumps(analysis_payload.get("strengths") or [], ensure_ascii=False)
    weaknesses_text = json.dumps(improvement.get("issues") or [], ensure_ascii=False)

    with get_connection() as connection:
        with connection.transaction():
            resume = connection.execute(
                "SELECT id FROM resumes WHERE id = %s AND user_id = %s FOR UPDATE",
                (resume_id, user_id),
            ).fetchone()
            if resume is None:
                raise ResumeNotFoundError("Resume not found or access denied.")

            row = connection.execute(
                """
                INSERT INTO resume_analyses (
                    resume_id, status, overall_score, skills_score,
                    projects_score, education_score, experience_score,
                    formatting_score, placement_readiness_score,
                    strengths, weaknesses, recommendations, completed_at
                )
                VALUES (%s, 'completed', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                RETURNING id, completed_at
                """,
                (
                    resume_id, overall_score, skills_score, projects_score,
                    education_score, None, formatting_score,
                    overall_score, strengths_text, weaknesses_text, serialized_payload,
                ),
            ).fetchone()

    return {
        "analysis_id": str(row[0]),
        "resume_id": str(resume_id),
        "status": "completed",
        "overall_score": float(overall_score) if overall_score is not None else None,
        "formatting_score": float(formatting_score) if formatting_score is not None else None,
        "completed_at": row[1].isoformat() if row[1] else None,
        "modules": modules,
        "full_analysis": analysis_payload,
    }


def get_saved_resume_analysis(resume_id, user_id) -> dict:
    """Fetch the latest completed Sprint 3 Modules A-D analysis for a resume."""
    resume_id = UUID(str(resume_id))
    user_id = UUID(str(user_id))

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT ra.id, ra.status, ra.overall_score, ra.formatting_score,
                   ra.recommendations, ra.completed_at
            FROM resume_analyses AS ra
            JOIN resumes AS r ON r.id = ra.resume_id
            WHERE ra.resume_id = %s
              AND r.user_id = %s
              AND ra.status = 'completed'
            ORDER BY ra.completed_at DESC NULLS LAST, ra.started_at DESC
            LIMIT 1
            """,
            (resume_id, user_id),
        ).fetchone()

    if row is None:
        raise ExtractionNotFoundError("No completed analysis found for this resume.")

    try:
        full_payload = json.loads(row[4]) if row[4] else {}
    except (TypeError, ValueError):
        full_payload = {}

    return {
        "analysis_id": str(row[0]),
        "resume_id": str(resume_id),
        "status": row[1],
        "overall_score": float(row[2]) if row[2] is not None else None,
        "formatting_score": float(row[3]) if row[3] is not None else None,
        "completed_at": row[5].isoformat() if row[5] else None,
        "modules": _extract_modules(full_payload),
        "full_analysis": full_payload,
    }
