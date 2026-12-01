"""Dedicated test suite for the ADMIN role and user/password management."""

from tests.conftest import create_proforma_as_coordinator, login_as


def test_admin_login_lists_all_6_role_accounts(client):
    user = login_as(client, "ADMIN")
    assert user["role"] == "ADMIN"
    assert user["capabilities"]["can_manage_users"] is True
    assert user["capabilities"]["can_create"] is False

    res = client.get("/api/admin/users")
    assert res.status_code == 200
    users = res.get_json()["users"]
    roles = {u["role"] for u in users}
    assert roles == {"ADMIN", "COORDINATOR", "AIRLINE", "DSM", "DGM", "GM"}


def test_admin_creates_user_resets_password_and_toggles_active(client):
    login_as(client, "ADMIN")

    create_res = client.post(
        "/api/admin/users",
        json={
            "username": "coord_ali",
            "password": "StrongPass123",
            "full_name": "Ali Raza",
            "role": "COORDINATOR",
            "designation": "Shift Coordinator",
        },
    )
    assert create_res.status_code == 201
    created = create_res.get_json()["user"]
    assert created["username"] == "coord_ali"
    assert created["role"] == "COORDINATOR"
    assert created["is_active"] is True

    # New user can sign in immediately
    client.post("/api/auth/logout")
    login_res = client.post("/api/auth/login", json={"username": "coord_ali", "password": "StrongPass123"})
    assert login_res.status_code == 200

    # Admin resets password and disables user
    login_as(client, "ADMIN")
    patch_res = client.patch(
        f"/api/admin/users/{created['id']}",
        json={"password": "NewPassword456", "is_active": False},
    )
    assert patch_res.status_code == 200
    assert patch_res.get_json()["user"]["is_active"] is False

    # Disabled user cannot log in
    client.post("/api/auth/logout")
    blocked = client.post("/api/auth/login", json={"username": "coord_ali", "password": "NewPassword456"})
    assert blocked.status_code == 401

    # Re-enable and verify new password works
    login_as(client, "ADMIN")
    assert client.patch(f"/api/admin/users/{created['id']}", json={"is_active": True}).status_code == 200
    client.post("/api/auth/logout")
    ok = client.post("/api/auth/login", json={"username": "coord_ali", "password": "NewPassword456"})
    assert ok.status_code == 200


def test_admin_cannot_disable_or_demote_self_and_can_delete_proforma(client):
    proforma = create_proforma_as_coordinator(client, submit=False, overrides={"flight_no": "PF 555"})
    admin_user = login_as(client, "ADMIN")

    assert client.patch(f"/api/admin/users/{admin_user['id']}", json={"is_active": False}).status_code == 400
    assert client.patch(f"/api/admin/users/{admin_user['id']}", json={"role": "GM"}).status_code == 400

    # Admin sees draft and can delete proforma
    list_res = client.get("/api/proformas")
    assert any(p["id"] == proforma["id"] for p in list_res.get_json()["proformas"])
    assert client.delete(f"/api/proformas/{proforma['id']}").status_code == 200
    assert client.get(f"/api/proformas/{proforma['id']}").status_code == 404


def test_non_admin_roles_cannot_access_admin_endpoints(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    for role in ("COORDINATOR", "AIRLINE", "DSM", "DGM", "GM"):
        login_as(client, role)
        assert client.get("/api/admin/users").status_code == 403
        assert client.post("/api/admin/users", json={}).status_code == 403
        assert client.delete(f"/api/proformas/{proforma['id']}").status_code == 403
