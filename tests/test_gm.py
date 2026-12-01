"""Dedicated test suite for the GM (General Manager) role."""

from tests.conftest import create_proforma_as_coordinator, login_as


def _advance_to_gm(client, proforma_id: int):
    login_as(client, "AIRLINE")
    assert client.post(
        f"/api/proformas/{proforma_id}/airline-review",
        json={
            "airline_name": "Tariq Mahmood",
            "airline_signature": "Tariq M.",
            "airline_remarks": "0006 HRS DELAY DUE TO ATC",
        },
    ).status_code == 200

    login_as(client, "DSM")
    assert client.post(
        f"/api/proformas/{proforma_id}/dsm-review",
        json={
            "dsm_name": "Kamran Ali",
            "dsm_signature": "Kamran A.",
            "dsm_remarks": "DOCS CHECKED AND SATISFACTORY",
            "dsm_docs_checked_satisfactory": True,
        },
    ).status_code == 200

    login_as(client, "DGM")
    assert client.post(
        f"/api/proformas/{proforma_id}/dgm-review",
        json={
            "dgm_name": "Imran Qureshi",
            "dgm_signature": "Imran Q.",
            "dgm_remarks": "DGM CONCURS",
        },
    ).status_code == 200


def test_gm_sees_everything_including_drafts_and_all_sections(client):
    draft = create_proforma_as_coordinator(client, submit=False, overrides={"flight_no": "PF 901"})
    submitted = create_proforma_as_coordinator(client, submit=True, overrides={"flight_no": "PF 902"})
    _advance_to_gm(client, submitted["id"])

    user = login_as(client, "GM")
    assert user["role"] == "GM"
    assert user["capabilities"]["can_view_drafts"] is True
    assert user["capabilities"]["can_create"] is False

    list_res = client.get("/api/proformas")
    assert list_res.status_code == 200
    flight_nos = {p["flight_no"] for p in list_res.get_json()["proformas"]}
    assert "PF 901" in flight_nos
    assert "PF 902" in flight_nos

    detail = client.get(f"/api/proformas/{submitted['id']}").get_json()["proforma"]
    assert detail["coordinator_remarks"] == "ALL OF OPS NORMAL"
    assert detail["airline_remarks"] == "0006 HRS DELAY DUE TO ATC"
    assert detail["dsm_remarks"] == "DOCS CHECKED AND SATISFACTORY"
    assert detail["dgm_remarks"] == "DGM CONCURS"
    assert detail["gm_remarks"] == ""

    # GM cannot review a DRAFT -> 409
    draft_review = client.post(
        f"/api/proformas/{draft['id']}/gm-review",
        json={"gm_remarks": "CANNOT REVIEW DRAFT"},
    )
    assert draft_review.status_code == 409


def test_gm_can_add_remarks_and_finalize_proforma(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    _advance_to_gm(client, proforma["id"])

    login_as(client, "GM")
    res = client.post(
        f"/api/proformas/{proforma['id']}/gm-review",
        json={
            "gm_name": "Salman Khan",
            "gm_signature": "Salman Khan",
            "gm_remarks": "NOTED BY GENERAL MANAGER. APPROVED FOR ARCHIVE.",
        },
    )
    assert res.status_code == 200
    closed = res.get_json()["proforma"]
    assert closed["status"] == "CLOSED"
    assert closed["gm_remarks"] == "NOTED BY GENERAL MANAGER. APPROVED FOR ARCHIVE."
    assert closed["gm_signed_at"] != ""


def test_gm_cannot_modify_operational_fields_or_other_roles_sections(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    _advance_to_gm(client, proforma["id"])

    login_as(client, "GM")
    assert client.patch(f"/api/proformas/{proforma['id']}", json={"bay": "01"}).status_code == 403
    assert client.post("/api/proformas", json={"flight_no": "PF 999", "flight_date": "09 NOV 2026"}).status_code == 403

    bad = client.post(
        f"/api/proformas/{proforma['id']}/gm-review",
        json={
            "gm_remarks": "VALID",
            "dgm_remarks": "TAMPERED",
        },
    )
    assert bad.status_code == 403
