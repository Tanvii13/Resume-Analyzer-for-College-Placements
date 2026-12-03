-- ============================================================
-- Sprint 6 Migration: Security, Privacy & Responsible Use
-- Run AFTER sprint5_placement_staff.sql
--
-- Covers:
--   US-16: Manage Role-Based Access
--   US-17: Protect Student Resume Data
--   US-18: Keep Automated Results as Supporting Information
--   US-19: Check Scoring and Matching for Fairness
--
-- Requirements:
--   FR-15  — Role-based access management
--   NFR-03 — Personal data handled securely and only when required
--   NFR-07 — Access control enforcement
--   NFR-09 — Display only information necessary for the task
--   DR-06  — Automated results act as supporting info; decisions by humans
--   DR-07  — Access and permission changes are audited
--   DR-08  — Data handling and retention follow defined privacy rules
--   DR-09  — Scoring and matching factors reviewable for fairness
--
-- Changes in this migration:
--   ALTER TABLE:
--     1. resumes                 — add retention_expires_at (DR-08)
--     2. staff_resume_access_log — resume_id nullable + ON DELETE SET NULL
--                                  so audit rows survive resume deletion (DR-07)
--   CREATE TABLE:
--     3. role_change_log         — audit trail for role/permission changes (FR-15, DR-07)
--     4. placement_decisions     — human decisions kept separate from automated scores (DR-06)
--     5. fairness_review_flags   — fairness issues recorded for review (DR-09)
-- ============================================================

BEGIN;

-- ============================================================
-- 1. ADD retention_expires_at TO resumes
--
-- Records when this resume becomes eligible for deletion under
-- the institution's data retention policy.
-- NULL = no expiry set yet (period not started or not applicable).
--
-- Satisfies:
--   DR-08  — data retention follows defined privacy rules
--   US-17 AC-3 — data handling follows defined privacy rules
-- ============================================================

ALTER TABLE resumes
    ADD COLUMN IF NOT EXISTS retention_expires_at TIMESTAMPTZ;


-- ============================================================
-- 2. FIX staff_resume_access_log.resume_id
--    NOT NULL + ON DELETE CASCADE  →  nullable + ON DELETE SET NULL
--
-- Why: when a resume is deleted the CASCADE previously wiped all
-- audit log rows for it. An audit trail must survive the resource
-- it describes — the access event happened and institutions need
-- the evidence for governance and compliance.
--
-- After this fix:
--   - resume_id becomes NULL when the resume is deleted.
--   - staff_user_id, student_user_id, access_type, accessed_at
--     are all preserved.
--
-- Satisfies:
--   DR-07  — access is logged and evidence is retained
--   DR-08  — data handling follows defined privacy rules
--   US-17 AC-3 — data handling follows defined privacy rules
-- ============================================================

-- Step a: allow NULL
ALTER TABLE staff_resume_access_log
    ALTER COLUMN resume_id DROP NOT NULL;

-- Step b: drop existing CASCADE FK (PostgreSQL auto-name: <table>_<col>_fkey)
ALTER TABLE staff_resume_access_log
    DROP CONSTRAINT IF EXISTS staff_resume_access_log_resume_id_fkey;

-- Step c: re-add FK with ON DELETE SET NULL
ALTER TABLE staff_resume_access_log
    ADD CONSTRAINT staff_resume_access_log_resume_id_fkey
    FOREIGN KEY (resume_id)
    REFERENCES resumes(id)
    ON DELETE SET NULL;


-- ============================================================
-- 3. ROLE_CHANGE_LOG
--
-- Records every time a user's role is granted or revoked, by
-- whom, and when. Provides an auditable history of permission
-- changes so administrators can verify that access was managed
-- correctly and investigate any unexpected changes.
--
-- Satisfies:
--   FR-15  — role-based access is managed by the system
--   NFR-07 — access control decisions are enforceable and auditable
--   DR-07  — permission changes are part of access governance
--   US-16 AC-3 — changes to user permissions applied correctly
-- ============================================================

