from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from ..db import db_session, row_to_dict, utc_now
from ..security import (
    VALID_ROLES,
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
    write_audit_log,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & RBAC"])


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=2)
    role: str = "ANALYST"


class RoleUpdateRequest(BaseModel):
    role: str
    status: str | None = None


@router.post("/login")
def login(body: LoginRequest, request: Request):
    email = body.email.strip().lower()
    with db_session() as conn:
        user = row_to_dict(conn.execute("SELECT * FROM user_profiles WHERE email = ?", (email,)).fetchone())
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if user["status"] != "ACTIVE":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not active.")
    token = create_access_token(user)
    write_audit_log(user["id"], user["email"], "LOGIN", "user_profile", user["id"], {}, request)
    safe_user = {k: v for k, v in user.items() if k != "password_hash"}
    return {"token": token, "user": safe_user}


@router.post("/register", status_code=201)
def register(body: RegisterRequest, request: Request):
    email = body.email.strip().lower()
    assigned_role = body.role.upper()
    if assigned_role == "ADMIN":
        raise HTTPException(status_code=403, detail="Public self-registration as ADMIN is prohibited.")
    if assigned_role not in VALID_ROLES:
        assigned_role = "ANALYST"

    with db_session() as conn:
        existing = conn.execute("SELECT id FROM user_profiles WHERE email = ?", (email,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        uid = str(uuid.uuid4())
        now = utc_now()
        conn.execute(
            """
            INSERT INTO user_profiles (id, email, password_hash, full_name, role, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?, ?)
            """,
            (uid, email, hash_password(body.password), body.full_name.strip(), assigned_role, now, now),
        )
        user = row_to_dict(
            conn.execute(
                "SELECT id, email, full_name, role, status, created_at FROM user_profiles WHERE id = ?", (uid,)
            ).fetchone()
        )
    token = create_access_token(user)  # type: ignore[arg-type]
    write_audit_log(uid, email, "REGISTER", "user_profile", uid, {"role": assigned_role}, request)
    return {"token": token, "user": user}


@router.post("/guest", status_code=201)
def create_guest_session(request: Request):
    """Create an isolated open-access guest workspace session with no login required."""
    uid = str(uuid.uuid4())
    short = uid.split("-")[0]
    email = f"guest-{short}@public.semanticdq.local"
    now = utc_now()
    random_pw = hash_password(str(uuid.uuid4()))

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO user_profiles (id, email, password_hash, full_name, role, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'ANALYST', 'ACTIVE', ?, ?)
            """,
            (uid, email, random_pw, f"Public User ({short})", now, now),
        )
        user = row_to_dict(
            conn.execute(
                "SELECT id, email, full_name, role, status, created_at FROM user_profiles WHERE id = ?", (uid,)
            ).fetchone()
        )
    token = create_access_token(user)  # type: ignore[arg-type]
    write_audit_log(uid, email, "GUEST_SESSION", "user_profile", uid, {"open_access": True}, request)
    return {"token": token, "user": user}


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return {"user": user}


@router.get("/users")
def list_users(_admin: dict = Depends(require_roles({"ADMIN"}))):
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, email, full_name, role, status, created_at, updated_at FROM user_profiles ORDER BY created_at DESC"
        ).fetchall()
    return {"users": [dict(r) for r in rows]}


@router.patch("/users/{user_id}")
def update_user_role(
    user_id: str,
    body: RoleUpdateRequest,
    request: Request,
    admin: dict = Depends(require_roles({"ADMIN"})),
):
    role = body.role.upper()
    if role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role.")
    with db_session() as conn:
        target = row_to_dict(conn.execute("SELECT id, email FROM user_profiles WHERE id = ?", (user_id,)).fetchone())
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")
        conn.execute(
            "UPDATE user_profiles SET role = ?, status = COALESCE(?, status), updated_at = ? WHERE id = ?",
            (role, body.status, utc_now(), user_id),
        )
        updated = row_to_dict(
            conn.execute("SELECT id, email, full_name, role, status, created_at FROM user_profiles WHERE id = ?", (user_id,)).fetchone()
        )
    write_audit_log(admin["id"], admin["email"], "UPDATE_ROLE", "user_profile", user_id, {"role": role}, request)
    return {"user": updated}


@router.get("/audit-logs")
def get_audit_logs(user: dict = Depends(get_current_user)):
    with db_session() as conn:
        if user["role"] == "ADMIN":
            rows = conn.execute("SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT 200").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit_logs WHERE actor_id = ? ORDER BY created_at DESC LIMIT 200",
                (user["id"],),
            ).fetchall()
    return {"audit_logs": [dict(r) for r in rows]}
