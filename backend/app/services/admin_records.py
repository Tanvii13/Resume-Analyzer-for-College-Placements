"""Database-backed administrative views shared by the web application."""
from app.database import get_connection


def access_history(student_email=None):
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT a.accessed_at, staff.full_name, COALESCE((
                SELECT r.name FROM user_roles ur JOIN roles r ON r.id=ur.role_id
                WHERE ur.user_id=staff.id ORDER BY r.name LIMIT 1), 'staff'),
                student.full_name, student.email, COALESCE(res.original_filename,'Deleted resume')
            FROM staff_resume_access_log a
            JOIN users staff ON staff.id=a.staff_user_id
            JOIN users student ON student.id=a.student_user_id
            LEFT JOIN resumes res ON res.id=a.resume_id
            WHERE (%s::text IS NULL OR student.email=%s)
            ORDER BY a.accessed_at DESC LIMIT 50
        """, (student_email, student_email)).fetchall()
    return [dict(when=r[0], who=r[1], role=r[2], student_name=r[3], student=r[4], file=r[5]) for r in rows]


def admin_data():
    with get_connection() as conn:
        counts = conn.execute("""SELECT COUNT(*), COUNT(*) FILTER(WHERE consent_at IS NOT NULL)
            FROM users u WHERE EXISTS (SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
            WHERE ur.user_id=u.id AND r.name='student')""").fetchone()
        rows = conn.execute("""
            SELECT a.created_at, actor.full_name, 'Changed role',
                target.full_name || ': ' || a.old_role || ' → ' || a.new_role
            FROM role_change_audit_log a JOIN users actor ON actor.id=a.actor_user_id
            JOIN users target ON target.id=a.target_user_id
            UNION ALL
            SELECT a.created_at, actor.full_name, 'Changed account status',
                target.full_name || ': ' || CASE WHEN a.new_active THEN 'Active' ELSE 'Inactive' END
            FROM account_status_audit_log a JOIN users actor ON actor.id=a.actor_user_id
            JOIN users target ON target.id=a.target_user_id
            ORDER BY 1 DESC LIMIT 50
        """).fetchall()
    return {"students": counts[0], "consented": counts[1], "access_log": access_history(),
            "audit_log": [dict(when=r[0], who=r[1], action=r[2], detail=r[3]) for r in rows]}


def purge_expired():
    """Delete only expired resources, leaving metadata intact on storage failure.

    Locks serialize concurrent purges. Storage removal is idempotent; an interrupted
    purge can be retried. The batch is bounded to keep an HTTP request finite.
    """
    from app.services.upload_service import delete_file_from_storage
    removed = failed = 0
    with get_connection() as conn:
        rows = conn.execute("""SELECT id,storage_key FROM resumes
            WHERE retention_expires_at <= NOW() ORDER BY retention_expires_at
            LIMIT 100 FOR UPDATE SKIP LOCKED""").fetchall()
        for rid, key in rows:
            try:
                with conn.transaction():
                    delete_file_from_storage(key)
                    conn.execute('DELETE FROM resumes WHERE id=%s', (rid,))
                removed += 1
            except Exception:
                failed += 1
    return {"removed": removed, "failed": failed, "batch_limit": 100}
