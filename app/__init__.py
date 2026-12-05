import os
import time

from flask import Flask, flash, redirect, render_template, session, url_for

from .config import Config
from .extensions import csrf, db, server_sessions


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    app.config["SESSION_SQLALCHEMY"] = db
    # Flask-Session defines its session table on the shared metadata each time
    # init_app runs; drop the stale definition so create_app() can be called
    # more than once per process (e.g., by several test modules).
    session_table = app.config["SESSION_SQLALCHEMY_TABLE"]
    if session_table in db.metadata.tables:
        db.metadata.remove(db.metadata.tables[session_table])
    server_sessions.init_app(app)
    csrf.init_app(app)

    # Import models before create_all so both application and session tables exist.
    from . import models  # noqa: F401
    from .auth import auth
    from .routes import inventory

    app.register_blueprint(auth)
    app.register_blueprint(inventory)
    # TODO (Feature C): Register admin blueprint when implemented.

    @app.before_request
    def enforce_idle_timeout():
        user_id = session.get("user_id")
        if user_id is None:
            return None

        now = time.time()
        last_activity = session.get("last_activity")
        idle_limit = app.config["PERMANENT_SESSION_LIFETIME"].total_seconds()
        if last_activity is None or now - float(last_activity) >= idle_limit:
            timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            app.logger.warning(
                "Session expired due to inactivity: user_id=%s timestamp_utc=%s",
                user_id,
                timestamp,
                extra={"security_event": "session_idle_expired", "user_id": user_id,
                       "timestamp_utc": timestamp},
            )
            session.clear()
            flash("Your session expired. Please sign in again.", "error")
            return redirect(url_for("auth.login"))

        # Persist every authenticated request's activity time to enforce an idle
        # timeout, including requests that otherwise only read data.
        session["last_activity"] = now
        return None

    @app.get("/")
    def home():
        from .auth import current_user

        user = current_user()
        return render_template("home.html", user=user)

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(429)
    def too_many_requests(_error):
        return render_template("errors/429.html"), 429, {"Retry-After": "300"}

    from .seed import register_seed_command, seed_if_empty

    register_seed_command(app)

    with app.app_context():
        db.create_all()
        # Auto-seed test accounts and sample items on an empty database. Tests
        # manage their own fixtures, so seeding is skipped when TESTING is set.
        if app.config.get("SEED_ON_STARTUP", True) and not app.config.get("TESTING"):
            if seed_if_empty():
                app.logger.info("Seeded empty database with user1, user2, admin and sample items.")

    return app

