"""Shared pytest fixtures and test helpers for SAPS Flight Coordination Proforma."""

import pytest
from app import create_app


SAMPLE_FLIGHT_PAYLOAD = {
    "station": "ISLAMABAD",
    "rec_no": "SAPS/ISB/OPS/TFC/F/006",
    "rev_no": "00",
    "rev_date": "06NOV 2026",
    "page_no": "01 OF 01",
    "flight_no": "PF 799",
    "flight_date": "07 NOV 2026",
    "ac_type": "A320",
    "ac_reg": "AP-BPT",
    "sta": "1800",
    "std": "1900",
    "ata": "1805",
    "atd": "1935",
    "bay": "09",
    "routing": "DXB ISB JED",
    "flt_plan_submitted_at": "1840",
    "flt_plan_by_mr": "Jamil Butt",
    "ramp_equip_positioned_at": "1745",
    "joining_cargo_positioned_at": "1815",
    "cargo_in": "1100",
    "mail_in": "NIL",
    "cargo_out": "450",
    "mail_out": "NIL",
    "counters_allocated": "04",
    "counters_open_time": "1600",
    "counters_close_time": "1820",
    "dis_pax_started_at": "1808",
    "dis_pax_completed_at": "1820",
    "cabin_cleaning_started_at": "1821",
    "cabin_cleaning_completed_at": "1835",
    "uld_in": "01",
    "uld_out": "01",
    "item_found_during_cleaning": "00",
    "offloading_started_at": "1807",
    "offloading_finished_at": "1818",
    "first_bag_on_belt_at": "1819",
    "last_bag_on_belt_at": "1828",
    "loading_started_at": "1840",
    "loading_finished_at": "1920",
    "boarding_started_at": "1850",
    "boarding_completed_at": "1925",
    "pax_in": "148",
    "pax_out": "162",
    "load_summary_presented_at": "1915",
    "flt_docs_presented_at": "1918",
    "door_closed_at": "1930",
    "push_back_at": "1935",
    "airborne_at": "1947",
    "wchr_provided": "04",
    "wchr_used_arrival": "01",
    "wchr_used_departure": "03",
    "ahl": "NIL",
    "ohd": "NIL",
    "rush_tag_arr": "NIL",
    "dpr": "NIL",
    "total_baggage_bags": "155/1840",
    "rush_tag_dep": "NIL",
    "crew_bag": "06",
    "inad_depu_depa_arr": "NIL",
    "inad_depu_depa_dep": "NIL",
    "post_flight_closing_by_mr": "Hamza Sajjad",
    "coordinator_officer_name": "Huzaifa",
    "flight_in_charge_mr": "Akash",
    "coordinator_name": "Huzaifa",
    "coordinator_signature": "Huzaifa",
    "coordinator_remarks": "ALL OF OPS NORMAL",
}

ROLE_CREDENTIALS = {
    "ADMIN": ("admin", "Admin@SAPS2026"),
    "COORDINATOR": ("coordinator", "Coord@SAPS2026"),
    "AIRLINE": ("airline", "Airline@SAPS2026"),
    "DSM": ("dsm", "Dsm@SAPS2026"),
    "DGM": ("dgm", "Dgm@SAPS2026"),
    "GM": ("gm", "Gm@SAPS2026"),
}


@pytest.fixture
def app(tmp_path):
    """Create a Flask app configured with an isolated temporary SQLite database."""
    db_file = tmp_path / "test_saps.sqlite"
    flask_app = create_app({
        "TESTING": True,
        "DATABASE": str(db_file),
        "SECRET_KEY": "test-secret-key",
    })
    yield flask_app


@pytest.fixture
def client(app):
    """Return a Flask test client."""
    return app.test_client()


def login_as(client, role: str):
    """Sign in via /api/auth/login for the given role and assert HTTP 200."""
    username, password = ROLE_CREDENTIALS[role]
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.get_json()
    return res.get_json()["user"]


def create_proforma_as_coordinator(client, submit: bool = True, overrides: dict | None = None) -> dict:
    """Log in as Coordinator, create a flight proforma, and return the created JSON."""
    login_as(client, "COORDINATOR")
    payload = {**SAMPLE_FLIGHT_PAYLOAD, "submit": submit}
    if overrides:
        payload.update(overrides)
    res = client.post("/api/proformas", json=payload)
    assert res.status_code == 201, res.get_json()
    return res.get_json()["proforma"]
