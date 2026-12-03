
"""PostgreSQL persistence for shared jobs, match results and improvement logs."""

from uuid import UUID

from psycopg.types.json import Jsonb

from app.database import get_connection


class ResourceNotFoundError(Exception):
    pass


def _uuid(value):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Invalid UUID") from exc


def _normalize_skill(value):
    if isinstance(value, dict):
        value = value.get("name") or value.get("skill") or value.get("title") or ""

    return " ".join(str(value).split()).strip()


def _get_skill_ids(cur, skill_names):
    """Find existing skill IDs by skill name."""
    names = list(dict.fromkeys(
        _normalize_skill(name) for name in skill_names if _normalize_skill(name)
    ))

    if not names:
        return {}

    cur.execute(
        """
        SELECT id, name
        FROM skills
        WHERE LOWER(name) = ANY(%s)
        """,
        ([name.casefold() for name in names],),
    )

    return {name.casefold(): skill_id for skill_id, name in cur.fetchall()}


def save_job_description(user_id, data):
    """Create a shared job opportunity."""
    title = str(data.get("title", "")).strip()
    description = str(data.get("description", "")).strip()

    if not title or not description:
        raise ValueError("title and description are required")

    required = data.get("required_skills", [])
    optional = data.get("optional_skills", [])

    if not isinstance(required, list) or not isinstance(optional, list):
        raise ValueError("Skills must be lists")

    with get_connection() as conn:
        with conn.cursor() as cur:
            all_skills = list(dict.fromkeys(required + optional))
            skill_ids = _get_skill_ids(cur, all_skills)

            missing = [
                _normalize_skill(skill)
                for skill in all_skills
                if _normalize_skill(skill).casefold() not in skill_ids
            ]

            if missing:
                raise ValueError(
                    "These skills do not exist in the skills table: "
                    + ", ".join(missing)
                )

            cur.execute(
                """
                INSERT INTO job_opportunities
                    (title, company, description_text)
                VALUES (%s, %s, %s)
                RETURNING id, title, company, description_text, posted_at
                """,
                (title, data.get("company"), description),
            )

            job = cur.fetchone()
            job_id = job[0]

            for skill in required:
                skill_id = skill_ids[_normalize_skill(skill).casefold()]

                cur.execute(
                    """
                    INSERT INTO job_description_skills
                        (job_id, skill_id, importance)
                    VALUES (%s, %s, 'required')
                    ON CONFLICT (job_id, skill_id) DO NOTHING
                    """,
                    (job_id, skill_id),
                )

            for skill in optional:
                skill_id = skill_ids[_normalize_skill(skill).casefold()]

                cur.execute(
                    """
                    INSERT INTO job_description_skills
                        (job_id, skill_id, importance)
                    VALUES (%s, %s, 'preferred')
                    ON CONFLICT (job_id, skill_id)
                    DO UPDATE SET importance = 'preferred'
                    """,
                    (job_id, skill_id),
                )

    return {
        "id": str(job[0]),
        "title": job[1],
        "company": job[2],
        "description": job[3],
        "required_skills": required,
        "optional_skills": optional,
        "created_at": job[4],
    }


def _job_row(row):
    return {
        "id": str(row[0]),
        "title": row[1],
        "company": row[2],
        "description": row[3],
        "required_skills": row[4],
        "optional_skills": row[5],
        "created_at": row[6],
    }


