import os
import secrets
from datetime import timedelta


class Config:
    # Compose should provide SECRET_KEY; the random fallback is safe for a local
    # skeleton run and intentionally invalidates sessions on process restart.
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///inventory.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Seed user1, user2, admin and sample items when the database is empty.
    SEED_ON_STARTUP = os.environ.get("SEED_ON_STARTUP", "1").lower() in {"1", "true", "yes"}

    # Flask-Session stores session contents in the configured SQLAlchemy database.
    SESSION_TYPE = "sqlalchemy"
    SESSION_SQLALCHEMY_TABLE = "server_sessions"
    SESSION_ID_LENGTH = 32  # 32 random bytes = 256 bits of entropy.
    SESSION_PERMANENT = True
    SESSION_REFRESH_EACH_REQUEST = True
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=15)

    SESSION_COOKIE_NAME = "jaba_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # Local Compose runs on HTTP. Set SESSION_COOKIE_SECURE=1 when served over HTTPS.
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0").lower() in {
        "1", "true", "yes"
    }

