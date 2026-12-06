"""Persisted staff, counselor and administrator workflows against isolated PostgreSQL."""
import os
from io import BytesIO
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient
import pytest

from main import app
from app.database import get_connection
from uuid import uuid4
from app.services import upload_service


@pytest.fixture
def workflow(monkeypatch, tmp_path):
    monkeypatch.setenv('RESUME_STORAGE_BACKEND', 'local')
    monkeypatch.setenv('SUPABASE_URL', '')
    monkeypatch.setenv('SUPABASE_SERVICE_ROLE_KEY', '')
    monkeypatch.setattr(upload_service, 'STORAGE_LOCAL_FALLBACK', tmp_path)
    client = TestClient(app)
    accounts = []
    def account(role='student'):
        email = f'integration-{uuid4().hex}@example.com'
        password = 'LocalTestPass123!'
        assert client.post('/auth/register', json={'full_name': 'Integration Student', 'email': email, 'password': password}).status_code == 201
        accounts.append(email)
        with get_connection() as conn:
            uid = conn.execute('SELECT id FROM users WHERE email=%s', (email,)).fetchone()[0]
            if role != 'student':
                conn.execute('DELETE FROM user_roles WHERE user_id=%s', (uid,))
                conn.execute('INSERT INTO user_roles(user_id,role_id) SELECT %s,id FROM roles WHERE name=%s', (uid, role))
        login = client.post('/auth/login', data={'username': email, 'password': password})
        assert login.status_code == 200
        return uid, {'Authorization': f"Bearer {login.json()['access_token']}"}
    yield client, account, tmp_path
    with get_connection() as conn:
        conn.execute('DELETE FROM users WHERE email = ANY(%s)', (accounts,))

pytestmark = pytest.mark.skipif(not os.environ.get('DATABASE_URL', '').endswith('_test'), reason='Requires isolated test database')


@pytest.fixture
def staff_workflow(workflow):
    client, create, storage = workflow
    ids = []
    def account(role='student'):
        uid, headers = create(role)
        ids.append(uid)
        return uid, headers
    yield client, account, storage
    with get_connection() as conn:
        conn.execute('DELETE FROM fairness_check_runs WHERE actor_user_id=ANY(%s)', (ids,))
        conn.execute('DELETE FROM candidate_governance_audit WHERE candidate_user_id=ANY(%s) OR actor_user_id=ANY(%s)', (ids, ids))
        conn.execute('DELETE FROM candidate_governance_state WHERE candidate_user_id=ANY(%s)', (ids,))
        conn.execute('DELETE FROM role_change_audit_log WHERE actor_user_id=ANY(%s) OR target_user_id=ANY(%s)', (ids, ids))
        conn.execute('DELETE FROM account_status_audit_log WHERE actor_user_id=ANY(%s) OR target_user_id=ANY(%s)', (ids, ids))
        conn.execute('DELETE FROM counselor_resume_reviews WHERE reviewer_user_id=ANY(%s) OR student_user_id=ANY(%s)', (ids, ids))
        conn.execute('DELETE FROM fairness_review_flags WHERE flagged_by=ANY(%s)', (ids,))
        conn.execute('DELETE FROM staff_resume_access_log WHERE staff_user_id=ANY(%s) OR student_user_id=ANY(%s)', (ids, ids))


def upload(client, owner):
    document = Document()
    for line in (Path(__file__).parent/'nlp/fixtures/sprint3/s3_01_strong.txt').read_text().splitlines():
        document.add_paragraph(line)
    content = BytesIO()
    document.save(content)
    result = client.post('/resumes/upload', headers=owner, files={'file': ('staff-record.docx', content.getvalue())})
    assert result.status_code == 200, result.text
    rid = result.json()['resume_id']
    extracted = client.post(f'/resumes/extract/{rid}', headers=owner)
    assert extracted.status_code == 200, extracted.text
    analyzed = client.post(f'/resumes/{rid}/analyze', headers=owner)
    assert analyzed.status_code == 200, analyzed.text
    return rid


