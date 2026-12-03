"""Apply the supplied additive migrations to the explicitly configured database."""
import os
from pathlib import Path
import sys
from dotenv import load_dotenv
import psycopg

root = Path(__file__).resolve().parents[1]
load_dotenv(root/'backend/.env')
if not os.getenv('DATABASE_URL'):
    sys.exit('Set DATABASE_URL in backend/.env first.')
paths = [root/'database/migration'/name for name in [
    'sprint1_schema.sql', 'sprint2_schema.sql', 'sprint3_feedback.sql',
    'sprint4_job_matching.sql', 'sprint5_placement_staff.sql',
    'sprint6_privacy_retention.sql', 'auth_account_consent.sql',
]] + sorted((root/'backend/database/migration').glob('*.sql'))
with psycopg.connect(os.environ['DATABASE_URL'], autocommit=True) as conn:
    for path in paths:
        conn.execute(path.read_text(encoding='utf-8-sig'))
        print('Applied ' + str(path.relative_to(root)))
