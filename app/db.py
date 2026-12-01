"""Database abstraction supporting both Supabase Postgres and SQLite."""

import os
import sqlite3
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from flask import current_app, g
from werkzeug.security import generate_password_hash

DEFAULT_USERS = [
    ("admin", "Admin@SAPS2026", "System Administrator", "ADMIN", "Portal Administrator"),
    ("coordinator", "Coord@SAPS2026", "Flight Coordinator", "COORDINATOR", "Flight Operations Coordinator"),
    ("airline", "Airline@SAPS2026", "Airline Representative", "AIRLINE", "Airline Station Representative"),
    ("dsm", "Dsm@SAPS2026", "Duty Station Manager", "DSM", "Duty Station Manager (DSM)"),
    ("dgm", "Dgm@SAPS2026", "Deputy General Manager", "DGM", "Deputy General Manager (DGM)"),
    ("gm", "Gm@SAPS2026", "General Manager", "GM", "General Manager (GM)"),
]

SCHEMA_SQL_TEMPLATE = """
CREATE TABLE IF NOT EXISTS users (
    id {PK},
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('ADMIN', 'COORDINATOR', 'AIRLINE', 'DSM', 'DGM', 'GM')),
    designation TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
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
    rev_date TEXT NOT NULL DEFAULT '',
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

_UNSUPPORTED_LIBPQ_PARAMS = {"pgbouncer", "supa", "connection_limit"}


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


def sanitize_postgres_dsn(dsn: str) -> str:
    """Normalize `postgres://` and strip non-libpq query parameters such as `?pgbouncer=true`."""
    if dsn.startswith("postgres://"):
        dsn = "postgresql://" + dsn[len("postgres://"):]
    parsed = urlparse(dsn)
    filtered_qs = [
        (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in _UNSUPPORTED_LIBPQ_PARAMS
    ]
    query_keys = {k.lower() for k, _ in filtered_qs}
    host = (parsed.hostname or "").lower()
    if "sslmode" not in query_keys and host not in ("", "localhost", "127.0.0.1"):
        filtered_qs.append(("sslmode", "require"))
    return urlunparse(parsed._replace(query=urlencode(filtered_qs)))


def resolve_database_dsn(config: dict) -> tuple[str, bool]:
    """Return `(dsn_or_path, is_postgres)` based on app config and Vercel/Supabase env vars."""
    if config.get("FORCE_SQLITE"):
        return config["DATABASE"], False

    db_url = (
        config.get("DATABASE_URL")
        or os.environ.get("DATABASE_URL")
        or os.environ.get("POSTGRES_URL")
        or os.environ.get("POSTGRES_PRISMA_URL")
        or os.environ.get("POSTGRES_URL_NON_POOLING")
        or os.environ.get("SUPABASE_DB_URL")
    )
    if db_url:
        return sanitize_postgres_dsn(db_url.strip()), True
    return config["DATABASE"], False


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted in ISO-8601."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _connect(dsn: str, is_postgres: bool) -> DatabaseAdapter:
    if is_postgres:
        import psycopg
        from psycopg.rows import dict_row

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
        db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active INTEGER NOT NULL DEFAULT 1")
    else:
        db.conn.executescript(ddl)
        cols = {row["name"] for row in db.execute("PRAGMA table_info(users)").fetchall()}
        if "is_active" not in cols:
            db.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
    db.commit()


def seed_initial_data(db: DatabaseAdapter) -> None:
    """Ensure all 6 default role accounts exist; leave proformas empty until created."""
    now = utc_now_iso()
    for username, raw_password, full_name, role, designation in DEFAULT_USERS:
        db.execute(
            """
            INSERT INTO users (username, password_hash, full_name, role, designation, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT (username) DO NOTHING
            """,
            (username, generate_password_hash(raw_password), full_name, role, designation, now),
        )
    db.commit()


def init_db_command() -> None:
    """Initialize schema and seed user accounts within an active app context."""
    db = get_db()
    init_schema(db)
    seed_initial_data(db)
