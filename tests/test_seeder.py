import tempfile
import unittest
from pathlib import Path

from sqlalchemy import func, select

from app import create_app
from app.extensions import db
from app.models import InventoryItem, User
from app.seed import seed_if_empty


class SeederTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(self.tmpdir.name) / "seed.db"
        self.config = {
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path.as_posix()}",
            "SECRET_KEY": "test-secret-key",
            "WTF_CSRF_ENABLED": False,
        }

    def tearDown(self):
        self.tmpdir.cleanup()

    def _counts(self, app):
        with app.app_context():
            users = db.session.scalar(select(func.count()).select_from(User))
            items = db.session.scalar(select(func.count()).select_from(InventoryItem))
            db.session.remove()
            db.engine.dispose()
        return users, items

    def test_startup_seeds_once_and_is_idempotent(self):
        app = create_app(dict(self.config))
        first = self._counts(app)
        self.assertEqual(first[0], 3)
        self.assertGreater(first[1], 0)

        # A second app start on the same database must not add duplicates.
        app2 = create_app(dict(self.config))
        self.assertEqual(self._counts(app2), first)

        with app2.app_context():
            self.assertFalse(seed_if_empty())
            roles = dict(db.session.execute(select(User.username, User.role)).all())
            self.assertEqual(roles, {"user1": "user", "user2": "user", "admin": "admin"})
            for username in ("user1", "user2"):
                user = db.session.scalar(select(User).where(User.username == username))
                self.assertTrue(user.inventory_items)
            db.session.remove()
            db.engine.dispose()

    def test_seeded_credentials_can_log_in(self):
        app = create_app(dict(self.config))
        client = app.test_client()
        for username, password in [
            ("user1", "Password123!"),
            ("user2", "Password123!"),
            ("admin", "AdminPass123!"),
        ]:
            resp = client.post("/login", data={"username": username, "password": password})
            self.assertEqual(resp.status_code, 302, username)
            client.post("/logout")
        self._counts(app)  # dispose engine

    def test_seeding_can_be_disabled(self):
        app = create_app(dict(self.config, SEED_ON_STARTUP=False))
        self.assertEqual(self._counts(app), (0, 0))


if __name__ == "__main__":
    unittest.main()
