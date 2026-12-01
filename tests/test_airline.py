"""Dedicated test suite for the AIRLINE role."""

from tests.conftest import create_proforma_as_coordinator, login_as


def test_airline_login_and_visibility_scope(client):
    draft = create_proforma_as_coordinator(client, submit=False, overrides={"flight_no": "PF 801"})
    submitted = create_proforma_as_coordinator(client, submit=True, overrides={"flight_no": "PF 802"})

    user = login_as(client, "AIRLINE")
    assert user["role"] == "AIRLINE"
    assert user["capabilities"]["can_create"] is False
    assert user["capabilities"]["can_view_drafts"] is False

    # Draft must NOT appear in list and must return 403 if directly requested
    list_res = client.get("/api/proformas")
    assert list_res.status_code == 200
    flight_nos = {item["flight_no"] for item in list_res.get_json()["proformas"]}
    assert "PF 801" not in flight_nos
    assert "PF 802" in flight_nos

    draft_get = client.get(f"/api/proformas/{draft['id']}")
    assert draft_get.status_code == 403

    # Submitted proforma shows top + Coordinator + Airline, while DSM/DGM/GM are masked
    detail_res = client.get(f"/api/proformas/{submitted['id']}")
    assert detail_res.status_code == 200
    item = detail_res.get_json()["proforma"]
    assert item["coordinator_remarks"] == "ALL OF OPS NORMAL"
    assert item["dsm_remarks"] is None
    assert item["dgm_remarks"] is None
    assert item["gm_remarks"] is None


def test_airline_submits_remarks_and_delay_reason(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    login_as(client, "AIRLINE")

    res = client.post(
        f"/api/proformas/{proforma['id']}/airline-review",
        json={
            "airline_name": "Tariq Mahmood",
            "airline_signature": "Tariq M.",
            "airline_remarks": "0035 HRS DELAY DUE TO ATC CLEARANCE",
        },
    )
    assert res.status_code == 200
    updated = res.get_json()["proforma"]
    assert updated["status"] == "PENDING_DSM"
    assert updated["airline_name"] == "Tariq Mahmood"
    assert updated["airline_signature"] == "Tariq M."
    assert updated["airline_remarks"] == "0035 HRS DELAY DUE TO ATC CLEARANCE"
    assert updated["airline_signed_at"] != ""

    # Duplicate Airline submission after advancing to DSM must fail with 409
    dup = client.post(
        f"/api/proformas/{proforma['id']}/airline-review",
        json={
            "airline_name": "Tariq Mahmood",
            "airline_signature": "Tariq M.",
            "airline_remarks": "TRYING AGAIN",
        },
    )
    assert dup.status_code == 409


def test_airline_cannot_create_or_edit_operational_or_other_roles(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    login_as(client, "AIRLINE")

    # Cannot create proforma
    assert client.post("/api/proformas", json={"flight_no": "PF 900", "flight_date": "08 NOV 2026"}).status_code == 403

    # Cannot patch operational fields
    assert client.patch(f"/api/proformas/{proforma['id']}", json={"bay": "99"}).status_code == 403

    # Cannot inject operational or DSM fields inside airline-review payload
    bad = client.post(
        f"/api/proformas/{proforma['id']}/airline-review",
        json={
            "airline_name": "Tariq",
            "airline_signature": "Tariq",
            "airline_remarks": "OK",
            "bay": "99",
        },
    )
    assert bad.status_code == 403

    # Missing required fields returns 400
    missing = client.post(
        f"/api/proformas/{proforma['id']}/airline-review",
        json={"airline_name": "Tariq", "airline_signature": "", "airline_remarks": ""},
    )
    assert missing.status_code == 400