CREATE TABLE IF NOT EXISTS role_change_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- The user whose role was changed
    user_id UUID NOT NULL
        REFERENCES users(id)
        ON DELETE CASCADE,

    -- Which role was affected
    role_id SMALLINT NOT NULL
        REFERENCES roles(id)
        ON DELETE RESTRICT,

    -- The administrator who made the change
    changed_by UUID NOT NULL
        REFERENCES users(id)
        ON DELETE RESTRICT,

    -- Whether the role was added or removed
    change_type VARCHAR(10) NOT NULL
        CHECK (change_type IN ('granted', 'revoked')),

    changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Query: full permission history for a specific user
CREATE INDEX IF NOT EXISTS idx_role_change_log_user
    ON role_change_log(user_id, changed_at DESC);

-- Query: all changes made by a specific administrator
CREATE INDEX IF NOT EXISTS idx_role_change_log_changed_by
    ON role_change_log(changed_by, changed_at DESC);


-- ============================================================
-- 4. PLACEMENT_DECISIONS
--
-- Stores the final human decision about a student's placement
-- readiness. Kept deliberately separate from resume_analyses
-- (the automated score) so that:
--   - The automated result is never treated as the final answer.
--   - Every decision can be traced to the responsible human.
--   - Reviewers can compare the human decision to the
--     automated score to detect over-reliance on automation.
--
-- Satisfies:
--   DR-06  — automated results are supporting info; human
--             decision-maker retains final authority
--   US-18 AC-1 — candidate not rejected solely by automated score
--   US-18 AC-2 — automated results presented as supporting info
--   US-18 AC-3 — final decisions remain with the human
-- ============================================================

CREATE TABLE IF NOT EXISTS placement_decisions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- The student this decision is about
    student_user_id UUID NOT NULL
        REFERENCES users(id)
        ON DELETE CASCADE,

    -- The resume the decision relates to
    resume_id UUID NOT NULL
        REFERENCES resumes(id)
        ON DELETE CASCADE,

    -- The automated analysis that informed (but did not determine) this decision.
    -- Nullable: a decision can exist even if the analysis is later deleted.
    analysis_id UUID
        REFERENCES resume_analyses(id)
        ON DELETE SET NULL,

    -- The placement officer or recruiter who made this decision
    decided_by UUID NOT NULL
        REFERENCES users(id)
        ON DELETE RESTRICT,

    -- The human decision outcome
    decision VARCHAR(20) NOT NULL
        CHECK (decision IN (
            'ready',        -- student is ready for placement activities
            'not_ready',    -- student needs further preparation
            'needs_review'  -- officer wants a second opinion before deciding
        )),

    -- Optional notes explaining the reasoning behind the decision.
    -- Separates human judgement from the automated score.
    decision_notes TEXT,

    decided_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Query: all decisions for a student (most recent first)
CREATE INDEX IF NOT EXISTS idx_placement_decisions_student
    ON placement_decisions(student_user_id, decided_at DESC);

-- Query: all decisions made by a specific officer
CREATE INDEX IF NOT EXISTS idx_placement_decisions_decided_by
    ON placement_decisions(decided_by, decided_at DESC);


-- ============================================================
-- 5. FAIRNESS_REVIEW_FLAGS
--
-- Records potential fairness issues identified in the automated
-- scoring or job-matching results. Fairness reviewers flag cases
-- where results appear biased, inconsistent, or unjustified.
-- Each flag can be reviewed and resolved or dismissed.
--
-- A flag must be linked to at least one of: analysis_id or
-- comparison_id (enforced by check constraint).
--
-- Satisfies:
--   DR-09  — scoring and matching factors are reviewable;
--             potential fairness issues are recorded
--   US-19 AC-1 — scoring/matching factors are identifiable
--   US-19 AC-2 — unjustified differences can be detected
--   US-19 AC-3 — potential fairness issues recorded for review
-- ============================================================

