from datetime import datetime, timezone, timedelta
from functools import wraps
import time

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import select, func

from .extensions import db
from .models import AuditLog, InventoryItem, User, LoginAttempt

MAX_LOGIN_FAILED_ATTEMPTS = 5
LOGIN_LOCKOUT_WINDOW = timedelta(minutes=5)

auth = Blueprint("auth", __name__)
_USER_NOT_LOADED = object()


def current_user():
    """Return the authenticated user for this request, or None."""
    if getattr(g, "_current_user", _USER_NOT_LOADED) is _USER_NOT_LOADED:
        user_id = session.get("user_id")
        g._current_user = db.session.get(User, user_id) if user_id is not None else None
        if user_id is not None and g._current_user is None:
            # A deleted/unknown account must not leave a usable authenticated session.
            session.clear()
    return g._current_user


def log_denied_access(user, action: str, item=None) -> None:
    """Record denied actions in AuditLog and application logs with a UTC timestamp."""
    now = datetime.now(timezone.utc)
    timestamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    actor_label = user.id if user is not None else "anonymous"
    item_id = item.id if item is not None else None
    target_resource = f"InventoryItem:{item_id}" if item_id is not None else None

    audit_entry = AuditLog(
        user_id=user.id if user is not None else None,
        action=action,
        target_resource=target_resource,
        timestamp=now,
    )
    db.session.add(audit_entry)
    db.session.commit()

    current_app.logger.warning(
        "Access denied: user_id=%s action=%s item_id=%s timestamp_utc=%s",
        actor_label,
        action,
        item_id,
        timestamp,
        extra={
            "security_event": "access_denied",
            "user_id": actor_label,
            "action": action,
            "item_id": item_id,
            "timestamp_utc": timestamp,
        },
    )


def can_access_item(user, item: InventoryItem) -> bool:
    """Allow an owner or authenticated administrator to access an item."""
    return user is not None and (user.role == "admin" or item.owner_id == user.id)


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        user = current_user()
        if user is None:
            log_denied_access(None, f"unauthenticated:{request.endpoint or request.path}")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped_view(*args, **kwargs):
        user = current_user()
        if user.role != "admin":
            log_denied_access(user, f"admin:{request.endpoint or request.path}")
            abort(403)
        return view(*args, **kwargs)

    return wrapped_view


def require_item_access(user, item: InventoryItem, action: str) -> None:
    """Raise HTTP 403 and log when an authenticated actor cannot access an item."""
    if not can_access_item(user, item):
        log_denied_access(user, action, item)
        abort(403)


def _recent_failed_attempts(ip_address: str) -> int:
    """Count failed login attempts by IP since the last successful login within the window."""
    cutoff = datetime.now(timezone.utc) - LOGIN_LOCKOUT_WINDOW

    last_success_id = db.session.scalar(
        select(func.max(LoginAttempt.id)).where(
            LoginAttempt.ip_address == ip_address,
            LoginAttempt.success.is_(True),
            LoginAttempt.timestamp >= cutoff,
        )
    )

    conditions = [
        LoginAttempt.success.is_(False),
        LoginAttempt.timestamp >= cutoff,
        LoginAttempt.ip_address == ip_address,
    ]
    if last_success_id is not None:
        conditions.append(LoginAttempt.id > last_success_id)

    stmt = select(func.count(LoginAttempt.id)).where(*conditions)
    return db.session.scalar(stmt) or 0


def _record_login_attempt(username: str, ip_address: str, success: bool) -> None:
    """Persist a login attempt for rate-limiting checks."""
    attempt = LoginAttempt(
        username=username[:80],
        ip_address=ip_address[:45],
        success=success,
        timestamp=datetime.now(timezone.utc),
    )
    db.session.add(attempt)
    db.session.commit()

@auth.route("/login", methods=["GET", "POST"])
def login():
    if current_user() is not None:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        ip_address = request.remote_addr or "unknown"

        if _recent_failed_attempts(ip_address) >= MAX_LOGIN_FAILED_ATTEMPTS:
            target = f"{username}@{ip_address}" if username else ip_address
            action = f"login_rate_limited:{target}"[:120]
            log_denied_access(None, action)
            abort(429)

        user = db.session.scalar(select(User).where(User.username == username))

        if user is None or not user.check_password(password):
            _record_login_attempt(username, ip_address, success=False)
            flash("Invalid username or password.", "error")
            return render_template("auth/login.html"), 401

        _record_login_attempt(username, ip_address, success=True)

        # Set new authenticated data before regenerate so the old pre-login SID is
        # removed by Flask-Session and the new SID is persisted with the user ID.
        session.clear()
        session["user_id"] = user.id
        session["last_activity"] = time.time()
        session.permanent = True
        current_app.session_interface.regenerate(session)

        destination = request.args.get("next") or request.form.get("next")
        if not destination or not destination.startswith("/") or destination.startswith("//"):
            destination = url_for("home")
        return redirect(destination)

    return render_template("auth/login.html")


@auth.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))

