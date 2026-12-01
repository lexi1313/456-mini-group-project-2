import re
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import select

from app import create_app
from app.extensions import db
from app.models import AuditLog, InventoryItem, User


class InventoryIDORTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(cls.tmpdir.name) / "test.db"
        cls.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path.as_posix()}",
                "SECRET_KEY": "test-secret-key",
            }
        )

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.engine.dispose()
        cls.tmpdir.cleanup()

    def setUp(self):
        self.client = self.app.test_client()
        with self.app.app_context():
            db.drop_all()
            db.create_all()

            u1 = User(username="user1", role="user")
            u1.set_password("Password123!")
            u2 = User(username="user2", role="user")
            u2.set_password("Password123!")
            admin = User(username="admin", role="admin")
            admin.set_password("AdminPass123!")
            db.session.add_all([u1, u2, admin])
            db.session.flush()

            item1 = InventoryItem(
                owner_id=u1.id, name="U1 Laptop", description="Work laptop", quantity=2
            )
            item2 = InventoryItem(
                owner_id=u2.id, name="U2 Microscope", description="Lab scope", quantity=1
            )
            db.session.add_all([item1, item2])
            db.session.commit()

            self.u1_id = u1.id
            self.u2_id = u2.id
            self.admin_id = admin.id
            self.item1_id = item1.id
            self.item2_id = item2.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()

    def _extract_csrf(self, html: str) -> str:
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        self.assertIsNotNone(match, "CSRF token input not found in HTML response")
        return match.group(1)

    def _login(self, username: str, password: str):
        resp = self.client.get("/login")
        self.assertEqual(resp.status_code, 200)
        token = self._extract_csrf(resp.get_data(as_text=True))
        return self.client.post(
            "/login",
            data={"username": username, "password": password, "csrf_token": token},
            follow_redirects=False,
        )

    def _dashboard_csrf(self) -> str:
        resp = self.client.get("/dashboard")
        self.assertEqual(resp.status_code, 200)
        return self._extract_csrf(resp.get_data(as_text=True))

    def test_anonymous_access_redirects_to_login_and_logs(self):
        # Also get a valid CSRF token from /login to verify @login_required on POST routes.
        login_page = self.client.get("/login")
        anon_csrf = self._extract_csrf(login_page.get_data(as_text=True))

        for method, path, data in [
            ("GET", "/dashboard", None),
            ("GET", f"/items/{self.item1_id}", None),
            ("GET", f"/items/{self.item1_id}/edit", None),
            ("POST", "/items", {"csrf_token": anon_csrf, "name": "Anon", "quantity": "1"}),
            ("POST", f"/items/{self.item1_id}/delete", {"csrf_token": anon_csrf}),
        ]:
            resp = getattr(self.client, method.lower())(path, data=data, follow_redirects=False)
            self.assertEqual(resp.status_code, 302)
            self.assertIn("/login", resp.headers["Location"])

        with self.app.app_context():
            logs = db.session.scalars(select(AuditLog)).all()
            self.assertGreaterEqual(len(logs), 5)
            self.assertTrue(all(log.user_id is None for log in logs))

    def test_user_dashboard_shows_only_own_items_and_xss_escaped(self):
        login_resp = self._login("user1", "Password123!")
        self.assertEqual(login_resp.status_code, 302)

        dash = self.client.get("/dashboard")
        self.assertEqual(dash.status_code, 200)
        body = dash.get_data(as_text=True)
        self.assertIn("U1 Laptop", body)
        self.assertNotIn("U2 Microscope", body)

        csrf_token = self._extract_csrf(body)
        xss_name = "<script>alert('xss')</script>"
        create_resp = self.client.post(
            "/items",
            data={
                "csrf_token": csrf_token,
                "name": xss_name,
                "description": "<b>desc</b>",
                "quantity": "5",
                "owner_id": str(self.u2_id),  # Attempt ownership spoofing
            },
            follow_redirects=True,
        )
        self.assertEqual(create_resp.status_code, 200)
        rendered = create_resp.get_data(as_text=True)
        self.assertNotIn(xss_name, rendered)
        self.assertIn("&lt;script&gt;alert(&#39;xss&#39;)&lt;/script&gt;", rendered)

        with self.app.app_context():
            created = db.session.scalar(
                select(InventoryItem).where(InventoryItem.name == xss_name)
            )
            self.assertIsNotNone(created)
            self.assertEqual(created.owner_id, self.u1_id)

    def test_user_can_view_edit_and_delete_own_item(self):
        self._login("user1", "Password123!")
        csrf_token = self._dashboard_csrf()

        view_resp = self.client.get(f"/items/{self.item1_id}")
        self.assertEqual(view_resp.status_code, 200)
        self.assertIn("U1 Laptop", view_resp.get_data(as_text=True))

        edit_get = self.client.get(f"/items/{self.item1_id}/edit")
        self.assertEqual(edit_get.status_code, 200)
        edit_token = self._extract_csrf(edit_get.get_data(as_text=True))

        edit_post = self.client.post(
            f"/items/{self.item1_id}/edit",
            data={
                "csrf_token": edit_token,
                "name": "U1 Laptop Pro",
                "description": "Updated",
                "quantity": "4",
                "owner_id": str(self.u2_id),  # Attempt ownership hijack
            },
            follow_redirects=True,
        )
        self.assertEqual(edit_post.status_code, 200)
        self.assertIn("U1 Laptop Pro", edit_post.get_data(as_text=True))

        with self.app.app_context():
            item = db.session.get(InventoryItem, self.item1_id)
            self.assertEqual(item.name, "U1 Laptop Pro")
            self.assertEqual(item.quantity, 4)
            self.assertEqual(item.owner_id, self.u1_id)

        del_resp = self.client.post(
            f"/items/{self.item1_id}/delete",
            data={"csrf_token": csrf_token},
            follow_redirects=True,
        )
        self.assertEqual(del_resp.status_code, 200)
        with self.app.app_context():
            self.assertIsNone(db.session.get(InventoryItem, self.item1_id))

    def test_validation_rejects_invalid_item_inputs(self):
        self._login("user1", "Password123!")
        csrf_token = self._dashboard_csrf()

        bad_create = self.client.post(
            "/items",
            data={"csrf_token": csrf_token, "name": "", "description": "x", "quantity": "-1"},
        )
        self.assertEqual(bad_create.status_code, 400)

        bad_edit = self.client.post(
            f"/items/{self.item1_id}/edit",
            data={"csrf_token": csrf_token, "name": "Valid", "description": "x", "quantity": "abc"},
        )
        self.assertEqual(bad_edit.status_code, 400)

        with self.app.app_context():
            item = db.session.get(InventoryItem, self.item1_id)
            self.assertEqual(item.name, "U1 Laptop")
            self.assertEqual(item.quantity, 2)

    def test_idor_on_other_users_item_returns_403_and_records_audit_log(self):
        self._login("user1", "Password123!")
        csrf_token = self._dashboard_csrf()

        # View attempt
        r_view = self.client.get(f"/items/{self.item2_id}")
        self.assertEqual(r_view.status_code, 403)

        # Edit GET & POST attempts
        r_edit_get = self.client.get(f"/items/{self.item2_id}/edit")
        self.assertEqual(r_edit_get.status_code, 403)

        r_edit_post = self.client.post(
            f"/items/{self.item2_id}/edit",
            data={"csrf_token": csrf_token, "name": "Hacked", "description": "bad", "quantity": "0"},
        )
        self.assertEqual(r_edit_post.status_code, 403)

        # Delete attempt
        r_delete = self.client.post(
            f"/items/{self.item2_id}/delete",
            data={"csrf_token": csrf_token},
        )
        self.assertEqual(r_delete.status_code, 403)

        with self.app.app_context():
            target = db.session.get(InventoryItem, self.item2_id)
            self.assertIsNotNone(target)
            self.assertEqual(target.name, "U2 Microscope")
            self.assertEqual(target.quantity, 1)

            logs = db.session.scalars(
                select(AuditLog)
                .where(AuditLog.user_id == self.u1_id)
                .order_by(AuditLog.id.asc())
            ).all()
            self.assertEqual(len(logs), 4)
            self.assertEqual(
                [l.action for l in logs],
                ["view_item", "update_item", "update_item", "delete_item"],
            )
            for entry in logs:
                self.assertEqual(entry.target_resource, f"InventoryItem:{self.item2_id}")
                self.assertIsNotNone(entry.timestamp)

    def test_admin_can_access_and_manage_any_item(self):
        self._login("admin", "AdminPass123!")
        csrf_token = self._dashboard_csrf()

        r_view = self.client.get(f"/items/{self.item2_id}")
        self.assertEqual(r_view.status_code, 200)

        r_edit = self.client.post(
            f"/items/{self.item2_id}/edit",
            data={"csrf_token": csrf_token, "name": "Admin Adjusted", "description": "ok", "quantity": "9"},
            follow_redirects=True,
        )
        self.assertEqual(r_edit.status_code, 200)
        with self.app.app_context():
            item = db.session.get(InventoryItem, self.item2_id)
            self.assertEqual(item.name, "Admin Adjusted")
            self.assertEqual(item.quantity, 9)

    def test_nonexistent_item_returns_404(self):
        self._login("user1", "Password123!")
        resp = self.client.get("/items/999999")
        self.assertEqual(resp.status_code, 404)


if __name__ == "__main__":
    unittest.main()
