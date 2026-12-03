
from collections import Counter
from uuid import UUID

from psycopg.types.json import Jsonb

from app.database import get_connection


def calculate_placement_metrics():
    """
    Calculate overall placement metrics using the Sprint 1-6 schema.

    Batch and department metrics are not calculated because the
    current users table does not contain batch_year or department.
    """

    with get_connection() as conn:
        with conn.cursor() as cur:

            # Latest completed readiness analysis for each student.
            cur.execute(
                """
                WITH latest_scores AS (
                    SELECT DISTINCT ON (r.user_id)
                        r.user_id,
                        a.placement_readiness_score
                    FROM resumes r
                    JOIN resume_analyses a
                        ON a.resume_id = r.id
                    JOIN user_roles ur
                        ON ur.user_id = r.user_id
                    JOIN roles ro
                        ON ro.id = ur.role_id
                    WHERE ro.name = 'student'
                      AND a.status = 'completed'
                      AND a.placement_readiness_score IS NOT NULL
                    ORDER BY
                        r.user_id,
                        a.started_at DESC
                )
                SELECT
                    COUNT(DISTINCT user_id),
                    ROUND(AVG(placement_readiness_score), 2)
                FROM latest_scores
                """
            )

            score_row = cur.fetchone()

            total_students = score_row[0] or 0
            average_readiness_score = float(score_row[1] or 0)

            # Latest completed comparison for each student and job.
            # Count missing skills from the per-skill comparison records.
            cur.execute(
                """
                WITH latest_matches AS (
                    SELECT DISTINCT ON (r.user_id, c.job_id)
                        r.user_id,
                        c.id AS comparison_id
                    FROM resume_jd_comparisons c
                    JOIN resumes r
                        ON r.id = c.resume_id
                    JOIN user_roles ur
                        ON ur.user_id = r.user_id
                    JOIN roles ro
                        ON ro.id = ur.role_id
                    WHERE ro.name = 'student'
                      AND c.status = 'completed'
                    ORDER BY
                        r.user_id,
                        c.job_id,
                        c.compared_at DESC
                )
                SELECT s.name
                FROM latest_matches lm
                JOIN jd_skill_matches jsm
                    ON jsm.comparison_id = lm.comparison_id
                JOIN skills s
                    ON s.id = jsm.skill_id
                WHERE jsm.is_matched = FALSE
                """
            )

            missing_rows = cur.fetchall()

    skill_counts = Counter()

    for row in missing_rows:
        skill = row[0]

        if isinstance(skill, str) and skill.strip():
            skill_counts[skill.strip()] += 1

    top_missing_skills = [
        {
            "skill": skill,
            "count": count,
        }
        for skill, count in skill_counts.most_common(5)
    ]

    return {
        "total_students_analyzed": total_students,
        "average_readiness_score": average_readiness_score,
        "top_missing_skills": top_missing_skills,
        "scope": "all_students",
        "privacy_note": (
            "This report contains aggregated placement information "
            "and does not expose individual student resumes."
        ),
    }


def save_placement_report(
    generated_by,
    metrics,
    report_type="overall_summary",
    title="Overall Placement Summary",
    filter_parameters=None,
):
    """
    Save aggregated dashboard metrics in Sprint 5 placement_reports.

    generated_by must be the UUID of the authenticated placement
    officer generating the report.
    """

    allowed_report_types = {
        "overall_summary",
        "skills_gap",
        "readiness_distribution",
        "job_match_summary",
    }

    if report_type not in allowed_report_types:
        raise ValueError("Invalid placement report type")

    try:
        generated_by = UUID(str(generated_by))
    except (ValueError, TypeError, AttributeError):
        raise ValueError("generated_by must be a valid user UUID")

    if not isinstance(title, str) or not title.strip():
        raise ValueError("Report title cannot be empty")

    if not isinstance(metrics, dict):
        raise ValueError("metrics must be a dictionary")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO placement_reports (
                    generated_by,
                    report_type,
                    title,
                    filter_parameters,
                    report_data
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, generated_at
                """,
                (
                    generated_by,
                    report_type,
                    title.strip(),
                    Jsonb(filter_parameters or {}),
                    Jsonb(metrics),
                ),
            )

            saved_report = cur.fetchone()

    return {
        "message": "Placement report saved successfully",
        "report_id": str(saved_report[0]),
        "generated_at": saved_report[1],
    }


def calculate_batch_metrics(batch_year):
    """
    Batch-specific reporting is not supported by the current migrations.

    Sprint 1 users table does not contain batch_year or department.
    A future migration must add the required cohort information.
    """

    if not isinstance(batch_year, int) or isinstance(batch_year, bool):
        raise ValueError("batch_year must be an integer")

    raise NotImplementedError(
        "Batch-wise statistics cannot be calculated yet. "
        "The users table needs a batch_year column. "
        "Department-wise statistics also require a department column."
    )


def save_batch_statistics(batch_year, metrics):
    """
    Kept to provide a clear error for old callers.

    Use save_placement_report() for reports supported by the
    current database schema.
    """

    raise NotImplementedError(
        "placement_statistics does not exist in the supplied migrations. "
        "Use save_placement_report() to store data in placement_reports."
    )
