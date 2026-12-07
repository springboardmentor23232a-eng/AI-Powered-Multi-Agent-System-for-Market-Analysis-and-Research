from dataclasses import dataclass, field
from typing import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer

from . import database
from .repositories import audit_repo, user_repo
from .security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)
CLEARANCE_LEVELS = {
    "Public": 0,
    "Internal": 1,
    "Confidential": 2,
    "Restricted": 3,
}


@dataclass
class CurrentUser:
    id: int
    username: str
    email: str
    full_name: str
    status: str
    roles: list[str] = field(default_factory=list)
    permissions: set[str] = field(default_factory=set)
    clearance_level: str | None = None

    @property
    def is_admin(self) -> bool:
        return "administrator" in self.roles

    def has_permission(self, code: str) -> bool:
        return self.is_admin or code in self.permissions

    def has_any_permission(self, codes: tuple[str, ...]) -> bool:
        return self.is_admin or any(c in self.permissions for c in codes)


def get_db():
    conn = database.get_connection()
    try:
        yield conn
    finally:
        database.put_connection(conn)


def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    conn=Depends(get_db),
) -> CurrentUser:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise credentials_exc
    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exc
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise credentials_exc

    row = user_repo.get_user_auth_profile(conn, user_id)
    if row is None or row["status"] != "active":
        raise credentials_exc

    return CurrentUser(
        id=row["id"],
        username=row["username"],
        email=row["email"],
        full_name=row["full_name"],
        status=row["status"],
        roles=row["roles"],
        permissions=set(row["permissions"]),
        clearance_level=row["clearance_level"],
    )


def require_permissions(*codes: str):
    """Dependency factory: user must hold at least one of the given permission codes."""

    def checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not user.has_any_permission(codes):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return user

    return checker


def require_resource_access(
    resource_key: str | Callable[[CurrentUser], str],
    *permission_codes: str,
):
    """Require the existing RBAC permission and sufficient clearance."""

    def checker(
        request: Request,
        user: CurrentUser = Depends(get_current_user),
        conn=Depends(get_db),
    ) -> CurrentUser:
        key = resource_key(user) if callable(resource_key) else resource_key
        forwarded_for = request.headers.get("x-forwarded-for")
        client_ip = (
            forwarded_for.split(",")[0].strip()
            if forwarded_for
            else request.client.host if request.client else None
        )

        if permission_codes and not user.has_any_permission(permission_codes):
            audit_repo.log_event(
                conn,
                actor_user_id=user.id,
                action="security.access_denied",
                target_type="security_resource",
                target_id=key,
                status="failure",
                details={
                    "required_permissions": list(permission_codes),
                    "reason": "insufficient_permission",
                },
                ip_address=client_ip,
            )
            conn.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT classification
                FROM security_resource_classifications
                WHERE resource_key = %s
                """,
                (key,),
            )
            row = cur.fetchone()

        required_level = row["classification"] if row else None
        user_level = user.clearance_level
        allowed = (
            required_level in CLEARANCE_LEVELS
            and user_level in CLEARANCE_LEVELS
            and CLEARANCE_LEVELS[user_level] >= CLEARANCE_LEVELS[required_level]
        )
        if not allowed:
            audit_repo.log_event(
                conn,
                actor_user_id=user.id,
                action="security.clearance_access_denied",
                target_type="security_resource",
                target_id=key,
                status="failure",
                details={
                    "required_classification": required_level,
                    "user_clearance": user_level,
                    "reason": (
                        "unclassified_resource" if row is None
                        else "insufficient_clearance"
                    ),
                },
                ip_address=client_ip,
            )
            conn.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient clearance for this resource",
            )
        return user

    return checker
