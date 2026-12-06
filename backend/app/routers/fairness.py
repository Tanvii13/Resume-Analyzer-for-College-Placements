"""Persist concerns about saved analyses; enforce ownership or authorized staff access."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.database import get_connection
from app.routers.auth import UserResponse, get_current_user
from app.services.fairness_persistence_service import save_fairness_audit

router = APIRouter(prefix='/fairness', tags=['Fairness'])


class ConcernRequest(BaseModel):
    resume_id: UUID
    description: str = Field(min_length=1, max_length=600)


@router.post('/concerns')
def report_concern(request: ConcernRequest, user: UserResponse = Depends(get_current_user)):
    description = request.description.strip()
    if not description:
        raise HTTPException(422, 'A concern description is required.')
    with get_connection() as conn:
        actor_id = conn.execute('SELECT id FROM users WHERE email=%s AND is_active', (user.email,)).fetchone()
        row = conn.execute('SELECT user_id FROM resumes WHERE id=%s', (request.resume_id,)).fetchone()
        if row is None or (user.role == 'student' and row[0] != actor_id[0]):
            raise HTTPException(404, 'Resume not found.')
        if user.role not in {'student', 'placement_officer', 'career_counselor', 'admin'}:
            raise HTTPException(403, 'Access forbidden.')
        analysis = conn.execute("""SELECT id FROM resume_analyses WHERE resume_id=%s
            AND status='completed' ORDER BY completed_at DESC NULLS LAST,started_at DESC LIMIT 1""",
            (request.resume_id,)).fetchone()
    if analysis is None:
        raise HTTPException(409, 'A completed saved analysis is required before reporting a concern.')
    return save_fairness_audit(actor_id[0], 'other', description, analysis_id=analysis[0])
