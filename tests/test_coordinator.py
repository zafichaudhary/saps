"""Dedicated test suite for the COORDINATOR role."""

from tests.conftest import SAMPLE_FLIGHT_PAYLOAD, create_proforma_as_coordinator, login_as


def test_coordinator_login_and_capabilities(client):
    user = login_as(client, "COORDINATOR")
    assert user["role"] == "COORDINATOR"
    assert user["capabilities"]["can_create"] is True
    assert user["capabilities"]["can_edit_operational"] is True
    assert user["capabilities"]["can_view_drafts"] is True

    me = client.get("/api/auth/me").get_json()["user"]
    assert me["username"] == "coordinator"


def test_coordinator_creates_and_edits_all_operational_fields_and_remarks(client):
    login_as(client, "COORDINATOR")

    # 1. Create as DRAFT first
    draft = create_proforma_as_coordinator(client, submit=False)
    assert draft["status"] == "DRAFT"
    assert draft["flight_no"] == SAMPLE_FLIGHT_PAYLOAD["flight_no"]
    assert draft["total_baggage_bags"] == "155/1840"
    assert draft["coordinator_remarks"] == "ALL OF OPS NORMAL"
    assert draft["delay_summary"]["departure_delay_mins"] == 35
    assert draft["delay_summary"]["is_delayed"] is True

    # 2. Edit operational fields + Coordinator Name/Signature/Remarks and submit to Airline
    patch_res = client.patch(
        f"/api/proformas/{draft['id']}",
        json={
            "bay": "11",
            "pax_out": "170",
            "cargo_out": "520",
            "coordinator_name": "Huzaifa Updated",
            "coordinator_signature": "Huzaifa-Sig",
            "coordinator_remarks": "OPS NORMAL; UPDATED PAX OUT TO 170",
            "submit": True,
        },
    )
    assert patch_res.status_code == 200
    updated = patch_res.get_json()["proforma"]
    assert updated["status"] == "PENDING_AIRLINE"
    assert updated["bay"] == "11"
    assert updated["pax_out"] == "170"
    assert updated["cargo_out"] == "520"
    assert updated["coordinator_name"] == "Huzaifa Updated"
    assert updated["coordinator_remarks"] == "OPS NORMAL; UPDATED PAX OUT TO 170"
    assert updated["coordinator_signed_at"] != ""


def test_coordinator_can_edit_operational_fields_even_after_submission(client):
    proforma = create_proforma_as_coordinator(client, submit=True)
    res = client.patch(
        f"/api/proformas/{proforma['id']}",
        json={"atd": "1940", "airborne_at": "1952"},
    )
    assert res.status_code == 200
    data = res.get_json()["proforma"]
    assert data["atd"] == "1940"
    assert data["airborne_at"] == "1952"
    assert data["delay_summary"]["departure_delay_mins"] == 40


def test_coordinator_cannot_forge_other_role_fields_or_submit_other_reviews(client):
    proforma = create_proforma_as_coordinator(client, submit=True)

    # Cannot set airline/dsm/dgm/gm fields on create
    bad_create = client.post(
        "/api/proformas",
        json={**SAMPLE_FLIGHT_PAYLOAD, "airline_remarks": "FORGED"},
    )
    assert bad_create.status_code == 403

    # Cannot patch other roles' signoff fields
    for forbidden_field in ("airline_remarks", "dsm_remarks", "dgm_remarks", "gm_remarks"):
        bad_patch = client.patch(
            f"/api/proformas/{proforma['id']}",
            json={forbidden_field: "FORGED VALUE"},
        )
        assert bad_patch.status_code == 403

    # Cannot call other roles' review endpoints
    for endpoint in ("airline-review", "dsm-review", "dgm-review", "gm-review"):
        res = client.post(f"/api/proformas/{proforma['id']}/{endpoint}", json={})
        assert res.status_code == 403


def test_coordinator_validation_requires_flight_no_and_date(client):
    login_as(client, "COORDINATOR")
    res = client.post("/api/proformas", json={"flight_no": "", "flight_date": ""})
    assert res.status_code == 400


def test_new_proforma_starts_with_empty_db_and_no_prefilled_operational_data(client):
    login_as(client, "COORDINATOR")
    assert client.get("/api/proformas").get_json()["proformas"] == []

    res = client.post(
        "/api/proformas",
        json={"flight_no": "PF 101", "flight_date": "10 DEC 2026", "submit": False},
    )
    assert res.status_code == 201
    p = res.get_json()["proforma"]
    assert p["rev_date"] == ""
    assert p["ac_type"] == ""
    assert p["cargo_in"] == ""
    assert p["pax_in"] == ""
    assert p["coordinator_name"] == ""
    assert p["coordinator_signature"] == ""
    assert p["coordinator_remarks"] == ""

