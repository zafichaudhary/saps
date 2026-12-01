"""HTTP UI and REST API routes for SAPS Flight Coordination Proforma."""

from flask import Blueprint, g, jsonify, render_template, request, session
from werkzeug.security import generate_password_hash

from app.auth import authenticate_user, login_required, roles_required
from app.db import get_db, utc_now_iso
from app.proforma_schema import (
    AIRLINE_EDITABLE_FIELDS,
    ALL_COORDINATOR_EDITABLE_FIELDS,
    DGM_EDITABLE_FIELDS,
    DSM_EDITABLE_FIELDS,
    GM_EDITABLE_FIELDS,
    ROLES,
    ROLE_VISIBLE_SECTIONS,
    STATUS_AWAITING_GM,
    STATUS_CLOSED,
    STATUS_DRAFT,
    STATUS_PENDING_AIRLINE,
    STATUS_PENDING_DGM,
    STATUS_PENDING_DSM,
    sanitize_proforma_for_role,
)

ui_bp = Blueprint("ui", __name__)
api_bp = Blueprint("api", __name__, url_prefix="/api")

ROLE_CAPABILITIES = {
    "ADMIN": {
        "can_create": False,
        "can_edit_operational": False,
        "editable_section": None,
        "can_view_drafts": True,
        "can_manage_users": True,
        "can_delete_proforma": True,
        "pending_status": None,
    },
    "COORDINATOR": {
        "can_create": True,
        "can_edit_operational": True,
        "editable_section": "coordinator",
        "can_view_drafts": True,
        "can_manage_users": False,
        "can_delete_proforma": False,
        "pending_status": STATUS_DRAFT,
    },
    "AIRLINE": {
        "can_create": False,
        "can_edit_operational": False,
        "editable_section": "airline",
        "can_view_drafts": False,
        "can_manage_users": False,
        "can_delete_proforma": False,
        "pending_status": STATUS_PENDING_AIRLINE,
    },
    "DSM": {
        "can_create": False,
        "can_edit_operational": False,
        "editable_section": "dsm",
        "can_view_drafts": False,
        "can_manage_users": False,
        "can_delete_proforma": False,
        "pending_status": STATUS_PENDING_DSM,
    },
    "DGM": {
        "can_create": False,
        "can_edit_operational": False,
        "editable_section": "dgm",
        "can_view_drafts": False,
        "can_manage_users": False,
        "can_delete_proforma": False,
        "pending_status": STATUS_PENDING_DGM,
    },
    "GM": {
        "can_create": False,
        "can_edit_operational": False,
        "editable_section": "gm",
        "can_view_drafts": True,
        "can_manage_users": False,
        "can_delete_proforma": False,
        "pending_status": STATUS_AWAITING_GM,
    },
}

ROLE_LOG_VISIBILITY = {
    "ADMIN": {"ADMIN", "COORDINATOR", "AIRLINE", "DSM", "DGM", "GM"},
    "COORDINATOR": {"COORDINATOR", "AIRLINE", "DSM", "DGM", "GM"},
    "AIRLINE": {"COORDINATOR", "AIRLINE"},
    "DSM": {"COORDINATOR", "AIRLINE", "DSM"},
    "DGM": {"COORDINATOR", "AIRLINE", "DSM", "DGM"},
    "GM": {"COORDINATOR", "AIRLINE", "DSM", "DGM", "GM"},
}


