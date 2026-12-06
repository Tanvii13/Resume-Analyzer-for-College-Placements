from fastapi import APIRouter, Depends, Form, Response, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jwt import InvalidTokenError
from pydantic import BaseModel, Field
import psycopg

from app.database import get_connection
from app.services.auth_service import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str


class UserResponse(BaseModel):
    email: str
    role: str
    name: str = ""
    consent_at: str | None = None


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(request: RegisterRequest):
    full_name = request.full_name.strip()
    email = request.email.strip().lower()
    password = request.password

    if len(full_name) < 2:
        raise HTTPException(status_code=422, detail="Full name must contain at least 2 characters")

    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(status_code=422, detail="A valid email address is required")

    password_hashed = hash_password(password)

    try:
        with get_connection() as conn:
            with conn.transaction():
                user = conn.execute(
                    """
                    INSERT INTO users (full_name, email, password_hash)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (email) DO NOTHING
                    RETURNING id, email, is_active
                    """,
                    (full_name, email, password_hashed),
                ).fetchone()

                if user is None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="An account with this email already exists",
                    )

                role = conn.execute(
                    "SELECT id FROM roles WHERE name = %s",
                    ("student",),
                ).fetchone()

                if role is None:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="The student role is not configured",
                    )

                conn.execute(
                    """
                    INSERT INTO user_roles (user_id, role_id)
                    VALUES (%s, %s)
                    """,
                    (user[0], role[0]),
                )

    except psycopg.Error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create the account",
        )

    return UserResponse(email=user[1], role="student", name=full_name)


@router.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends(), remember: bool = Form(False)):
    email = form_data.username.strip().lower()

    try:
        with get_connection() as conn:
            user = conn.execute(
                """
                SELECT u.id, u.email, u.password_hash, u.is_active
                FROM users AS u
                WHERE u.email = %s
                """,
                (email,),
            ).fetchone()

    except psycopg.Error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to access the user database",
        )

    if (
        user is None
        or not user[3]
        or not verify_password(form_data.password, user[2])
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(subject=user[1], remembered=remember)
    return {"access_token": token, "token_type": "bearer"}


def get_current_user(token: str = Depends(oauth2_scheme)) -> UserResponse:
    try:
        payload = decode_access_token(token)
        email = payload.get("sub")

        if not email:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )

    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        with get_connection() as conn:
            user = conn.execute(
                """
                SELECT u.email, u.is_active, r.name, u.full_name, u.consent_at
                FROM users AS u
                JOIN user_roles AS ur ON ur.user_id = u.id
                JOIN roles AS r ON r.id = ur.role_id
                WHERE u.email = %s
                ORDER BY CASE r.name
                    WHEN 'admin' THEN 1
                    WHEN 'placement_officer' THEN 2
                    ELSE 3
                END
                LIMIT 1
                """,
                (email,),
            ).fetchone()

    except psycopg.Error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to access the user database",
        )

    if user is None or not user[1]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return UserResponse(email=user[0], role=user[2], name=user[3], consent_at=user[4].isoformat() if user[4] else None)


@router.get("/me", response_model=UserResponse)
def read_current_user(
    response: Response,
    token: str = Depends(oauth2_scheme),
    current_user: UserResponse = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    if not decode_access_token(token).get("remembered"):
        response.headers["X-Session-Token"] = create_access_token(current_user.email)
    return current_user


@router.post("/consent")
def record_consent(user: UserResponse = Depends(get_current_user)):
    with get_connection() as conn:
        row = conn.execute(
            "UPDATE users SET consent_at = COALESCE(consent_at, NOW()) WHERE email = %s RETURNING consent_at",
            (user.email,),
        ).fetchone()
    return {"consent_at": row[0]}


@router.get("/directory")
def directory(user: UserResponse = Depends(get_current_user)):
    if user.role not in {"admin", "placement_officer", "career_counselor"}:
        raise HTTPException(403, "Staff access required")
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT DISTINCT ON (u.email) u.email, u.full_name, r.name, u.is_active, u.consent_at, u.id
            FROM users u JOIN user_roles ur ON u.id = ur.user_id JOIN roles r ON r.id = ur.role_id
            ORDER BY u.email, CASE r.name WHEN 'admin' THEN 1 WHEN 'placement_officer' THEN 2 ELSE 3 END, r.name
        """).fetchall()
    return [dict(id=str(user_id), email=email, name=name, role=role, active=active, consent_at=consent)
            for email, name, role, active, consent, user_id in rows if user.role == "admin" or role == "student"]


class AccessUpdate(BaseModel):
    email: str
    role: str
    active: bool


@router.put("/access")
def change_access(update: AccessUpdate, actor: UserResponse = Depends(get_current_user)):
    from app.services.audit_logger import log_role_change
    from app.services.rbac_service import ALLOWED_ROLES

    if actor.role != "admin" or actor.email == update.email:
        raise HTTPException(403, "Another active administrator is required")
    if update.role not in ALLOWED_ROLES:
        raise HTTPException(400, "Unknown role")
    with get_connection() as conn:
        # Serialize access changes and recheck the actor under the same locks.
        conn.execute("LOCK TABLE users, user_roles IN SHARE ROW EXCLUSIVE MODE")
        accounts = conn.execute("""
            SELECT u.id, u.email, r.name FROM users u JOIN user_roles ur ON u.id = ur.user_id
            JOIN roles r ON r.id = ur.role_id WHERE u.is_active AND r.name = 'admin'
        """).fetchall()
        actor_id = next((row[0] for row in accounts if row[1] == actor.email), None)
        if actor_id is None:
            raise HTTPException(403, "Active administrator required")
        target = conn.execute("""
            SELECT u.id,r.name,u.is_active FROM users u JOIN user_roles ur ON u.id=ur.user_id
            JOIN roles r ON r.id=ur.role_id WHERE u.email=%s
            ORDER BY CASE r.name WHEN 'admin' THEN 1 WHEN 'placement_officer' THEN 2 ELSE 3 END,r.name LIMIT 1
        """, (update.email,)).fetchone()
        if not target:
            raise HTTPException(404, "Unknown account")
        if target[1] != update.role:
            role = conn.execute("SELECT id FROM roles WHERE name=%s", (update.role,)).fetchone()
            if role is None:
                raise HTTPException(400, "Role missing from database")
            conn.execute("DELETE FROM user_roles WHERE user_id=%s", (target[0],))
            conn.execute("INSERT INTO user_roles(user_id,role_id) VALUES(%s,%s)", (target[0], role[0]))
            log_role_change(conn, actor_id, target[0], target[1], update.role)
        if target[2] != update.active:
            conn.execute("""INSERT INTO account_status_audit_log
                (actor_user_id,target_user_id,old_active,new_active) VALUES(%s,%s,%s,%s)""",
                (actor_id,target[0],target[2],update.active))
        conn.execute("UPDATE users SET is_active=%s WHERE id=%s", (update.active,target[0]))
    return {"updated": True}
