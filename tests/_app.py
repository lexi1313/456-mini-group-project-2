import atexit
import tempfile
from pathlib import Path

from app import create_app
from app.extensions import db

_APP = None
_TMPDIR = None


def get_test_app():
    """Return a shared Flask test app using an isolated temporary SQLite database."""
    global _APP, _TMPDIR
    if _APP is None:
        _TMPDIR = tempfile.TemporaryDirectory()
        db_path = Path(_TMPDIR.name) / "test.db"
        _APP = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path.as_posix()}",
                "SECRET_KEY": "test-secret-key",
            }
        )
        atexit.register(_cleanup)
    return _APP


def _cleanup():
    if _APP is not None:
        with _APP.app_context():
            db.session.remove()
            db.engine.dispose()
    if _TMPDIR is not None:
        _TMPDIR.cleanup()
