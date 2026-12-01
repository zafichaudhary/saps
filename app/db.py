"""Database abstraction supporting both Supabase Postgres (DATABASE_URL) and SQLite."""

import os
import sqlite3
from datetime import datetime, timezone
from flask import current_app, g
from werkzeug.security import generate_password_hash

from app.proforma_schema import (
    STATUS_CLOSED,
    STATUS_PENDING_AIRLINE,
)

DEFAULT_USERS = [
    ("coordinator", "coord123", "Huzaifa", "COORDINATOR", "Flight Operations Coordinator"),
    ("airline", "airline123", "Tariq Mahmood", "AIRLINE", "Airline Station Representative"),
    ("dsm", "dsm123", "Kamran Ali", "DSM", "Duty Station Manager (DSM)"),
    ("dgm", "dgm123", "Imran Qureshi", "DGM", "Deputy General Manager (DGM)"),
    ("gm", "gm123", "Salman Khan", "GM", "General Manager (GM)"),
]

SCHEMA_SQL_TEMPLATE = """
CREATE TABLE IF NOT EXISTS users (
    id {PK},
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('COORDINATOR', 'AIRLINE', 'DSM', 'DGM', 'GM')),
    designation TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS proformas (
    id {PK},
    status TEXT NOT NULL DEFAULT 'DRAFT',
    created_by_user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,

    station TEXT NOT NULL DEFAULT 'ISLAMABAD',
    rec_no TEXT NOT NULL DEFAULT 'SAPS/ISB/OPS/TFC/F/006',
    rev_no TEXT NOT NULL DEFAULT '00',
    rev_date TEXT NOT NULL DEFAULT '06NOV 2026',
    page_no TEXT NOT NULL DEFAULT '01 OF 01',

    flight_no TEXT NOT NULL DEFAULT '',
    flight_date TEXT NOT NULL DEFAULT '',
    ac_type TEXT NOT NULL DEFAULT '',
    ac_reg TEXT NOT NULL DEFAULT '',
    sta TEXT NOT NULL DEFAULT '',
    std TEXT NOT NULL DEFAULT '',
    ata TEXT NOT NULL DEFAULT '',
    atd TEXT NOT NULL DEFAULT '',
    bay TEXT NOT NULL DEFAULT '',
    routing TEXT NOT NULL DEFAULT '',

    flt_plan_submitted_at TEXT NOT NULL DEFAULT '',
    flt_plan_by_mr TEXT NOT NULL DEFAULT '',
    ramp_equip_positioned_at TEXT NOT NULL DEFAULT '',
    joining_cargo_positioned_at TEXT NOT NULL DEFAULT '',
    cargo_in TEXT NOT NULL DEFAULT '',
    mail_in TEXT NOT NULL DEFAULT '',
    cargo_out TEXT NOT NULL DEFAULT '',
    mail_out TEXT NOT NULL DEFAULT '',
    counters_allocated TEXT NOT NULL DEFAULT '',
    counters_open_time TEXT NOT NULL DEFAULT '',
    counters_close_time TEXT NOT NULL DEFAULT '',
    dis_pax_started_at TEXT NOT NULL DEFAULT '',
    dis_pax_completed_at TEXT NOT NULL DEFAULT '',
    cabin_cleaning_started_at TEXT NOT NULL DEFAULT '',
    cabin_cleaning_completed_at TEXT NOT NULL DEFAULT '',
    uld_in TEXT NOT NULL DEFAULT '',
    uld_out TEXT NOT NULL DEFAULT '',
    item_found_during_cleaning TEXT NOT NULL DEFAULT '',
    offloading_started_at TEXT NOT NULL DEFAULT '',
    offloading_finished_at TEXT NOT NULL DEFAULT '',
    first_bag_on_belt_at TEXT NOT NULL DEFAULT '',
    last_bag_on_belt_at TEXT NOT NULL DEFAULT '',
    loading_started_at TEXT NOT NULL DEFAULT '',
    loading_finished_at TEXT NOT NULL DEFAULT '',
    boarding_started_at TEXT NOT NULL DEFAULT '',
    boarding_completed_at TEXT NOT NULL DEFAULT '',
    pax_in TEXT NOT NULL DEFAULT '',
    pax_out TEXT NOT NULL DEFAULT '',
    load_summary_presented_at TEXT NOT NULL DEFAULT '',
    flt_docs_presented_at TEXT NOT NULL DEFAULT '',
    door_closed_at TEXT NOT NULL DEFAULT '',
    push_back_at TEXT NOT NULL DEFAULT '',
    airborne_at TEXT NOT NULL DEFAULT '',
    wchr_provided TEXT NOT NULL DEFAULT '',
    wchr_used_arrival TEXT NOT NULL DEFAULT '',
    wchr_used_departure TEXT NOT NULL DEFAULT '',
    ahl TEXT NOT NULL DEFAULT '',
    ohd TEXT NOT NULL DEFAULT '',
    rush_tag_arr TEXT NOT NULL DEFAULT '',
    dpr TEXT NOT NULL DEFAULT '',
    total_baggage_bags TEXT NOT NULL DEFAULT '',
    rush_tag_dep TEXT NOT NULL DEFAULT '',
    crew_bag TEXT NOT NULL DEFAULT '',
    inad_depu_depa_arr TEXT NOT NULL DEFAULT '',
    inad_depu_depa_dep TEXT NOT NULL DEFAULT '',
    post_flight_closing_by_mr TEXT NOT NULL DEFAULT '',
    coordinator_officer_name TEXT NOT NULL DEFAULT '',
    flight_in_charge_mr TEXT NOT NULL DEFAULT '',

    coordinator_name TEXT NOT NULL DEFAULT '',
    coordinator_signature TEXT NOT NULL DEFAULT '',
    coordinator_remarks TEXT NOT NULL DEFAULT '',
    coordinator_signed_at TEXT NOT NULL DEFAULT '',

    airline_name TEXT NOT NULL DEFAULT '',
    airline_signature TEXT NOT NULL DEFAULT '',
    airline_remarks TEXT NOT NULL DEFAULT '',
    airline_signed_at TEXT NOT NULL DEFAULT '',

    dsm_name TEXT NOT NULL DEFAULT '',
    dsm_signature TEXT NOT NULL DEFAULT '',
    dsm_remarks TEXT NOT NULL DEFAULT '',
    dsm_docs_checked_satisfactory INTEGER NOT NULL DEFAULT 0,
    dsm_signed_at TEXT NOT NULL DEFAULT '',

    dgm_name TEXT NOT NULL DEFAULT '',
    dgm_signature TEXT NOT NULL DEFAULT '',
    dgm_remarks TEXT NOT NULL DEFAULT '',
    dgm_signed_at TEXT NOT NULL DEFAULT '',

    gm_name TEXT NOT NULL DEFAULT '',
    gm_signature TEXT NOT NULL DEFAULT '',
    gm_remarks TEXT NOT NULL DEFAULT '',
    gm_signed_at TEXT NOT NULL DEFAULT '',

    FOREIGN KEY (created_by_user_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id {PK},
    proforma_id INTEGER NOT NULL,
    actor_user_id INTEGER NOT NULL,
    actor_username TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (proforma_id) REFERENCES proformas (id) ON DELETE CASCADE,
    FOREIGN KEY (actor_user_id) REFERENCES users (id)
);
"""


