ALTER TABLE users ADD COLUMN IF NOT EXISTS consent_at TIMESTAMPTZ;
INSERT INTO roles(name) VALUES ('career_counselor') ON CONFLICT (name) DO NOTHING;
