
"""Repository for opportunity and student-resume database lookups."""

from uuid import UUID

from app.database import get_connection


class OpportunityRepository:

    @staticmethod
    def get_student_latest_resume(user_email):
        """Return the student's latest resume and user ID."""
        with get_connection() as conn:
            user = conn.execute(
                """
                SELECT id
                FROM users
                WHERE email = %s
                  AND is_active = TRUE
                """,
                (user_email,),
            ).fetchone()

            if user is None:
                return None

            resume = conn.execute(
                """
                SELECT id
                FROM resumes
                WHERE user_id = %s
                ORDER BY uploaded_at DESC
                LIMIT 1
                """,
                (user[0],),
            ).fetchone()

        if resume is None:
            return None

        return {
            "resume_id": UUID(str(resume[0])),
            "user_id": UUID(str(user[0])),
        }

    @staticmethod
    def get_student_resume_context(user_email):
        """Return the latest resume and its owner ID."""
        return OpportunityRepository.get_student_latest_resume(
            user_email
        )

    @staticmethod
    def get_active_opportunities():
        """Return active, non-expired opportunities with their skills."""
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    jo.id,
                    jo.title,
                    jo.company,
                    jo.type,
                    jo.description_text,
                    jo.location,
                    jo.experience_level,
                    jo.posted_at,
                    jo.expires_at,

                    COALESCE(
                        ARRAY_AGG(s.name::TEXT)
                        FILTER (
                            WHERE jds.importance = 'required'
                        ),
                        ARRAY[]::TEXT[]
                    ) AS required_skills,

                    COALESCE(
                        ARRAY_AGG(s.name::TEXT)
                        FILTER (
                            WHERE jds.importance = 'preferred'
                        ),
                        ARRAY[]::TEXT[]
                    ) AS preferred_skills

                FROM job_opportunities jo

                LEFT JOIN job_description_skills jds
                    ON jo.id = jds.job_id

                LEFT JOIN skills s
                    ON jds.skill_id = s.id

                WHERE jo.is_active = TRUE
                  AND (
                      jo.expires_at IS NULL
                      OR jo.expires_at > NOW()
                  )

                GROUP BY jo.id

                ORDER BY jo.posted_at DESC
                """
            ).fetchall()

        opportunities = []

        for row in rows:
            opportunities.append({
                "id": UUID(str(row[0])),
                "title": row[1],
                "company": row[2],
                "type": row[3],
                "description_text": row[4],
                "location": row[5],
                "experience_level": row[6],
                "posted_at": row[7],
                "expires_at": row[8],
                "required_skills": list(row[9] or []),
                "preferred_skills": list(row[10] or []),
            })

        return opportunities

    @staticmethod
    def get_opportunity_by_id(opportunity_id):
        """Return one active opportunity by its ID."""
        opportunity_id = UUID(str(opportunity_id))

        with get_connection() as conn:
            row = conn.execute(
                """
                SELECT
                    jo.id,
                    jo.title,
                    jo.company,
                    jo.type,
                    jo.description_text,
                    jo.location,
                    jo.experience_level,
                    jo.posted_at,
                    jo.expires_at,

                    COALESCE(
                        ARRAY_AGG(s.name::TEXT)
                        FILTER (
                            WHERE jds.importance = 'required'
                        ),
                        ARRAY[]::TEXT[]
                    ) AS required_skills,

                    COALESCE(
                        ARRAY_AGG(s.name::TEXT)
                        FILTER (
                            WHERE jds.importance = 'preferred'
                        ),
                        ARRAY[]::TEXT[]
                    ) AS preferred_skills

                FROM job_opportunities jo

                LEFT JOIN job_description_skills jds
                    ON jo.id = jds.job_id

                LEFT JOIN skills s
                    ON jds.skill_id = s.id

                WHERE jo.id = %s
                  AND jo.is_active = TRUE
                  AND (
                      jo.expires_at IS NULL
                      OR jo.expires_at > NOW()
                  )

                GROUP BY jo.id
                """,
                (opportunity_id,),
            ).fetchone()

        if row is None:
            return None

        return {
            "id": UUID(str(row[0])),
            "title": row[1],
            "company": row[2],
            "type": row[3],
            "description_text": row[4],
            "location": row[5],
            "experience_level": row[6],
            "posted_at": row[7],
            "expires_at": row[8],
            "required_skills": list(row[9] or []),
            "preferred_skills": list(row[10] or []),
        }
