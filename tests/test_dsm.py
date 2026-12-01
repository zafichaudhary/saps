"""Dedicated test suite for the DSM (Duty Station Manager) role."""

from tests.conftest import create_proforma_as_coordinator, login_as


def _advance_to_dsm(client, proforma_id: int):
    login_as(client, "AIRLINE")
    res = client.post(
        f"/api/proformas/{proforma_id}/airline-review",
        json={
            "airline_name": "Tariq Mahmood",
            "airline_signature": "Tariq M.",
            "airline_remarks": "0006 HRS DELAY DUE TO ATC",
        },
    )
    assert res.status_code == 200


def test_dsm_login_visibility_up_to_airline(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    _advance_to_dsm(client, proforma["id"])

    user = login_as(client, "DSM")
    assert user["role"] == "DSM"
    assert user["capabilities"]["can_create"] is False

    res = client.get(f"/api/proformas/{proforma['id']}")
    assert res.status_code == 200
    item = res.get_json()["proforma"]

    # Sees top + Coordinator + Airline
    assert item["coordinator_remarks"] == "ALL OF OPS NORMAL"
    assert item["airline_remarks"] == "0006 HRS DELAY DUE TO ATC"
    # DGM and GM remain masked
    assert item["dgm_remarks"] is None
    assert item["gm_remarks"] is None


def test_dsm_requires_paper_closing_form_confirmation_and_submits_review(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    _advance_to_dsm(client, proforma["id"])

    login_as(client, "DSM")

    # Without docs checked confirmation -> 400
    unchecked = client.post(
        f"/api/proformas/{proforma['id']}/dsm-review",
        json={
            "dsm_name": "Kamran Ali",
            "dsm_signature": "Kamran A.",
            "dsm_remarks": "DELAY VERIFIED",
            "dsm_docs_checked_satisfactory": False,
        },
    )
    assert unchecked.status_code == 400

    # Valid DSM review -> advances to PENDING_DGM
    res = client.post(
        f"/api/proformas/{proforma['id']}/dsm-review",
        json={
            "dsm_name": "Kamran Ali",
            "dsm_signature": "Kamran A.",
            "dsm_remarks": "ALL FLIGHT DOCS CHECKED; ATC DELAY CONFIRMED",
            "dsm_docs_checked_satisfactory": True,
        },
    )
    assert res.status_code == 200
    updated = res.get_json()["proforma"]
    assert updated["status"] == "PENDING_DGM"
    assert updated["dsm_name"] == "Kamran Ali"
    assert updated["dsm_docs_checked_satisfactory"] == 1
    assert updated["dsm_remarks"] == "ALL FLIGHT DOCS CHECKED; ATC DELAY CONFIRMED"
    assert updated["dsm_signed_at"] != ""


def test_dsm_cannot_review_before_airline_or_edit_forbidden_fields(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    login_as(client, "DSM")

    # Status is still PENDING_AIRLINE -> 409
    early = client.post(
        f"/api/proformas/{proforma['id']}/dsm-review",
        json={
            "dsm_name": "Kamran Ali",
            "dsm_signature": "Kamran A.",
            "dsm_remarks": "TOO EARLY",
            "dsm_docs_checked_satisfactory": True,
        },
    )
    assert early.status_code == 409

    # Cannot edit operational data or forge DGM fields
    assert client.patch(f"/api/proformas/{proforma['id']}", json={"bay": "02"}).status_code == 403
    _advance_to_dsm(client, proforma["id"])
    login_as(client, "DSM")
    bad = client.post(
        f"/api/proformas/{proforma['id']}/dsm-review",
        json={
            "dsm_name": "Kamran Ali",
            "dsm_signature": "Kamran A.",
            "dsm_remarks": "OK",
            "dsm_docs_checked_satisfactory": True,
            "dgm_remarks": "FORGED",
        },
    )
    assert bad.status_code == 403
