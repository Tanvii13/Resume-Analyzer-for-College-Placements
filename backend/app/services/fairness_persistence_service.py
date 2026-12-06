"""Sprint 6 - Member 3
Persistence service for officer decisions and fairness review flags.
"""

from uuid import UUID

from app.database import get_connection


ALLOWED_DECISIONS = {
    "PENDING_OFFICER_REVIEW",
    "SHORTLISTED_BY_OFFICER",
    "REJECTED_BY_OFFICER",
    "REFERRED_FOR_MANUAL_EVALUATION",
}

DECISIONS_REQUIRING_RATIONALE = {
    "SHORTLISTED_BY_OFFICER",
    "REJECTED_BY_OFFICER",
    "REFERRED_FOR_MANUAL_EVALUATION",
}

DECISION_MAPPING = {
    "SHORTLISTED_BY_OFFICER": "ready",
    "REJECTED_BY_OFFICER": "not_ready",
    "REFERRED_FOR_MANUAL_EVALUATION": "needs_review",
}


def save_placement_decision(
    resume_id,
    officer_email,
    officer_decision,
    decision_rationale=None,
    automated_score=None,
):
    """Save a human placement decision and governance audit event."""

    resume_id = UUID(str(resume_id))
    decision = str(officer_decision).strip().upper()

    if decision not in ALLOWED_DECISIONS:
        raise ValueError("Unsupported officer decision.")

    if decision in DECISIONS_REQUIRING_RATIONALE:
        if (
            not isinstance(decision_rationale, str)
            or len(decision_rationale.strip()) < 15
        ):
            raise ValueError(
                "A decision rationale of at least 15 characters is required."
            )

    if automated_score is not None:
        automated_score = float(automated_score)

        if not 0 <= automated_score <= 100:
            raise ValueError(
                "Automated score must be between 0 and 100."
            )

    with get_connection() as conn:
        with conn.transaction():
            officer = conn.execute(
                """
                SELECT id
                FROM users
                WHERE LOWER(email) = LOWER(%s)
                  AND is_active = TRUE
                """,
                (officer_email,),
            ).fetchone()

            if officer is None:
                raise ValueError("Officer account was not found.")

            officer_id = officer[0]

            resume = conn.execute(
                """
                SELECT user_id
                FROM resumes
                WHERE id = %s
                """,
                (resume_id,),
            ).fetchone()

            if resume is None:
                raise ValueError("Resume was not found.")

            student_id = resume[0]

            if automated_score is not None:
                conn.execute(
                    """
                    INSERT INTO candidate_governance_state (
                        candidate_user_id,
                        latest_advisory_score
                    )
                    VALUES (%s, %s)
                    ON CONFLICT (candidate_user_id)
                    DO UPDATE SET
                        latest_advisory_score = EXCLUDED.latest_advisory_score,
                        updated_at = NOW()
                    """,
                    (student_id, automated_score),
                )

                conn.execute(
                    """
                    INSERT INTO candidate_governance_audit (
                        candidate_user_id,
                        event_type,
                        advisory_score
                    )
                    VALUES (%s, 'advisory_score', %s)
                    """,
                    (student_id, automated_score),
                )

            if decision == "PENDING_OFFICER_REVIEW":
                return {
                    "resume_id": str(resume_id),
                    "student_user_id": str(student_id),
                    "officer_id": str(officer_id),
                    "officer_decision": decision,
                    "automated_score": automated_score,
                    "message": (
                        "Candidate remains pending officer review."
                    ),
                }

            database_decision = DECISION_MAPPING[decision]

            analysis = conn.execute(
                """
                SELECT id
                FROM resume_analyses
                WHERE resume_id = %s
                ORDER BY started_at DESC
                LIMIT 1
                """,
                (resume_id,),
            ).fetchone()

            analysis_id = analysis[0] if analysis else None

            previous = conn.execute(
                """
                SELECT current_state
                FROM candidate_governance_state
                WHERE candidate_user_id = %s
                FOR UPDATE
                """,
                (student_id,),
            ).fetchone()

            previous_state = (
                previous[0] if previous else "PENDING_OFFICER_REVIEW"
            )

            row = conn.execute(
                """
                INSERT INTO placement_decisions (
                    student_user_id,
                    resume_id,
                    analysis_id,
                    decided_by,
                    decision,
                    decision_notes
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, decided_at
                """,
                (
                    student_id,
                    resume_id,
                    analysis_id,
                    officer_id,
                    database_decision,
                    decision_rationale,
                ),
            ).fetchone()

            conn.execute(
                """
                INSERT INTO candidate_governance_state (
                    candidate_user_id,
                    current_state
                )
                VALUES (%s, %s)
                ON CONFLICT (candidate_user_id)
                DO UPDATE SET
                    current_state = EXCLUDED.current_state,
                    updated_at = NOW()
                """,
                (student_id, decision),
            )

            conn.execute(
                """
                INSERT INTO candidate_governance_audit (
                    candidate_user_id,
                    actor_user_id,
                    event_type,
                    previous_state,
                    new_state,
                    rationale,
                    is_human_override
                )
                VALUES (%s, %s, 'human_decision', %s, %s, %s, FALSE)
                """,
                (
                    student_id,
                    officer_id,
                    previous_state,
                    decision,
                    decision_rationale,
                ),
            )

    return {
        "id": str(row[0]),
        "resume_id": str(resume_id),
        "student_user_id": str(student_id),
        "officer_id": str(officer_id),
        "officer_decision": decision,
        "database_decision": database_decision,
        "decision_rationale": decision_rationale,
        "automated_score": automated_score,
        "decision_timestamp": row[1],
    }


