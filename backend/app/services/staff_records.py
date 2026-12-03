"""Saved student records and aggregate dashboard data (no local upload dependency)."""
from collections import Counter
from uuid import UUID

from fastapi import HTTPException
from psycopg.rows import dict_row

from app.database import get_connection
from app.repositories.resume_repository import ResumeRepository
from app.services.persistence_service import get_extraction, get_saved_resume_analysis, ExtractionNotFoundError


def require_student(student_id):
    with get_connection() as conn:
        row = conn.execute("""
            SELECT u.id, u.full_name, u.email FROM users u
            WHERE u.id=%s AND u.is_active AND EXISTS (
                SELECT 1 FROM user_roles ur JOIN roles ro ON ro.id=ur.role_id
                WHERE ur.user_id=u.id AND ro.name='student')
        """, (UUID(str(student_id)),)).fetchone()
    if row is None:
        raise HTTPException(404, "Student not found.")
    return {"id": str(row[0]), "name": row[1], "email": row[2]}


def saved_students():
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("""
                SELECT u.id, u.full_name AS name, u.email
                FROM users u WHERE u.is_active AND EXISTS (
                    SELECT 1 FROM user_roles ur JOIN roles ro ON ro.id=ur.role_id
                    WHERE ur.user_id=u.id AND ro.name='student')
                ORDER BY lower(u.full_name), u.email
            """)
            students = cur.fetchall()
    for student in students:
        student["id"] = str(student["id"])
        resumes = ResumeRepository.list_resumes_by_user(student["id"])
        student["resumes"] = resumes
        student["resume_count"] = len(resumes)
        student["latest"] = next((r for r in resumes if r["status"] == "processed"), None)
        student["score"] = student["latest"]["overall_score"] if student["latest"] else None
        student["review"] = None
        if student["latest"]:
            from app.services.officer_review_service import get_counselor_review_history
            reviews = get_counselor_review_history(student["id"], student["latest"]["id"])
            if reviews:
                student["review"] = {"decision": reviews[0]["status"]}
    return students


def saved_dashboard():
    students = saved_students()
    skills, improvements = Counter(), Counter()
    scores = []
    for student in students:
        latest = student["latest"]
        if not latest:
            continue
        if student["score"] is not None:
            scores.append(student["score"])
        try:
            extraction = get_extraction(latest["id"], student["id"])
            skills.update(set(extraction["skills"]))
            analysis = get_saved_resume_analysis(latest["id"], student["id"])
            improvements.update(set(issue["title"] for issue in analysis["modules"]["improvement_areas"].get("issues", [])))
        except ExtractionNotFoundError:
            pass
    return {
        "metrics": {
            "total_students": len(students),
            "students_with_resumes": sum(s["resume_count"] > 0 for s in students),
            "total_resumes": sum(s["resume_count"] for s in students),
            "average_score": round(sum(scores) / len(scores), 1) if scores else None,
        },
        "common_skills": skills.most_common(10),
        "improvement_areas": improvements.most_common(10),
    }


def saved_student_resume(student_id, resume_id, staff_email):
    student = require_student(student_id)
    # Verify the requested resume belongs to this student before reading results.
    ResumeRepository.get_resume_metadata(resume_id, student_id)
    extraction = get_extraction(resume_id, student_id)
    try:
        analysis = get_saved_resume_analysis(resume_id, student_id)
    except ExtractionNotFoundError:
        analysis = None
    resume = next(r for r in ResumeRepository.list_resumes_by_user(student_id) if r["id"] == str(resume_id))
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO staff_resume_access_log(staff_user_id, student_user_id, resume_id, access_type)
            SELECT id, %s, %s, 'view_analysis' FROM users WHERE email=%s AND is_active
        """, (UUID(str(student_id)), UUID(str(resume_id)), staff_email))
    return {"student": student, "resume": resume, "extraction": extraction, "analysis": analysis}
