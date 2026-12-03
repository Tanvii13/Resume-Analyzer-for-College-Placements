
"""
Role-based access control dependencies for Sprint 4 and Sprint 6.

Allows authorized staff, career counselors, and administrators
to access protected backend functionality.
"""

from fastapi import Depends, HTTPException, status

from app.routers.auth import UserResponse, get_current_user


# Roles permitted to inspect and review student information.
AUTHORIZED_STAFF_ROLES = {
    "admin",
    "placement_officer",
    "career_counselor",
}


def require_staff_or_counselor(
    current_user: UserResponse = Depends(get_current_user),
) -> UserResponse:
    """
    Allow only placement officers and career counselors.
    """

    normalized_role = (current_user.role or "").strip().lower()

    if normalized_role not in AUTHORIZED_STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Access forbidden: Placement staff or "
                "career counselor role required."
            ),
        )

    return current_user


def require_career_counselor(
    current_user: UserResponse = Depends(get_current_user),
) -> UserResponse:
    """
    Allow only career counselors to submit formal resume reviews.
    """

    normalized_role = (current_user.role or "").strip().lower()

    if normalized_role != "career_counselor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only career counselors can submit resume reviews.",
        )

    return current_user


def require_admin(
    current_user: UserResponse = Depends(get_current_user),
) -> UserResponse:
    """
    Allow only administrators to access admin-only functionality.
    """

    normalized_role = (current_user.role or "").strip().lower()

    if normalized_role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: Administrator role required.",
        )

    return current_user


def require_role(*allowed_roles: str):
    """
    Create a dependency that allows users with any specified role.
    """

    normalized_roles = {
        role.strip().lower()
        for role in allowed_roles
        if isinstance(role, str) and role.strip()
    }

    if not normalized_roles:
        raise ValueError("At least one valid role must be specified.")

    def role_checker(
        current_user: UserResponse = Depends(get_current_user),
    ) -> UserResponse:
        user_role = (current_user.role or "").strip().lower()

        if user_role not in normalized_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access forbidden: Insufficient permissions.",
            )

        return current_user

    return role_checker
