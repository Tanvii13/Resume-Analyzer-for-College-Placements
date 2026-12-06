
"""Sprint 6 - Member 3
Institutional fairness and governance audit APIs.
"""

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from app.dependencies.roles import require_admin
from app.routers.auth import UserResponse

from app.services.fairness_persistence_service import (
    get_decision_metrics,
    get_fairness_audit_logs,
)


router = APIRouter(
    prefix="/admin",
    tags=["Institutional Audit"],
)


@router.get("/fairness/audit-logs")
def fairness_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    bias_only: bool = False,
    admin: UserResponse = Depends(require_admin),
):
    """Retrieve institutional fairness audit records."""

    try:
        records = get_fairness_audit_logs(
            limit=limit,
            offset=offset,
            bias_only=bias_only,
        )

        return {
            "count": len(records),
            "limit": limit,
            "offset": offset,
            "bias_only": bias_only,
            "audit_logs": records,
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve fairness audit logs.",
        ) from exc


@router.get("/governance/decision-metrics")
def governance_decision_metrics(
    admin: UserResponse = Depends(require_admin),
):
    """Retrieve institutional human-decision statistics."""

    try:
        return get_decision_metrics()

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to generate governance decision metrics.",
        ) from exc


from uuid import UUID
from pydantic import BaseModel, Field
from app.database import get_connection


class ResolutionRequest(BaseModel):
    resolution: str = Field(min_length=1, max_length=2000)


@router.post('/fairness/{issue_id}/resolve')
def resolve_concern(issue_id: UUID, request: ResolutionRequest,
                    admin: UserResponse = Depends(require_admin)):
    resolution = request.resolution.strip()
    if not resolution:
        raise HTTPException(422, 'A resolution is required.')
    with get_connection() as conn:
        row = conn.execute("""UPDATE fairness_review_flags SET status='reviewed',
            resolution=%s, reviewed_at=NOW(), reviewed_by=(SELECT id FROM users WHERE email=%s)
            WHERE id=%s AND status='open' RETURNING id""", (resolution, admin.email, issue_id)).fetchone()
        if row is None:
            exists = conn.execute('SELECT id FROM fairness_review_flags WHERE id=%s', (issue_id,)).fetchone()
            raise HTTPException(409 if exists else 404, 'Concern already reviewed.' if exists else 'Concern not found.')
    return {'reviewed': True, 'id': str(row[0])}


@router.get('/fairness/checks/latest')
def last_fairness_check(admin: UserResponse = Depends(require_admin)):
    from app.services.fairness_checks import latest_run
    return {'run': latest_run()}


@router.post('/fairness/checks')
def run_fairness_check(admin: UserResponse = Depends(require_admin)):
    from app.services.fairness_checks import run_checks
    return run_checks(admin.email)
