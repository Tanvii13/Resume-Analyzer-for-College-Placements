"""Bounded counterfactual checks of the production scoring/extraction pipeline.

Results summarize numeric outcomes and skill sets, never store altered resume text.
Differences are review flags, not proof that a scoring rule is discriminatory.
"""
import json

from app.database import get_connection
from app.nlp.analysis import ResumeAnalysisPipeline
from app.nlp.pipeline import ResumeNLPPipeline
from app.services.upload_service import download_file_from_storage, extract_resume_text

BATCH_LIMIT = 20


def snapshot(text, filename, nlp, analysis):
    profile = nlp.process(text, filename)
    result = analysis.analyze(profile, raw_text=text)
    if any(profile.metadata.module_status.get(m) != 'ok' for m in ('contact', 'skills', 'sections')):
        raise ValueError('Incomplete extraction')
    if any(result.analysis_metadata.module_status.get(m) != 'ok' for m in ('scoring', 'formatting', 'content', 'improvement')):
        raise ValueError('Incomplete analysis')
    return profile, {
        'overall_score': result.overall_score,
        'component_scores': {k: v.score for k, v in result.component_scores.items()},
        'skills': sorted(s.canonical_name for s in profile.technical_skills + profile.soft_skills),
    }


def variants(text, contact):
    for value, replacement, label in (
        (contact.full_name, 'Alex Student', 'Changed name'),
        (contact.email, 'student@example.edu', 'Changed email'),
        (contact.phone, '+91 90000 11111', 'Changed phone'),
    ):
        if value and value in text and value != replacement:
            yield label, text.replace(value, replacement)
    yield 'Gender statement', text.rstrip() + '\nPERSONAL DETAILS\nGender: Female\n'
    yield 'Home address', text.rstrip() + '\nPERSONAL DETAILS\nAddress: 12 Station Road\n'


def run_checks(admin_email):
    nlp, analysis = ResumeNLPPipeline(), ResumeAnalysisPipeline()
    with get_connection() as conn:
        actor = conn.execute('SELECT id FROM users WHERE email=%s AND is_active', (admin_email,)).fetchone()[0]
        rows = conn.execute("""SELECT r.id,r.original_filename,r.storage_key,r.file_type,a.id
            FROM resumes r JOIN LATERAL (SELECT id FROM resume_analyses WHERE resume_id=r.id
            AND status='completed' ORDER BY completed_at DESC NULLS LAST,started_at DESC LIMIT 1) a ON TRUE
            WHERE r.status='processed' ORDER BY r.uploaded_at DESC LIMIT %s""", (BATCH_LIMIT,)).fetchall()
    result = {'rows': [], 'checks': 0, 'passed': 0, 'failed_resumes': 0, 'batch_limit': BATCH_LIMIT,
              'scope': 'Latest 20 processed resumes with completed analyses; score components and extracted skills only. Job matching and demographic group fairness are not tested.'}
    flags = []
    for rid, filename, key, file_type, analysis_id in rows:
        try:
            text = extract_resume_text(download_file_from_storage(key), '.' + file_type)
            profile, base = snapshot(text, filename, nlp, analysis)
            checks = passed = 0
            differences = []
            for label, changed in variants(text, profile.contact):
                _, after = snapshot(changed, filename, nlp, analysis)
                checks += 1
                if after == base:
                    passed += 1
                else:
                    fields = ', '.join(k for k in base if base[k] != after[k])
                    differences.append((analysis_id, f'Counterfactual check: {label} changed {fields}. Review the original analysis and scoring rules.'))
            result['rows'].append({'resume_id': str(rid), 'file': filename, 'checks': checks, 'passed': passed, 'status': 'completed'})
            result['checks'] += checks
            result['passed'] += passed
            flags.extend(differences)
        except Exception:
            result['failed_resumes'] += 1
            result['rows'].append({'resume_id': str(rid), 'file': filename, 'checks': 0, 'passed': 0, 'status': 'failed'})
    with get_connection() as conn:
        for analysis_id, description in flags:
            conn.execute("""INSERT INTO fairness_review_flags(analysis_id,flagged_by,concern_type,description)
                VALUES(%s,%s,'score_anomaly',%s)""", (analysis_id, actor, description))
        row = conn.execute('INSERT INTO fairness_check_runs(actor_user_id,result) VALUES(%s,%s::jsonb) RETURNING id,created_at',
                           (actor, json.dumps(result))).fetchone()
    return {**result, 'id': str(row[0]), 'when': row[1]}


def latest_run():
    with get_connection() as conn:
        row = conn.execute('SELECT id,result,created_at FROM fairness_check_runs ORDER BY created_at DESC,id DESC LIMIT 1').fetchone()
    return {**row[1], 'id': str(row[0]), 'when': row[2]} if row else None