class DatabaseAdapter:
    """Thin uniform adapter over SQLite and Postgres (`psycopg`)."""

    def __init__(self, conn, is_postgres: bool):
        self.conn = conn
        self.is_postgres = is_postgres

    def _adapt_sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.is_postgres else sql

    def execute(self, sql: str, params=()):
        adapted = self._adapt_sql(sql)
        return self.conn.execute(adapted, tuple(params) if params else ())

    def insert_row(self, table: str, data: dict) -> int:
        cols = ", ".join(data.keys())
        qmarks = ", ".join("?" for _ in data)
        sql = f"INSERT INTO {table} ({cols}) VALUES ({qmarks})"
        if self.is_postgres:
            cur = self.execute(f"{sql} RETURNING id", tuple(data.values()))
            row = cur.fetchone()
            return row["id"]
        cur = self.execute(sql, tuple(data.values()))
        return cur.lastrowid

    def scalar(self, sql: str, params=()):
        row = self.execute(sql, params).fetchone()
        if row is None:
            return None
        if isinstance(row, dict):
            return next(iter(row.values()))
        return row[0]

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


def resolve_database_dsn(config: dict) -> tuple[str, bool]:
    """Return `(dsn_or_path, is_postgres)` based on app config / env vars."""
    db_url = config.get("DATABASE_URL") or os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if db_url and not config.get("FORCE_SQLITE"):
        if db_url.startswith("postgres://"):
            db_url = "postgresql://" + db_url[len("postgres://"):]
        return db_url, True
    return config["DATABASE"], False


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted in ISO-8601."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _connect(dsn: str, is_postgres: bool) -> DatabaseAdapter:
    if is_postgres:
        import psycopg
        from psycopg.rows import dict_row

        if "sslmode=" not in dsn and "localhost" not in dsn and "127.0.0.1" not in dsn:
            sep = "&" if "?" in dsn else "?"
            dsn = f"{dsn}{sep}sslmode=require"
        # prepare_threshold=None ensures compatibility with Supabase Transaction Pooler (port 6543)
        conn = psycopg.connect(dsn, row_factory=dict_row, prepare_threshold=None)
        return DatabaseAdapter(conn, is_postgres=True)

    conn = sqlite3.connect(dsn, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return DatabaseAdapter(conn, is_postgres=False)


def get_db() -> DatabaseAdapter:
    """Get or create a per-request database adapter."""
    if "db" not in g:
        dsn, is_postgres = resolve_database_dsn(current_app.config)
        g.db = _connect(dsn, is_postgres)
    return g.db


def close_db(e=None) -> None:
    """Close the per-request database connection."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_schema(db: DatabaseAdapter) -> None:
    """Create database tables if they do not exist."""
    pk_def = "SERIAL PRIMARY KEY" if db.is_postgres else "INTEGER PRIMARY KEY AUTOINCREMENT"
    ddl = SCHEMA_SQL_TEMPLATE.format(PK=pk_def)
    if db.is_postgres:
        for stmt in ddl.split(";"):
            stmt = stmt.strip()
            if stmt:
                db.execute(stmt)
    else:
        db.conn.executescript(ddl)
    db.commit()


def seed_initial_data(db: DatabaseAdapter) -> None:
    """Seed the 5 role accounts and two realistic sample proformas if empty."""
    now = utc_now_iso()
    existing_users = db.scalar("SELECT COUNT(*) FROM users")
    if existing_users == 0:
        for username, raw_password, full_name, role, designation in DEFAULT_USERS:
            db.execute(
                """
                INSERT INTO users (username, password_hash, full_name, role, designation, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (username, generate_password_hash(raw_password), full_name, role, designation, now),
            )
        db.commit()

    existing_proformas = db.scalar("SELECT COUNT(*) FROM proformas")
    if existing_proformas == 0:
        coord = db.execute("SELECT id FROM users WHERE username = 'coordinator'").fetchone()
        gm = db.execute("SELECT id FROM users WHERE username = 'gm'").fetchone()
        coord_id = coord["id"] if coord else 1

        pf718_id = db.insert_row(
            "proformas",
            {
                "status": STATUS_PENDING_AIRLINE,
                "created_by_user_id": coord_id,
                "created_at": now,
                "updated_at": now,
                "station": "ISLAMABAD",
                "rec_no": "SAPS/ISB/OPS/TFC/F/006",
                "rev_no": "00",
                "rev_date": "06NOV 2026",
                "page_no": "01 OF 01",
                "flight_no": "PF 718",
                "flight_date": "06 NOV 2026",
                "ac_type": "A320",
                "ac_reg": "AP-BPN",
                "sta": "2005",
                "std": "2120",
                "ata": "2007",
                "atd": "2200",
                "bay": "07",
                "routing": "DXB ISB JED",
                "flt_plan_submitted_at": "2100",
                "flt_plan_by_mr": "Jamil Butt",
                "ramp_equip_positioned_at": "1930",
                "joining_cargo_positioned_at": "2025",
                "cargo_in": "948",
                "mail_in": "NIL",
                "cargo_out": "NIL",
                "mail_out": "NIL",
                "counters_allocated": "04",
                "counters_open_time": "1720",
                "counters_close_time": "2040",
                "dis_pax_started_at": "2008",
                "dis_pax_completed_at": "2022",
                "cabin_cleaning_started_at": "2022",
                "cabin_cleaning_completed_at": "2035",
                "uld_in": "00",
                "uld_out": "00",
                "item_found_during_cleaning": "00",
                "offloading_started_at": "2008",
                "offloading_finished_at": "2018",
                "first_bag_on_belt_at": "2020",
                "last_bag_on_belt_at": "2030",
                "loading_started_at": "2035",
                "loading_finished_at": "2130",
                "boarding_started_at": "2057",
                "boarding_completed_at": "2135",
                "pax_in": "00",
                "pax_out": "",
                "load_summary_presented_at": "2100",
                "flt_docs_presented_at": "2100",
                "door_closed_at": "2158",
                "push_back_at": "2200",
                "airborne_at": "2215",
                "wchr_provided": "04",
                "wchr_used_arrival": "00",
                "wchr_used_departure": "04",
                "ahl": "NIL",
                "ohd": "NIL",
                "rush_tag_arr": "NIL",
                "dpr": "NIL",
                "total_baggage_bags": "142/1710",
                "rush_tag_dep": "NIL",
                "crew_bag": "NIL",
                "inad_depu_depa_arr": "NIL",
                "inad_depu_depa_dep": "NIL",
                "post_flight_closing_by_mr": "Hamza Sajjad",
                "coordinator_officer_name": "Huzaifa",
                "flight_in_charge_mr": "Akash",
                "coordinator_name": "Huzaifa",
                "coordinator_signature": "Huzaifa (Digitally Signed)",
                "coordinator_remarks": "ALL OF OPS NORMAL",
                "coordinator_signed_at": now,
            },
        )
        db.execute(
            """
            INSERT INTO audit_logs (proforma_id, actor_user_id, actor_username, actor_role, action, details, created_at)
            VALUES (?, ?, 'coordinator', 'COORDINATOR', 'CREATED_AND_SUBMITTED', 'Created proforma PF 718 and submitted for Airline feedback.', ?)
            """,
            (pf718_id, coord_id, now),
        )

        pf712_id = db.insert_row(
            "proformas",
            {
                "status": STATUS_CLOSED,
                "created_by_user_id": coord_id,
                "created_at": now,
                "updated_at": now,
                "station": "ISLAMABAD",
                "rec_no": "SAPS/ISB/OPS/TFC/F/006",
                "rev_no": "00",
                "rev_date": "05NOV 2026",
                "page_no": "01 OF 01",
                "flight_no": "PF 712",
                "flight_date": "05 NOV 2026",
                "ac_type": "A320",
                "ac_reg": "AP-BPO",
                "sta": "1410",
                "std": "1515",
                "ata": "1410",
                "atd": "1521",
                "bay": "04",
                "routing": "KHI ISB DXB",
                "flt_plan_submitted_at": "1450",
                "flt_plan_by_mr": "Bilal Ahmed",
                "ramp_equip_positioned_at": "1345",
                "joining_cargo_positioned_at": "1430",
                "cargo_in": "620",
                "mail_in": "NIL",
                "cargo_out": "410",
                "mail_out": "NIL",
                "counters_allocated": "04",
                "counters_open_time": "1215",
                "counters_close_time": "1445",
                "dis_pax_started_at": "1413",
                "dis_pax_completed_at": "1426",
                "cabin_cleaning_started_at": "1427",
                "cabin_cleaning_completed_at": "1440",
                "uld_in": "02",
                "uld_out": "02",
                "item_found_during_cleaning": "00",
                "offloading_started_at": "1414",
                "offloading_finished_at": "1428",
                "first_bag_on_belt_at": "1425",
                "last_bag_on_belt_at": "1436",
                "loading_started_at": "1442",
                "loading_finished_at": "1505",
                "boarding_started_at": "1450",
                "boarding_completed_at": "1510",
                "pax_in": "142",
                "pax_out": "156",
                "load_summary_presented_at": "1500",
                "flt_docs_presented_at": "1502",
                "door_closed_at": "1518",
                "push_back_at": "1521",
                "airborne_at": "1532",
                "wchr_provided": "02",
                "wchr_used_arrival": "01",
                "wchr_used_departure": "01",
                "ahl": "NIL",
                "ohd": "NIL",
                "rush_tag_arr": "NIL",
                "dpr": "NIL",
                "total_baggage_bags": "134/1620",
                "rush_tag_dep": "NIL",
                "crew_bag": "04",
                "inad_depu_depa_arr": "NIL",
                "inad_depu_depa_dep": "NIL",
                "post_flight_closing_by_mr": "Hamza Sajjad",
                "coordinator_officer_name": "Huzaifa",
                "flight_in_charge_mr": "Akash",
                "coordinator_name": "Huzaifa",
                "coordinator_signature": "Huzaifa",
                "coordinator_remarks": "TURNAROUND COMPLETED SMOOTHLY",
                "coordinator_signed_at": now,
                "airline_name": "Tariq Mahmood",
                "airline_signature": "Tariq Mahmood",
                "airline_remarks": "0006 HRS DELAY DUE TO ATC",
                "airline_signed_at": now,
                "dsm_name": "Kamran Ali",
                "dsm_signature": "Kamran Ali",
                "dsm_remarks": "ATC SLOT DELAY VERIFIED WITH TOWER LOGS",
                "dsm_docs_checked_satisfactory": 1,
                "dsm_signed_at": now,
                "dgm_name": "Imran Qureshi",
                "dgm_signature": "Imran Qureshi",
                "dgm_remarks": "NOTED AND APPROVED FOR RECORD",
                "dgm_signed_at": now,
                "gm_name": "Salman Khan",
                "gm_signature": "Salman Khan",
                "gm_remarks": "REVIEWED. GOOD TURNAROUND COORDINATION DESPITE ATC DELAY.",
                "gm_signed_at": now,
            },
        )
        if gm:
            db.execute(
                """
                INSERT INTO audit_logs (proforma_id, actor_user_id, actor_username, actor_role, action, details, created_at)
                VALUES (?, ?, 'gm', 'GM', 'GM_REVIEWED', 'Final GM review recorded for PF 712.', ?)
                """,
                (pf712_id, gm["id"], now),
            )
        db.commit()


def init_db_command() -> None:
    """Initialize schema and seed data within an active app context."""
    db = get_db()
    init_schema(db)
    seed_initial_data(db)
