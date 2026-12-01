"""Authentication and role-based authorization helpers."""

from functools import wraps
from flask import g, jsonify, session
from werkzeug.security import check_password_hash

from app.db import get_db


def load_logged_in_user() -> None:
    """Load the active authenticated user from Flask session into `flask.g`."""
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return
    row = get_db().execute(
        "SELECT id, username, full_name, role, designation, is_active FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if row and row["is_active"]:
        g.user = dict(row)
    else:
        g.user = None


def authenticate_user(username: str, password: str) -> dict | None:
    """Verify username, password, and active status; return user dict on success."""
    if not username or not password:
        return None
    row = get_db().execute(
        """
        SELECT id, username, password_hash, full_name, role, designation, is_active
        FROM users
        WHERE username = ?
        """,
        (username.strip().lower(),),
    ).fetchone()
    if row is None or not row["is_active"] or not check_password_hash(row["password_hash"], password):
        return None
    return {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
        "designation": row["designation"],
        "is_active": bool(row["is_active"]),
    }


def login_required(view):
    """Require an authenticated user for API routes."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("user") is None:
            return jsonify({"error": "Authentication required."}), 401
        return view(*args, **kwargs)
    return wrapped


def roles_required(*allowed_roles: str):
    """Require the authenticated user to hold one of `allowed_roles`."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = g.get("user")
            if user is None:
                return jsonify({"error": "Authentication required."}), 401
            if user["role"] not in allowed_roles:
                return jsonify({
                    "error": f"Forbidden: role '{user['role']}' is not authorized for this action."
                }), 403
            return view(*args, **kwargs)
        return wrapped
    return decorator