CREATE TABLE IF NOT EXISTS fairness_review_flags (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Link to the automated analysis being questioned (nullable)
    analysis_id UUID
        REFERENCES resume_analyses(id)
        ON DELETE CASCADE,

    -- Link to a job-match comparison being questioned (nullable)
    comparison_id UUID
        REFERENCES resume_jd_comparisons(id)
        ON DELETE CASCADE,

    -- The reviewer who raised the flag
    flagged_by UUID NOT NULL
        REFERENCES users(id)
        ON DELETE RESTRICT,

    -- Category of the fairness concern
    concern_type VARCHAR(40) NOT NULL
        CHECK (concern_type IN (
            'score_anomaly',           -- score is unexpectedly high or low
            'skill_bias',              -- skill weighting appears unjustifiably biased
            'matching_inconsistency',  -- similar resumes produced very different matches
            'other'                    -- any other identifiable fairness concern
        )),

    -- Detailed description of the concern for the reviewer record
    description TEXT NOT NULL,

    -- Current review status
    status VARCHAR(20) NOT NULL DEFAULT 'open'
        CHECK (status IN (
            'open',       -- not yet reviewed
            'reviewed',   -- issue confirmed and noted
            'dismissed'   -- reviewer determined no issue exists
        )),

    -- Who reviewed this flag (NULL until reviewed)
    reviewed_by UUID
        REFERENCES users(id)
        ON DELETE SET NULL,

    reviewed_at TIMESTAMPTZ,

    flagged_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- At least one of analysis_id or comparison_id must be provided
    CONSTRAINT chk_fairness_flag_has_target
        CHECK (analysis_id IS NOT NULL OR comparison_id IS NOT NULL)
);

-- Query: all open flags (for the fairness review dashboard)
CREATE INDEX IF NOT EXISTS idx_fairness_flags_status
    ON fairness_review_flags(status, flagged_at DESC);

-- Query: all flags related to a specific analysis
CREATE INDEX IF NOT EXISTS idx_fairness_flags_analysis
    ON fairness_review_flags(analysis_id)
    WHERE analysis_id IS NOT NULL;

-- Query: all flags related to a specific job comparison
CREATE INDEX IF NOT EXISTS idx_fairness_flags_comparison
    ON fairness_review_flags(comparison_id)
    WHERE comparison_id IS NOT NULL;


-- ============================================================
-- 6. CANDIDATE_GOVERNANCE_STATE & CANDIDATE_GOVERNANCE_AUDIT
--    (Integrated from backend/database/migration/sprint6_governance.sql)
-- US-18: Automated scores are advisory only.
-- Only authorized human staff can change candidate placement states.
-- ============================================================

