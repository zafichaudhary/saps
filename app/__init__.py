"""Flask application factory for SAPS Flight Coordination Proforma."""

import os
from flask import Flask

from app.auth import load_logged_in_user
from app.db import close_db, init_db_command, resolve_database_dsn
from app.routes import api_bp, ui_bp


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder="templates",
        static_folder="static",
    )

    is_vercel = bool(os.environ.get("VERCEL"))
    default_db_path = (
        "/tmp/saps_proforma.sqlite"
        if is_vercel
        else os.path.join(app.instance_path, "saps_proforma.sqlite")
    )

    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SAPS_SECRET_KEY", "saps-isb-ops-tfc-f-006-dev-key"),
        DATABASE=default_db_path,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=is_vercel,
    )

    if test_config is not None:
        if "DATABASE" in test_config and "DATABASE_URL" not in test_config:
            app.config["FORCE_SQLITE"] = True
        app.config.update(test_config)

    _, is_postgres = resolve_database_dsn(app.config)
    if not is_postgres:
        db_dir = os.path.dirname(os.path.abspath(app.config["DATABASE"]))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)

    app.teardown_appcontext(close_db)
    app.before_request(load_logged_in_user)

    app.register_blueprint(ui_bp)
    app.register_blueprint(api_bp)

    with app.app_context():
        init_db_command()

    return app