def test_counselor_review_decision_and_admin_audits_survive_new_client(staff_workflow, monkeypatch):
    client, account, _ = staff_workflow
    sid, student = account()
    _, other = account()
    _, counselor = account('career_counselor')
    _, officer = account('placement_officer')
    aid, admin = account('admin')
    rid = upload(client, student)
    review_path = f'/officer/students/{sid}/resumes/{rid}/reviews'
    review = {'status': 'Revision Needed', 'notes': 'Add measurable project results before the next drive.'}
    assert client.post(review_path, headers=officer, json=review).status_code == 403
    assert client.post(review_path, headers=student, json=review).status_code == 403
    assert client.post(review_path, headers=counselor, json=review).status_code == 200
    fresh = TestClient(app)
    assert fresh.get(review_path, headers=officer).json()['reviews'][0]['notes'] == review['notes']
    listed = fresh.get('/staff/students', headers=officer).json()['students']
    assert next(s for s in listed if s['id'] == str(sid))['review']['decision'] == 'Revision Needed'
    detail = fresh.get(f'/staff/students/{sid}/resumes/{rid}/analysis', headers=counselor)
    assert detail.status_code == 200, detail.text
    assert fresh.get('/resumes/access-history', headers=student).json()['views'][0]['file'] == 'staff-record.docx'
    decision_path = f'/placements/candidates/{sid}/record-decision'
    assert client.post(decision_path, headers=officer, json={'decision': 'SHORTLISTED_BY_OFFICER', 'rationale': 'short'}).status_code == 422
    assert client.post(decision_path, headers=officer, json={'decision': 'SHORTLISTED_BY_OFFICER', 'rationale': 'Reviewed project work and interviewed this student.'}).status_code == 200
    assert fresh.get(f'/placements/candidates/{sid}/decision-audit', headers=officer).json()['current_state'] == 'SHORTLISTED_BY_OFFICER'
    assert fresh.get('/admin/governance/decision-metrics', headers=admin).json()['shortlisted'] >= 1
    assert fresh.get('/admin/data', headers=student).status_code == 403
    assert fresh.get('/admin/data', headers=admin).json()['access_log']
    report = {'resume_id': rid, 'description': 'My skills are listed but appear to be missing from the analysis.'}
    assert client.post('/fairness/concerns', headers=other, json=report).status_code == 404
    concern = client.post('/fairness/concerns', headers=student, json=report)
    assert concern.status_code == 200, concern.text
    issue = concern.json()['id']
    assert any(r['id'] == issue for r in fresh.get('/admin/fairness/audit-logs', headers=admin).json()['audit_logs'])
    resolution = {'resolution': 'Reviewed extraction and provided guidance to the student.'}
    assert client.post(f'/admin/fairness/{issue}/resolve', headers=student, json=resolution).status_code == 403
    assert client.post(f'/admin/fairness/{issue}/resolve', headers=admin, json=resolution).status_code == 200
    saved = next(r for r in fresh.get('/admin/fairness/audit-logs', headers=admin).json()['audit_logs'] if r['id'] == issue)
    assert saved['status'] == 'reviewed' and saved['resolution'] == resolution['resolution']
    assert client.post('/admin/fairness/checks', headers=student).status_code == 403
    run = client.post('/admin/fairness/checks', headers=admin)
    assert run.status_code == 200, run.text
    assert run.json()['checks'] > 0 and run.json()['failed_resumes'] == 0, run.text
    assert fresh.get('/admin/fairness/checks/latest', headers=admin).json()['run']['id'] == run.json()['id']
    from app.services import fairness_checks
    with monkeypatch.context() as outage:
        def unavailable(key):
            raise RuntimeError('Simulated storage outage')
        outage.setattr(fairness_checks, 'download_file_from_storage', unavailable)
        failed_run = client.post('/admin/fairness/checks', headers=admin).json()
        assert failed_run['failed_resumes'] > 0 and failed_run['checks'] == 0
    directory = fresh.get('/auth/directory', headers=admin).json()
    email = next(u['email'] for u in directory if u['id'] == str(sid))
    assert client.put('/auth/access', headers=admin, json={'email': email, 'role': 'career_counselor', 'active': False}).status_code == 200
    saved_audit = fresh.get('/admin/data', headers=admin).json()['audit_log']
    assert any('career_counselor' in r['detail'] for r in saved_audit)
    assert any(r['action'] == 'Changed account status' for r in saved_audit)
    own_email = next(u['email'] for u in directory if u['id'] == str(aid))
    assert client.put('/auth/access', headers=admin, json={'email': own_email, 'role': 'student', 'active': False}).status_code == 403


def test_retention_purge_is_persistent_and_keeps_metadata_on_storage_failure(staff_workflow, monkeypatch):
    from app.services import upload_service
    client, account, storage = staff_workflow
    _, student = account()
    _, admin = account('admin')
    rid = upload(client, student)
    with get_connection() as conn:
        expiry = conn.execute('SELECT retention_expires_at FROM resumes WHERE id=%s', (rid,)).fetchone()[0]
        assert expiry is not None
        conn.execute("UPDATE resumes SET retention_expires_at=NOW()-INTERVAL '1 day' WHERE id=%s", (rid,))
    original = upload_service.delete_file_from_storage
    def fail(key):
        raise RuntimeError('Simulated unavailable storage')
    monkeypatch.setattr(upload_service, 'delete_file_from_storage', fail)
    assert client.post('/admin/retention/purge', headers=student).status_code == 403
    result = client.post('/admin/retention/purge', headers=admin).json()
    assert result['failed'] >= 1
    assert any(r['id'] == rid for r in client.get('/resumes', headers=student).json()['resumes'])
    monkeypatch.setattr(upload_service, 'delete_file_from_storage', original)
    assert client.post('/admin/retention/purge', headers=admin).json()['removed'] >= 1
    assert not any(r['id'] == rid for r in TestClient(app).get('/resumes', headers=student).json()['resumes'])
    assert not list(storage.iterdir())