def get_job_description(job_id, user_id):
    """Get a shared job opportunity by ID."""
    job_id = _uuid(job_id)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    j.id,
                    j.title,
                    j.company,
                    j.description_text,
                    COALESCE(
                        ARRAY_AGG(s.name ORDER BY s.name)
                        FILTER (WHERE jds.importance = 'required'),
                        ARRAY[]::VARCHAR[]
                    ),
                    COALESCE(
                        ARRAY_AGG(s.name ORDER BY s.name)
                        FILTER (WHERE jds.importance = 'preferred'),
                        ARRAY[]::VARCHAR[]
                    ),
                    j.posted_at
                FROM job_opportunities j
                LEFT JOIN job_description_skills jds ON jds.job_id = j.id
                LEFT JOIN skills s ON s.id = jds.skill_id
                WHERE j.id = %s AND j.is_active = TRUE
                GROUP BY j.id
                """,
                (job_id,),
            )

            row = cur.fetchone()

    if row is None:
        raise ResourceNotFoundError("Job opportunity not found")

    return _job_row(row)


def get_all_job_descriptions(user_id):
    """List all active shared job opportunities."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    j.id,
                    j.title,
                    j.company,
                    j.description_text,
                    COALESCE(
                        ARRAY_AGG(s.name ORDER BY s.name)
                        FILTER (WHERE jds.importance = 'required'),
                        ARRAY[]::VARCHAR[]
                    ),
                    COALESCE(
                        ARRAY_AGG(s.name ORDER BY s.name)
                        FILTER (WHERE jds.importance = 'preferred'),
                        ARRAY[]::VARCHAR[]
                    ),
                    j.posted_at
                FROM job_opportunities j
                LEFT JOIN job_description_skills jds ON jds.job_id = j.id
                LEFT JOIN skills s ON s.id = jds.skill_id
                WHERE j.is_active = TRUE
                GROUP BY j.id
                ORDER BY j.posted_at DESC
                """
            )

            rows = cur.fetchall()

    return [_job_row(row) for row in rows]


def save_match_result(resume_id, job_id, user_id, result):
    """Save a resume comparison and its individual skill matches."""
    resume_id = _uuid(resume_id)
    job_id = _uuid(job_id)
    user_id = _uuid(user_id)

    matched = result.get("matched_skills", [])
    missing = result.get("missing_skills", [])
    preferred = result.get("optional_skills_found", [])

    all_result_skills = list(dict.fromkeys(matched + missing + preferred))

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id
                FROM resumes
                WHERE id = %s AND user_id = %s
                """,
                (resume_id, user_id),
            )

            if cur.fetchone() is None:
                raise ResourceNotFoundError("Resume not found for this user")

            cur.execute(
                """
                SELECT id
                FROM job_opportunities
                WHERE id = %s AND is_active = TRUE
                """,
                (job_id,),
            )

            if cur.fetchone() is None:
                raise ResourceNotFoundError("Job opportunity not found")

            skill_ids = _get_skill_ids(cur, all_result_skills)

            missing_records = [
                skill for skill in all_result_skills
                if _normalize_skill(skill).casefold() not in skill_ids
            ]

            if missing_records:
                raise ValueError(
                    "Matched skills are missing from the skills table: "
                    + ", ".join(map(str, missing_records))
                )

            cur.execute(
                """
                INSERT INTO resume_jd_comparisons
                    (resume_id, job_id, overall_match_score,
                     required_skills_match_score, status, completed_at)
                VALUES (%s, %s, %s, %s, 'completed', NOW())
                RETURNING id, overall_match_score, compared_at
                """,
                (
                    resume_id,
                    job_id,
                    result.get("match_percentage"),
                    result.get("match_percentage"),
                ),
            )

            comparison = cur.fetchone()
            comparison_id = comparison[0]

            cur.execute(
                """
                SELECT skill_id, importance
                FROM job_description_skills
                WHERE job_id = %s
                """,
                (job_id,),
            )

            job_skills = {
                str(skill_id): importance
                for skill_id, importance in cur.fetchall()
            }

            for skill in all_result_skills:
                skill_id = skill_ids[_normalize_skill(skill).casefold()]
                importance = job_skills.get(str(skill_id))

                if importance is None:
                    continue

                is_matched = (
                    skill in matched or skill in preferred
                )

                cur.execute(
                    """
                    INSERT INTO jd_skill_matches
                        (comparison_id, skill_id, is_matched, importance)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (comparison_id, skill_id) DO NOTHING
                    """,
                    (comparison_id, skill_id, is_matched, importance),
                )

    return {
        "id": str(comparison[0]),
        "match_percentage": float(comparison[1]),
        "matched_skills": matched,
        "missing_skills": missing,
        "optional_skills_found": preferred,
        "created_at": comparison[2],
    }


def get_match_results(resume_id, user_id):
    """Get all saved comparisons for a user's resume."""
    resume_id = _uuid(resume_id)
    user_id = _uuid(user_id)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.id, c.job_id, c.overall_match_score, c.compared_at
                FROM resume_jd_comparisons c
                JOIN resumes r ON r.id = c.resume_id
                WHERE c.resume_id = %s AND r.user_id = %s
                ORDER BY c.compared_at DESC
                """,
                (resume_id, user_id),
            )

            comparisons = cur.fetchall()
            results = []

            for comparison in comparisons:
                comparison_id = comparison[0]

                cur.execute(
                    """
                    SELECT s.name, jm.is_matched, jm.importance
                    FROM jd_skill_matches jm
                    JOIN skills s ON s.id = jm.skill_id
                    WHERE jm.comparison_id = %s
                    ORDER BY s.name
                    """,
                    (comparison_id,),
                )

                skill_rows = cur.fetchall()

                matched = [
                    name for name, is_matched, importance in skill_rows
                    if is_matched and importance == "required"
                ]

                missing = [
                    name for name, is_matched, importance in skill_rows
                    if not is_matched and importance == "required"
                ]

                preferred = [
                    name for name, is_matched, importance in skill_rows
                    if is_matched and importance == "preferred"
                ]

                results.append({
                    "id": str(comparison[0]),
                    "job_description_id": str(comparison[1]),
                    "match_percentage": (
                        float(comparison[2])
                        if comparison[2] is not None else None
                    ),
                    "matched_skills": matched,
                    "missing_skills": missing,
                    "optional_skills_found": preferred,
                    "created_at": comparison[3],
                })

    return results


# These functions are retained for the later improvement-log migration.


def save_improvement_log(resume_id, user_id, score_result, suggestions=None):
    sql = """INSERT INTO resume_improvement_logs
      (resume_id,user_id,overall_score,issues,suggestions)
      SELECT r.id,%s,%s,%s,%s FROM resumes r
      WHERE r.id=%s AND r.user_id=%s RETURNING id,created_at"""

    warnings = score_result.get("warnings", [])
    suggestions = suggestions if suggestions is not None else []

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (
                    _uuid(user_id),
                    score_result.get("overall_score"),
                    Jsonb(warnings),
                    Jsonb(suggestions),
                    _uuid(resume_id),
                    _uuid(user_id),
                ),
            )
            row = cur.fetchone()

    if row is None:
        raise ResourceNotFoundError("Resume not found for this user")

    return {"id": str(row[0]), "created_at": row[1]}


def get_improvement_logs(resume_id, user_id):
    sql = """SELECT l.id,l.overall_score,l.issues,l.suggestions,l.created_at
             FROM resume_improvement_logs l JOIN resumes r ON r.id=l.resume_id
             WHERE l.resume_id=%s AND l.user_id=%s AND r.user_id=%s
             ORDER BY l.created_at DESC"""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (_uuid(resume_id), _uuid(user_id), _uuid(user_id)),
            )
            rows = cur.fetchall()

    return [
        {
            "id": str(row[0]),
            "overall_score": float(row[1]) if row[1] is not None else None,
            "issues": row[2],
            "suggestions": row[3],
            "created_at": row[4],
        }
        for row in rows
    ]
