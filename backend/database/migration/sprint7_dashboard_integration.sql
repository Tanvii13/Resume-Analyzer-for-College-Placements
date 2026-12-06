-- Additive repair for existing installations. Run after the Sprint 1–6 migrations.
BEGIN;
INSERT INTO roles(name) VALUES ('student'), ('placement_officer'), ('career_counselor'), ('admin') ON CONFLICT(name) DO NOTHING;
CREATE TABLE IF NOT EXISTS role_change_audit_log (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 actor_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
 target_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
 old_role VARCHAR(40) NOT NULL, new_role VARCHAR(40) NOT NULL,
 action VARCHAR(40) NOT NULL DEFAULT 'role_updated' CHECK(action='role_updated'),
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS account_status_audit_log (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 actor_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
 target_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
 old_active BOOLEAN NOT NULL, new_active BOOLEAN NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE fairness_review_flags ADD COLUMN IF NOT EXISTS resolution TEXT;

CREATE TABLE IF NOT EXISTS fairness_check_runs (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 actor_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
 result JSONB NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
COMMIT;
