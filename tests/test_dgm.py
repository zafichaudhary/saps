"""Dedicated test suite for the DGM (Deputy General Manager) role."""

from tests.conftest import create_proforma_as_coordinator, login_as


def _advance_to_dgm(client, proforma_id: int):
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
            "dsm_remarks": "DOCS VERIFIED",
            "dsm_docs_checked_satisfactory": True,
        },
    ).status_code == 200


def test_dgm_login_visibility_up_to_dsm_and_masks_gm(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    _advance_to_dgm(client, proforma["id"])

    user = login_as(client, "DGM")
    assert user["role"] == "DGM"
    assert user["capabilities"]["can_create"] is False

    res = client.get(f"/api/proformas/{proforma['id']}")
    assert res.status_code == 200
    item = res.get_json()["proforma"]

    assert item["coordinator_remarks"] == "ALL OF OPS NORMAL"
    assert item["airline_remarks"] == "0006 HRS DELAY DUE TO ATC"
    assert item["dsm_remarks"] == "DOCS VERIFIED"
    assert item["gm_remarks"] is None


def test_dgm_submits_remarks_and_forwards_to_gm(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    _advance_to_dgm(client, proforma["id"])

    login_as(client, "DGM")
    res = client.post(
        f"/api/proformas/{proforma['id']}/dgm-review",
        json={
            "dgm_name": "Imran Qureshi",
            "dgm_signature": "Imran Q.",
            "dgm_remarks": "REVIEWED AND FORWARDED TO GM",
        },
    )
    assert res.status_code == 200
    updated = res.get_json()["proforma"]
    assert updated["status"] == "AWAITING_GM"
    assert updated["dgm_name"] == "Imran Qureshi"
    assert updated["dgm_signature"] == "Imran Q."
    assert updated["dgm_remarks"] == "REVIEWED AND FORWARDED TO GM"
    assert updated["dgm_signed_at"] != ""


def test_dgm_cannot_review_out_of_order_or_edit_other_sections(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    login_as(client, "DGM")

    # Cannot submit before DSM stage -> 409
    early = client.post(
        f"/api/proformas/{proforma['id']}/dgm-review",
        json={
            "dgm_name": "Imran Qureshi",
            "dgm_signature": "Imran Q.",
            "dgm_remarks": "EARLY",
        },
    )
    assert early.status_code == 409

    # Cannot patch operational fields or forge GM remarks
    assert client.patch(f"/api/proformas/{proforma['id']}", json={"flight_no": "XX 000"}).status_code == 403

    _advance_to_dgm(client, proforma["id"])
    login_as(client, "DGM")
    bad = client.post(
        f"/api/proformas/{proforma['id']}/dgm-review",
        json={
            "dgm_name": "Imran Qureshi",
            "dgm_signature": "Imran Q.",
            "dgm_remarks": "OK",
            "gm_remarks": "FORGED GM",
        },
    )
    assert bad.status_code == 403