def _record_audit(proforma_id: int, action: str, details: str) -> None:
    """Insert an audit log row for the current authenticated user."""
    user = g.user
    get_db().execute(
        """
        INSERT INTO audit_logs (proforma_id, actor_user_id, actor_username, actor_role, action, details, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (proforma_id, user["id"], user["username"], user["role"], action, details, utc_now_iso()),
    )


def _get_proforma_row(proforma_id: int) -> dict | None:
    """Fetch a raw proforma row by ID or return None."""
    row = get_db().execute("SELECT * FROM proformas WHERE id = ?", (proforma_id,)).fetchone()
    return dict(row) if row else None


def _get_json_payload() -> dict | None:
    """Parse JSON object payload safely."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def _find_forbidden_fields(payload: dict, allowed_fields: tuple[str, ...], extra_allowed: set[str] | None = None) -> list[str]:
    """Return sorted list of keys in payload not permitted for the caller."""
    allowed = set(allowed_fields)
    if extra_allowed:
        allowed.update(extra_allowed)
    return sorted(key for key in payload.keys() if key not in allowed)


def _clean_text(value) -> str:
    """Normalize incoming text values to trimmed strings."""
    if value is None:
        return ""
    return str(value).strip()


def _user_response(user: dict) -> dict:
    """Build consistent user + capability payload for UI/API consumers."""
    role = user["role"]
    return {
        **user,
        "capabilities": ROLE_CAPABILITIES[role],
        "visible_sections": sorted(ROLE_VISIBLE_SECTIONS[role]),
    }


def _submit_signoff_review(
    proforma_id: int,
    role: str,
    allowed_fields: tuple[str, ...],
    required_status: str | None,
    next_status: str | None,
    prefix: str,
    require_name_sig: bool = True,
    require_docs_checked: bool = False,
):
    """Shared handler for Airline, DSM, DGM, and GM remark/sign-off submissions."""
    payload = _get_json_payload()
    if payload is None:
        return jsonify({"error": "Invalid JSON body."}), 400

    extra_allowed = {"close_proforma"} if role == "GM" else set()
    forbidden = _find_forbidden_fields(payload, allowed_fields, extra_allowed=extra_allowed)
    if forbidden:
        return jsonify({
            "error": f"Forbidden fields for role {role}: {', '.join(forbidden)}",
            "forbidden_fields": forbidden,
        }), 403

    row = _get_proforma_row(proforma_id)
    if row is None:
        return jsonify({"error": "Proforma not found."}), 404

    if row["status"] == STATUS_DRAFT:
        return jsonify({"error": "Proforma is still a draft and has not been submitted by Coordinator."}), 409

    if required_status is not None and row["status"] != required_status:
        return jsonify({
            "error": f"Proforma is at status '{row['status']}', expected '{required_status}' for {role} review."
        }), 409

    name_val = _clean_text(payload.get(f"{prefix}_name"))
    sig_val = _clean_text(payload.get(f"{prefix}_signature"))
    remarks_val = _clean_text(payload.get(f"{prefix}_remarks"))

    if require_name_sig and (not name_val or not sig_val):
        return jsonify({"error": f"{role} name and signature are required."}), 400
    if not remarks_val:
        return jsonify({"error": f"Remarks of {role} are required."}), 400

    updates = {
        f"{prefix}_remarks": remarks_val,
        f"{prefix}_signed_at": utc_now_iso(),
        "updated_at": utc_now_iso(),
    }
    if name_val or f"{prefix}_name" in payload:
        updates[f"{prefix}_name"] = name_val
    if sig_val or f"{prefix}_signature" in payload:
        updates[f"{prefix}_signature"] = sig_val

    if require_docs_checked:
        checked = bool(payload.get("dsm_docs_checked_satisfactory"))
        if not checked:
            return jsonify({
                "error": "DSM must confirm that all flight documents including Paper Closing Form were checked and found satisfactory."
            }), 400
        updates["dsm_docs_checked_satisfactory"] = 1

    if role == "GM":
        if row["status"] == STATUS_AWAITING_GM or payload.get("close_proforma"):
            updates["status"] = STATUS_CLOSED
    elif next_status is not None:
        updates["status"] = next_status

    db = get_db()
    set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
    db.execute(
        f"UPDATE proformas SET {set_clause} WHERE id = ?",
        (*updates.values(), proforma_id),
    )
    _record_audit(
        proforma_id,
        f"{role}_REVIEW_SUBMITTED",
        f"{role} submitted remarks/sign-off for flight {row['flight_no']}.",
    )
    db.commit()

    updated = _get_proforma_row(proforma_id)
    return jsonify({"proforma": sanitize_proforma_for_role(updated, role)}), 200


@ui_bp.route("/")
def index():
    """Render the single-page Flight Coordination Proforma application."""
    return render_template("index.html")


@api_bp.route("/health", methods=["GET"])
def health():
    """Healthcheck endpoint reporting connected database engine."""
    db = get_db()
    db.scalar("SELECT 1")
    return jsonify({"status": "ok", "database": "postgres" if db.is_postgres else "sqlite"}), 200


@api_bp.route("/auth/login", methods=["POST"])
def login():
    """Authenticate a user by username and password."""
    payload = _get_json_payload()
    if payload is None:
        return jsonify({"error": "Invalid JSON body."}), 400

    username = _clean_text(payload.get("username"))
    password = payload.get("password") or ""
    user = authenticate_user(username, password)
    if user is None:
        return jsonify({"error": "Invalid username or password."}), 401

    session.clear()
    session["user_id"] = user["id"]
    return jsonify({"user": _user_response(user)}), 200


@api_bp.route("/auth/logout", methods=["POST"])
def logout():
    """Clear current user session."""
    session.clear()
    return jsonify({"message": "Logged out."}), 200


@api_bp.route("/auth/me", methods=["GET"])
def me():
    """Return currently signed-in user info or 401."""
    if g.get("user") is None:
        return jsonify({"user": None}), 401
    return jsonify({"user": _user_response(g.user)}), 200


@api_bp.route("/proformas", methods=["GET"])
@login_required
def list_proformas():
    """List proformas accessible to the current user's role."""
    role = g.user["role"]
    db = get_db()

    clauses = []
    params = []

    if not ROLE_CAPABILITIES[role]["can_view_drafts"]:
        clauses.append("status != ?")
        params.append(STATUS_DRAFT)

    status_filter = _clean_text(request.args.get("status"))
    if status_filter:
        clauses.append("status = ?")
        params.append(status_filter)

    search = _clean_text(request.args.get("search"))
    if search:
        like_term = f"%{search}%"
        clauses.append("(flight_no LIKE ? OR ac_reg LIKE ? OR routing LIKE ? OR flight_date LIKE ?)")
        params.extend([like_term, like_term, like_term, like_term])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = db.execute(
        f"SELECT * FROM proformas {where_sql} ORDER BY id DESC",
        params,
    ).fetchall()

    items = [sanitize_proforma_for_role(dict(row), role) for row in rows]
    return jsonify({"proformas": items}), 200


@api_bp.route("/proformas/<int:proforma_id>", methods=["GET"])
@login_required
def get_proforma(proforma_id: int):
    """Retrieve a single proforma with role-scoped sections and audit logs."""
    role = g.user["role"]
    row = _get_proforma_row(proforma_id)
    if row is None:
        return jsonify({"error": "Proforma not found."}), 404

    if row["status"] == STATUS_DRAFT and not ROLE_CAPABILITIES[role]["can_view_drafts"]:
        return jsonify({"error": "Forbidden: draft proformas are only visible to Coordinator and GM."}), 403

    allowed_log_roles = ROLE_LOG_VISIBILITY[role]
    placeholders = ", ".join("?" for _ in allowed_log_roles)
    logs = get_db().execute(
        f"""
        SELECT id, actor_username, actor_role, action, details, created_at
        FROM audit_logs
        WHERE proforma_id = ? AND actor_role IN ({placeholders})
        ORDER BY id ASC
        """,
        (proforma_id, *allowed_log_roles),
    ).fetchall()

    return jsonify({
        "proforma": sanitize_proforma_for_role(row, role),
        "audit_logs": [dict(entry) for entry in logs],
    }), 200


@api_bp.route("/proformas", methods=["POST"])
@roles_required("COORDINATOR")
def create_proforma():
    """Create a new Flight Coordination Proforma (Coordinator only)."""
    payload = _get_json_payload()
    if payload is None:
        return jsonify({"error": "Invalid JSON body."}), 400

    forbidden = _find_forbidden_fields(payload, ALL_COORDINATOR_EDITABLE_FIELDS, extra_allowed={"submit"})
    if forbidden:
        return jsonify({
            "error": f"Coordinator cannot set sign-off fields for other roles: {', '.join(forbidden)}",
            "forbidden_fields": forbidden,
        }), 403

    flight_no = _clean_text(payload.get("flight_no"))
    flight_date = _clean_text(payload.get("flight_date"))
    if not flight_no or not flight_date:
        return jsonify({"error": "Flight No and Date are required."}), 400

    submit = bool(payload.get("submit", True))
    status = STATUS_PENDING_AIRLINE if submit else STATUS_DRAFT
    now = utc_now_iso()

    columns_values = {
        "status": status,
        "created_by_user_id": g.user["id"],
        "created_at": now,
        "updated_at": now,
        "station": _clean_text(payload.get("station")) or "ISLAMABAD",
        "rec_no": _clean_text(payload.get("rec_no")) or "SAPS/ISB/OPS/TFC/F/006",
        "rev_no": _clean_text(payload.get("rev_no")) or "00",
        "rev_date": _clean_text(payload.get("rev_date")),
        "page_no": _clean_text(payload.get("page_no")) or "01 OF 01",
    }

    for field in ALL_COORDINATOR_EDITABLE_FIELDS:
        if field not in columns_values:
            columns_values[field] = _clean_text(payload.get(field))

    if submit and (columns_values["coordinator_name"] or columns_values["coordinator_signature"] or columns_values["coordinator_remarks"]):
        columns_values["coordinator_signed_at"] = now

    db = get_db()
    proforma_id = db.insert_row("proformas", columns_values)
    action = "CREATED_AND_SUBMITTED" if submit else "CREATED_DRAFT"
    _record_audit(
        proforma_id,
        action,
        f"Coordinator created proforma for {flight_no} ({status}).",
    )
    db.commit()

    created = _get_proforma_row(proforma_id)
    return jsonify({"proforma": sanitize_proforma_for_role(created, "COORDINATOR")}), 201


@api_bp.route("/proformas/<int:proforma_id>", methods=["PATCH"])
@roles_required("COORDINATOR")
def update_proforma_coordinator(proforma_id: int):
    """Update operational fields or Coordinator sign-off on an existing proforma."""
    payload = _get_json_payload()
    if payload is None:
        return jsonify({"error": "Invalid JSON body."}), 400

    forbidden = _find_forbidden_fields(payload, ALL_COORDINATOR_EDITABLE_FIELDS, extra_allowed={"submit"})
    if forbidden:
        return jsonify({
            "error": f"Coordinator cannot modify other roles' sections: {', '.join(forbidden)}",
            "forbidden_fields": forbidden,
        }), 403

    row = _get_proforma_row(proforma_id)
    if row is None:
        return jsonify({"error": "Proforma not found."}), 404

    updates = {}
    for field in ALL_COORDINATOR_EDITABLE_FIELDS:
        if field in payload:
            updates[field] = _clean_text(payload.get(field))

    new_flight_no = updates.get("flight_no", row["flight_no"])
    new_flight_date = updates.get("flight_date", row["flight_date"])
    if not _clean_text(new_flight_no) or not _clean_text(new_flight_date):
        return jsonify({"error": "Flight No and Date cannot be empty."}), 400

    now = utc_now_iso()
    if payload.get("submit") is True and row["status"] == STATUS_DRAFT:
        updates["status"] = STATUS_PENDING_AIRLINE

    if any(k in updates for k in ("coordinator_name", "coordinator_signature", "coordinator_remarks")):
        updates["coordinator_signed_at"] = now

    if not updates:
        return jsonify({"proforma": sanitize_proforma_for_role(row, "COORDINATOR")}), 200

    updates["updated_at"] = now
    db = get_db()
    set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
    db.execute(
        f"UPDATE proformas SET {set_clause} WHERE id = ?",
        (*updates.values(), proforma_id),
    )
    _record_audit(
        proforma_id,
        "COORDINATOR_UPDATED",
        f"Coordinator updated {len(updates) - 1} field(s) on {new_flight_no}.",
    )
    db.commit()

    updated = _get_proforma_row(proforma_id)
    return jsonify({"proforma": sanitize_proforma_for_role(updated, "COORDINATOR")}), 200


@api_bp.route("/proformas/<int:proforma_id>/airline-review", methods=["POST"])
@roles_required("AIRLINE")
def submit_airline_review(proforma_id: int):
    """Airline logs Name, Signature, and Airline Remarks/Feedback (including delay reason)."""
    return _submit_signoff_review(
        proforma_id=proforma_id,
        role="AIRLINE",
        allowed_fields=AIRLINE_EDITABLE_FIELDS,
        required_status=STATUS_PENDING_AIRLINE,
        next_status=STATUS_PENDING_DSM,
        prefix="airline",
        require_name_sig=True,
        require_docs_checked=False,
    )


@api_bp.route("/proformas/<int:proforma_id>/dsm-review", methods=["POST"])
@roles_required("DSM")
def submit_dsm_review(proforma_id: int):
    """DSM checks flight documents & Paper Closing Form and records Name, Signature, Remarks."""
    return _submit_signoff_review(
        proforma_id=proforma_id,
        role="DSM",
        allowed_fields=DSM_EDITABLE_FIELDS,
        required_status=STATUS_PENDING_DSM,
        next_status=STATUS_PENDING_DGM,
        prefix="dsm",
        require_name_sig=True,
        require_docs_checked=True,
    )


@api_bp.route("/proformas/<int:proforma_id>/dgm-review", methods=["POST"])
@roles_required("DGM")
def submit_dgm_review(proforma_id: int):
    """DGM records Name, Signature, and Remarks."""
    return _submit_signoff_review(
        proforma_id=proforma_id,
        role="DGM",
        allowed_fields=DGM_EDITABLE_FIELDS,
        required_status=STATUS_PENDING_DGM,
        next_status=STATUS_AWAITING_GM,
        prefix="dgm",
        require_name_sig=True,
        require_docs_checked=False,
    )


@api_bp.route("/proformas/<int:proforma_id>/gm-review", methods=["POST"])
@roles_required("GM")
def submit_gm_review(proforma_id: int):
    """General Manager views all data and optionally adds/updates GM Remarks."""
    return _submit_signoff_review(
        proforma_id=proforma_id,
        role="GM",
        allowed_fields=GM_EDITABLE_FIELDS,
        required_status=None,
        next_status=None,
        prefix="gm",
        require_name_sig=False,
        require_docs_checked=False,
    )


@api_bp.route("/proformas/<int:proforma_id>", methods=["DELETE"])
@roles_required("ADMIN")
def delete_proforma(proforma_id: int):
    """Delete a proforma (Admin only)."""
    row = _get_proforma_row(proforma_id)
    if row is None:
        return jsonify({"error": "Proforma not found."}), 404
    db = get_db()
    db.execute("DELETE FROM proformas WHERE id = ?", (proforma_id,))
    db.commit()
    return jsonify({"message": f"Proforma {row['flight_no']} deleted."}), 200


@api_bp.route("/admin/users", methods=["GET"])
@roles_required("ADMIN")
def admin_list_users():
    """List all user accounts (Admin only)."""
    rows = get_db().execute(
        "SELECT id, username, full_name, role, designation, is_active, created_at FROM users ORDER BY id ASC"
    ).fetchall()
    users = [{**dict(r), "is_active": bool(r["is_active"])} for r in rows]
    return jsonify({"users": users}), 200


@api_bp.route("/admin/users", methods=["POST"])
@roles_required("ADMIN")
def admin_create_user():
    """Create a new user account with role and password (Admin only)."""
    payload = _get_json_payload()
    if payload is None:
        return jsonify({"error": "Invalid JSON body."}), 400

    username = _clean_text(payload.get("username")).lower()
    password = payload.get("password") or ""
    full_name = _clean_text(payload.get("full_name"))
    role = _clean_text(payload.get("role")).upper()
    designation = _clean_text(payload.get("designation"))

    if not username or len(username) < 3 or " " in username:
        return jsonify({"error": "Username must be at least 3 characters without spaces."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if not full_name:
        return jsonify({"error": "Full name is required."}), 400
    if role not in ROLES:
        return jsonify({"error": f"Invalid role. Allowed roles: {', '.join(ROLES)}"}), 400

    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if existing is not None:
        return jsonify({"error": f"Username '{username}' already exists."}), 409

    user_id = db.insert_row(
        "users",
        {
            "username": username,
            "password_hash": generate_password_hash(password),
            "full_name": full_name,
            "role": role,
            "designation": designation or role,
            "is_active": 1,
            "created_at": utc_now_iso(),
        },
    )
    db.commit()
    created = db.execute(
        "SELECT id, username, full_name, role, designation, is_active, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    return jsonify({"user": {**dict(created), "is_active": bool(created["is_active"])}}), 201


@api_bp.route("/admin/users/<int:user_id>", methods=["PATCH"])
@roles_required("ADMIN")
def admin_update_user(user_id: int):
    """Update user profile, role, active state, or reset password (Admin only)."""
    payload = _get_json_payload()
    if payload is None:
        return jsonify({"error": "Invalid JSON body."}), 400

    db = get_db()
    row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        return jsonify({"error": "User not found."}), 404

    updates = {}
    if "full_name" in payload:
        full_name = _clean_text(payload.get("full_name"))
        if not full_name:
            return jsonify({"error": "Full name cannot be empty."}), 400
        updates["full_name"] = full_name

    if "designation" in payload:
        updates["designation"] = _clean_text(payload.get("designation")) or row["role"]

    if "role" in payload:
        new_role = _clean_text(payload.get("role")).upper()
        if new_role not in ROLES:
            return jsonify({"error": f"Invalid role. Allowed roles: {', '.join(ROLES)}"}), 400
        if user_id == g.user["id"] and new_role != "ADMIN":
            return jsonify({"error": "Admin cannot demote their own active account."}), 400
        updates["role"] = new_role

    if "is_active" in payload:
        active = bool(payload.get("is_active"))
        if user_id == g.user["id"] and not active:
            return jsonify({"error": "Admin cannot deactivate their own active account."}), 400
        updates["is_active"] = 1 if active else 0

    if "password" in payload and payload.get("password"):
        new_pw = str(payload.get("password"))
        if len(new_pw) < 6:
            return jsonify({"error": "Password must be at least 6 characters."}), 400
        updates["password_hash"] = generate_password_hash(new_pw)

    if updates:
        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        db.execute(f"UPDATE users SET {set_clause} WHERE id = ?", (*updates.values(), user_id))
        db.commit()

    updated = db.execute(
        "SELECT id, username, full_name, role, designation, is_active, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    return jsonify({"user": {**dict(updated), "is_active": bool(updated["is_active"])}}), 200