def save_fairness_audit(
    flagged_by,
    concern_type,
    description,
    analysis_id=None,
    comparison_id=None,
):
    """Save a fairness concern for institutional review."""

    flagged_by = UUID(str(flagged_by))

    if analysis_id is None and comparison_id is None:
        raise ValueError(
            "An analysis_id or comparison_id is required."
        )

    if analysis_id is not None:
        analysis_id = UUID(str(analysis_id))

    if comparison_id is not None:
        comparison_id = UUID(str(comparison_id))

    allowed_concerns = {
        "score_anomaly",
        "skill_bias",
        "matching_inconsistency",
        "other",
    }

    concern_type = str(concern_type).strip().lower()

    if concern_type not in allowed_concerns:
        raise ValueError("Unsupported fairness concern type.")

    if not isinstance(description, str) or not description.strip():
        raise ValueError("A fairness concern description is required.")

    with get_connection() as conn:
        row = conn.execute(
            """
            INSERT INTO fairness_review_flags (
                analysis_id,
                comparison_id,
                flagged_by,
                concern_type,
                description
            )
            VALUES (%s, %s, %s, %s, %s)
            RETURNING
                id,
                analysis_id,
                comparison_id,
                flagged_by,
                concern_type,
                description,
                status,
                flagged_at
            """,
            (
                analysis_id,
                comparison_id,
                flagged_by,
                concern_type,
                description.strip(),
            ),
        ).fetchone()

    return {
        "id": str(row[0]),
        "analysis_id": str(row[1]) if row[1] else None,
        "comparison_id": str(row[2]) if row[2] else None,
        "flagged_by": str(row[3]),
        "concern_type": row[4],
        "description": row[5],
        "status": row[6],
        "flagged_at": row[7],
    }


def get_fairness_audit_logs(
    limit=100,
    offset=0,
    bias_only=False,
):
    """Retrieve fairness flags.

    Every record is a fairness concern. Therefore bias_only is retained
    for API compatibility and does not filter records.
    """

    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500.")

    if offset < 0:
        raise ValueError("offset cannot be negative.")

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                id,
                analysis_id,
                comparison_id,
                flagged_by,
                concern_type,
                description,
                status,
                reviewed_by,
                reviewed_at,
                flagged_at,
                resolution
            FROM fairness_review_flags
            ORDER BY flagged_at DESC
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()

    return [
        {
            "id": str(row[0]),
            "analysis_id": str(row[1]) if row[1] else None,
            "comparison_id": str(row[2]) if row[2] else None,
            "flagged_by": str(row[3]),
            "concern_type": row[4],
            "description": row[5],
            "status": row[6],
            "reviewed_by": str(row[7]) if row[7] else None,
            "reviewed_at": row[8],
            "flagged_at": row[9],
            "resolution": row[10],
        }
        for row in rows
    ]


def get_decision_metrics():
    """Calculate institutional human-decision metrics."""

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*),
                COUNT(*) FILTER (WHERE new_state = 'SHORTLISTED_BY_OFFICER'),
                COUNT(*) FILTER (WHERE new_state = 'REJECTED_BY_OFFICER'),
                COUNT(*) FILTER (WHERE new_state = 'REFERRED_FOR_MANUAL_EVALUATION')
            FROM candidate_governance_audit WHERE event_type='human_decision'
            """
        ).fetchone()

        override_row = conn.execute(
            """
            SELECT COUNT(*)
            FROM candidate_governance_audit
            WHERE event_type = 'human_decision'
              AND is_human_override = TRUE
            """
        ).fetchone()

    total = row[0] or 0
    overrides = override_row[0] or 0

    return {
        "total_decisions": total,
        "shortlisted": row[1] or 0,
        "rejected": row[2] or 0,
        "referred_for_manual_evaluation": row[3] or 0,
        "potential_overrides": overrides,
        "potential_override_rate_percent": round(
            overrides * 100 / total,
            2,
        ) if total else 0.0,
        "note": (
            "Override count represents human decisions marked as "
            "overrides in the governance audit."
        ),
    }
