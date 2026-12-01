"""End-to-end workflow, delay computation, and authentication tests."""

from app.proforma_schema import compute_delay_minutes
from tests.conftest import create_proforma_as_coordinator, login_as


def test_unauthenticated_requests_are_rejected(client):
    assert client.get("/api/proformas").status_code == 401
    assert client.post("/api/proformas", json={}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_invalid_login_rejected(client):
    res = client.post("/api/auth/login", json={"username": "coordinator", "password": "wrong"})
    assert res.status_code == 401


def test_delay_calculation_including_midnight_rollover():
    assert compute_delay_minutes("2120", "2200") == 40
    assert compute_delay_minutes("2005", "2007") == 2
    assert compute_delay_minutes("2350", "0015") == 25
    assert compute_delay_minutes("invalid", "2200") is None


def test_seeded_pf718_proforma_matches_pdf_and_completes_all_5_roles(client):
    # Verify seeded PF 718 from PDF is present
    login_as(client, "COORDINATOR")
    items = client.get("/api/proformas?search=PF%20718").get_json()["proformas"]
    assert len(items) == 1
    pf718 = items[0]
    assert pf718["ac_type"] == "A320"
    assert pf718["ac_reg"] == "AP-BPN"
    assert pf718["routing"] == "DXB ISB JED"
    assert pf718["status"] == "PENDING_AIRLINE"
    assert pf718["delay_summary"]["departure_delay_mins"] == 40

    # 1. Coordinator creates a brand new proforma PF 720
    pf720 = create_proforma_as_coordinator(client, submit=True, overrides={"flight_no": "PF 720"})
    pid = pf720["id"]

    # 2. Airline adds remarks
    login_as(client, "AIRLINE")
    r2 = client.post(
        f"/api/proformas/{pid}/airline-review",
        json={
            "airline_name": "Tariq Mahmood",
            "airline_signature": "Tariq M.",
            "airline_remarks": "0035 HRS DELAY DUE TO LATE INBOUND AIRCRAFT",
        },
    )
    assert r2.status_code == 200
    assert r2.get_json()["proforma"]["status"] == "PENDING_DSM"

    # 3. DSM checks docs & adds remarks
    login_as(client, "DSM")
    r3 = client.post(
        f"/api/proformas/{pid}/dsm-review",
        json={
            "dsm_name": "Kamran Ali",
            "dsm_signature": "Kamran A.",
            "dsm_remarks": "DELAY REASON VERIFIED",
            "dsm_docs_checked_satisfactory": True,
        },
    )
    assert r3.status_code == 200
    assert r3.get_json()["proforma"]["status"] == "PENDING_DGM"

    # 4. DGM reviews & adds remarks
    login_as(client, "DGM")
    r4 = client.post(
        f"/api/proformas/{pid}/dgm-review",
        json={
            "dgm_name": "Imran Qureshi",
            "dgm_signature": "Imran Q.",
            "dgm_remarks": "RECOMMENDED FOR GM RECORD",
        },
    )
    assert r4.status_code == 200
    assert r4.get_json()["proforma"]["status"] == "AWAITING_GM"

    # 5. GM inspects full record + audit log and adds GM remarks
    login_as(client, "GM")
    r5 = client.post(
        f"/api/proformas/{pid}/gm-review",
        json={"gm_remarks": "REVIEWED ALL STAGES. APPROVED."},
    )
    assert r5.status_code == 200
    assert r5.get_json()["proforma"]["status"] == "CLOSED"

    detail = client.get(f"/api/proformas/{pid}").get_json()
    roles_in_audit = [entry["actor_role"] for entry in detail["audit_logs"]]
    assert roles_in_audit == ["COORDINATOR", "AIRLINE", "DSM", "DGM", "GM"]


def test_supabase_postgres_adapter_dsn_and_vercel_entrypoint():
    from app.db import DatabaseAdapter, resolve_database_dsn
    from api.index import app as vercel_app

    dsn, is_pg = resolve_database_dsn({
        "DATABASE": "local.sqlite",
        "DATABASE_URL": "postgres://user:pass@db.example.supabase.co:5432/postgres",
    })
    assert is_pg is True
    assert dsn.startswith("postgresql://")

    adapter = DatabaseAdapter(conn=None, is_postgres=True)
    assert adapter._adapt_sql("SELECT * FROM proformas WHERE id = ? AND status = ?") == (
        "SELECT * FROM proformas WHERE id = %s AND status = %s"
    )
    assert vercel_app is not None

