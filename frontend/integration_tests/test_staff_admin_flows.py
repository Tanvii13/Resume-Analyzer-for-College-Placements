"""Web contracts for staff, counselor and admin routes with empty prototype dictionaries."""
from uuid import uuid4

import pytest
import importlib.util
from pathlib import Path
import sys

FRONTEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FRONTEND))
spec = importlib.util.spec_from_file_location('resume_web_staff_integration', FRONTEND/'app.py')
web = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = web
spec.loader.exec_module(web)


class Response:
    def __init__(self, payload, status=200):
        self.status_code = status
        self.payload = payload
    def json(self):
        return self.payload



@pytest.fixture
def staff(monkeypatch):
    student = {'id': str(uuid4()), 'email': 'saved@student.local', 'name': 'Saved Student', 'role': 'student'}
    rid = str(uuid4())
    user = {'email': 'staff@example.com', 'name': 'Staff', 'role': 'career_counselor', 'active': True}
    resume = {'id': rid, 'filename': 'database.docx', 'uploaded': '2026-12-06', 'overall_score': None,
              'parsed': web.normalize_extraction({'skills': ['Python'], 'education': [], 'projects': [], 'experience': []})}
    calls = []
    def backend(method, path, **kwargs):
        calls.append((method, path, kwargs.get('json')))
        if path == '/staff/students':
            return Response({'students': [{**student, 'resume_count': 3, 'latest': resume, 'score': 70,
                                          'review': {'decision': 'Revision Needed'}}]})
        if path.endswith('/reviews'):
            return Response({'reviews': [{'status': 'Revision Needed', 'notes': 'A saved review',
                                         'reviewer_name': 'Saved Counselor', 'reviewed_at': '2026-12-06'}]})
        if path.endswith('/decision-audit'):
            return Response({'current_state': 'PENDING_OFFICER_REVIEW', 'history': []})
        if path == '/admin/data':
            return Response({'students': 5, 'consented': 4, 'access_log': [], 'audit_log': [
                {'when': '2026-12-06', 'who': 'Saved Admin', 'action': 'Changed role', 'detail': 'Student to counselor'}]})
        if path == '/admin/retention/audit':
            return Response({'summary': {'total_resumes': 9, 'expired_resumes': 2}, 'policy': {'retention_days': 365}})
        if path == '/admin/fairness/audit-logs':
            return Response({'audit_logs': [{'id': str(uuid4()), 'concern_type': 'other', 'status': 'open',
                                            'description': 'Saved fairness concern', 'flagged_at': '2026-12-06', 'analysis_id': str(uuid4())}]})
        if path == '/admin/fairness/checks/latest':
            return Response({'run': None})
        if path == '/admin/governance/decision-metrics':
            return Response({'total_decisions': 3, 'shortlisted': 2, 'rejected': 0,
                             'referred_for_manual_evaluation': 1, 'potential_overrides': 0})
        if path == '/admin/fairness/checks':
            return Response({'checks': 5, 'passed': 4, 'failed_resumes': 0})
        if method == 'POST':
            return Response({'removed': 2, 'failed': 0})
        pytest.fail(f'Unexpected call {method} {path}')
    monkeypatch.setattr(web, 'api', backend)
    monkeypatch.setattr(web, 'current_user', lambda: user)
    monkeypatch.setattr(web, 'get_staff_resume', lambda email, resume_id: (student, resume, None))
    monkeypatch.setitem(web.app.config, 'TESTING', True)
    monkeypatch.setitem(web.app.config, 'CSRF_ENABLED', False)
    for mapping in (web.RESUMES, web.REVIEWS, web.ACCESS_LOG, web.AUDIT_LOG, web.FAIRNESS_ISSUES):
        mapping.clear()
    with web.app.test_client() as client:
        with client.session_transaction() as session:
            session['access_token'] = 'test-token'
            session['user_email'] = user['email']
        yield client, user, student, rid, calls


def test_student_list_shows_saved_resume_count_and_counselor_review(staff):
    client, _, _, _, calls = staff
    result = client.get('/staff/students')
    assert result.status_code == 200
    assert b'Revision Needed' in result.data and b'View Analysis' in result.data
    assert any(path == '/staff/students' for _, path, _ in calls)


def test_counselor_form_loads_and_posts_database_review(staff):
    client, _, student, rid, calls = staff
    path = f"/staff/students/{student['email']}/resumes/{rid}"
    page = client.get(path)
    assert page.status_code == 200
    assert b'A saved review' in page.data
    assert b'Approved for Placement' in page.data
    assert b'Save Placement Decision' not in page.data
    response = client.post(path+'/review', data={'decision': 'Revision Needed', 'note': 'Persist this review'})
    assert response.status_code == 302
    assert calls[-1] == ('POST', f"/officer/students/{student['id']}/resumes/{rid}/reviews",
                         {'status': 'Revision Needed', 'notes': 'Persist this review'})
    assert web.REVIEWS == {}


def test_officer_uses_decision_endpoint_and_cannot_submit_counselor_review(staff):
    client, user, student, rid, calls = staff
    user['role'] = 'placement_officer'
    path = f"/staff/students/{student['email']}/resumes/{rid}"
    page = client.get(path)
    assert b'Save Placement Decision' in page.data and b'Save Review</button>' not in page.data
    assert client.post(path+'/review', data={'decision': 'Revision Needed'}).status_code == 403
    rationale = 'I reviewed the student project and interview results.'
    assert client.post(path+'/decision', data={'decision': 'SHORTLISTED_BY_OFFICER', 'rationale': rationale}).status_code == 302
    assert calls[-1] == ('POST', f"/placements/candidates/{student['id']}/record-decision",
                         {'decision': 'SHORTLISTED_BY_OFFICER', 'rationale': rationale})


def test_admin_views_use_saved_audits_and_retention(staff):
    client, user, _, _, calls = staff
    user['role'] = 'admin'
    data = client.get('/admin/data')
    assert data.status_code == 200 and b'Saved Admin' in data.data
    assert b'<h2>9</h2>' in data.data and b'2 uploads' in data.data
    fairness = client.get('/admin/fairness')
    assert fairness.status_code == 200 and b'Saved fairness concern' in fairness.data
    assert b'3 decisions' in fairness.data
    assert web.AUDIT_LOG == [] and web.FAIRNESS_ISSUES == []
    assert client.post('/admin/data/purge').status_code == 302
    assert calls[-1][:2] == ('POST', '/admin/retention/purge')


def test_admin_has_read_only_staff_review_form(staff):
    client, user, student, rid, _ = staff
    user['role'] = 'admin'
    page = client.get(f"/staff/students/{student['email']}/resumes/{rid}")
    assert page.status_code == 200
    assert b'Save Review</button>' not in page.data and b'Save Placement Decision</button>' not in page.data


def test_student_cannot_open_admin_pages(staff):
    client, user, _, _, _ = staff
    user['role'] = 'student'
    assert client.get('/admin/data').status_code == 403
    assert client.get('/admin/fairness').status_code == 403


def test_admin_fairness_button_calls_production_pipeline_endpoint(staff):
    client, user, _, _, calls = staff
    user['role'] = 'admin'
    assert client.post('/admin/fairness/run').status_code == 302
    assert calls[-1][:2] == ('POST', '/admin/fairness/checks')