-- Store the current governance state for each candidate.
CREATE TABLE IF NOT EXISTS candidate_governance_state (
    candidate_user_id UUID PRIMARY KEY
        REFERENCES users(id) ON DELETE RESTRICT,

    current_state VARCHAR(50) NOT NULL DEFAULT 'PENDING_OFFICER_REVIEW'
        CHECK (
            current_state IN (
                'PENDING_OFFICER_REVIEW',
                'SHORTLISTED_BY_OFFICER',
                'REJECTED_BY_OFFICER',
                'REFERRED_FOR_MANUAL_EVALUATION'
            )
        ),

    latest_advisory_score NUMERIC(5,2)
        CHECK (
            latest_advisory_score IS NULL
            OR latest_advisory_score BETWEEN 0 AND 100
        ),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Preserve every automated advisory event and human decision.
CREATE TABLE IF NOT EXISTS candidate_governance_audit (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    candidate_user_id UUID NOT NULL
        REFERENCES users(id) ON DELETE RESTRICT,

    actor_user_id UUID
        REFERENCES users(id) ON DELETE RESTRICT,

    event_type VARCHAR(30) NOT NULL
        CHECK (event_type IN ('advisory_score', 'human_decision')),

    previous_state VARCHAR(50)
        CHECK (
            previous_state IS NULL OR previous_state IN (
                'PENDING_OFFICER_REVIEW',
                'SHORTLISTED_BY_OFFICER',
                'REJECTED_BY_OFFICER',
                'REFERRED_FOR_MANUAL_EVALUATION'
            )
        ),

    new_state VARCHAR(50)
        CHECK (
            new_state IS NULL OR new_state IN (
                'PENDING_OFFICER_REVIEW',
                'SHORTLISTED_BY_OFFICER',
                'REJECTED_BY_OFFICER',
                'REFERRED_FOR_MANUAL_EVALUATION'
            )
        ),

    advisory_score NUMERIC(5,2)
        CHECK (
            advisory_score IS NULL
            OR advisory_score BETWEEN 0 AND 100
        ),

    rationale TEXT,

    is_human_override BOOLEAN NOT NULL DEFAULT FALSE,

    advisory_metadata JSONB NOT NULL DEFAULT
        '{
            "advisory_only": true,
            "autonomous_rejection_forbidden": true,
            "requires_human_signoff": true
        }'::jsonb,

    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Human decisions require an authenticated actor and valid rationale.
    -- Automated advisory events cannot change candidate state.
    CONSTRAINT candidate_governance_audit_event_rules CHECK (
        (
            event_type = 'human_decision'
            AND actor_user_id IS NOT NULL
            AND new_state IS NOT NULL
            AND rationale IS NOT NULL
            AND CHAR_LENGTH(BTRIM(rationale)) >= 15
        )
        OR
        (
            event_type = 'advisory_score'
            AND actor_user_id IS NULL
            AND previous_state IS NULL
            AND new_state IS NULL
            AND rationale IS NULL
            AND is_human_override = FALSE
            AND advisory_score IS NOT NULL
        )
    )
);

-- Support efficient candidate history and officer audit queries.
CREATE INDEX IF NOT EXISTS idx_candidate_governance_audit_candidate
    ON candidate_governance_audit(candidate_user_id, recorded_at DESC);

CREATE INDEX IF NOT EXISTS idx_candidate_governance_audit_actor
    ON candidate_governance_audit(actor_user_id, recorded_at DESC);

CREATE INDEX IF NOT EXISTS idx_candidate_governance_audit_event
    ON candidate_governance_audit(event_type, recorded_at DESC);


-- ============================================================
-- 7. JOB_DESCRIPTION
--
-- Stores standalone or parsed job descriptions submitted for
-- resume-to-JD matching, optionally linked to job_opportunities.
-- ============================================================

CREATE TABLE IF NOT EXISTS job_description (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    job_id UUID
        REFERENCES job_opportunities(id) ON DELETE SET NULL,

    user_id UUID
        REFERENCES users(id) ON DELETE SET NULL,

    title VARCHAR(200) NOT NULL,
    company VARCHAR(150),
    raw_text TEXT NOT NULL,
    parsed_sections JSONB,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_job_description_job
    ON job_description(job_id)
    WHERE job_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_job_description_user
    ON job_description(user_id, created_at DESC)
    WHERE user_id IS NOT NULL;


-- ============================================================
-- 8. RESUME_IMPROVEMENT_LOG
--
-- Tracks resume improvement actions taken by students based on
-- analysis feedback and improvement suggestions.
-- ============================================================

CREATE TABLE IF NOT EXISTS resume_improvement_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    resume_id UUID NOT NULL
        REFERENCES resumes(id) ON DELETE CASCADE,

    user_id UUID NOT NULL
        REFERENCES users(id) ON DELETE CASCADE,

    analysis_id UUID
        REFERENCES resume_analyses(id) ON DELETE SET NULL,

    suggestion_id UUID
        REFERENCES improvement_suggestions(id) ON DELETE SET NULL,

    action_taken TEXT NOT NULL,

    status VARCHAR(20) NOT NULL DEFAULT 'completed'
        CHECK (status IN ('pending', 'in_progress', 'completed')),

    logged_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_resume_improvement_log_resume
    ON resume_improvement_log(resume_id, logged_at DESC);

CREATE INDEX IF NOT EXISTS idx_resume_improvement_log_user
    ON resume_improvement_log(user_id, logged_at DESC);


COMMIT;
