"""HiveCheck entry point."""
import os
import secrets

from flask import Flask

from src.data.repository import ReadingRepository
from src.ui.routes import bp


def create_app(config=None):
    app = Flask(__name__)  # Create the web application.
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("HIVECHECK_SECRET") or secrets.token_hex(32),
        DATABASE=os.environ.get("HIVECHECK_DB", "hivecheck.db"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if config:
        app.config.update(config)  # Allow isolated databases during testing.
    repo = ReadingRepository(app.config["DATABASE"])
    repo.seed_demo_data()  # Populate the database only on the first run.
    app.config["REPO"] = repo
    app.register_blueprint(bp)  # Register the dashboard, login and API routes.
    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    create_app().run(host=os.environ.get("HOST", "127.0.0.1"), port=port)
