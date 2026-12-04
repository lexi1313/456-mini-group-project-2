import re
import unittest

from sqlalchemy import select

from app.extensions import db
from app.models import AuditLog, InventoryItem, User
from tests._app import get_test_app


class RateLimitAndAdminTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_test_app()

    def setUp(self):
        self.client = self.app.test_client()
        with self.app.app_context():
            db.drop_all()
            db.create_all()

            u1 = User(username="user1", role="user")
            u1.set_password("Password123!")
            admin = User(username="admin", role="admin")
            admin.set_password("AdminPass123!")
            db.session.add_all([u1, admin])
            db.session.flush()

            item1 = InventoryItem(
                owner_id=u1.id, name="U1 Laptop", description="Work laptop", quantity=2
            )
            db.session.add(item1)
            db.session.commit()

            self.u1_id = u1.id
            self.admin_id = admin.id
            self.item1_id = item1.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()

    def _extract_csrf(self, html: str) -> str:
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        self.assertIsNotNone(match, "CSRF token input not found in HTML response")
        return match.group(1)

    def _post_login(self, client, username: str, password: str, ip: str):
        get_resp = client.get("/login", environ_base={"REMOTE_ADDR": ip})
        self.assertEqual(get_resp.status_code, 200)
        token = self._extract_csrf(get_resp.get_data(as_text=True))
        return client.post(
            "/login",
            data={"username": username, "password": password, "csrf_token": token},
            environ_base={"REMOTE_ADDR": ip},
            follow_redirects=False,
        )

    def test_rate_limit_blocks_same_ip_only_and_logs_anonymous_actor(self):
        for _ in range(5):
            r = self._post_login(self.client, "user1", "WrongPass!", "10.0.0.1")
            self.assertEqual(r.status_code, 401)

        # 6th attempt from the same IP is rejected with 429 even with valid password
        blocked = self._post_login(self.client, "user1", "Password123!", "10.0.0.1")
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.headers.get("Retry-After"), "300")

        # Another IP logging in as user1 is NOT locked out
        other_client = self.app.test_client()
        allowed = self._post_login(other_client, "user1", "Password123!", "10.0.0.2")
        self.assertEqual(allowed.status_code, 302)

        with self.app.app_context():
            logs = db.session.scalars(
                select(AuditLog).where(AuditLog.action.like("login_rate_limited:%"))
            ).all()
            self.assertEqual(len(logs), 1)
            self.assertIsNone(logs[0].user_id)
            self.assertEqual(logs[0].action, "login_rate_limited:user1@10.0.0.1")

    def test_successful_login_resets_ip_failure_counter(self):
        ip = "10.0.0.3"
        for _ in range(3):
            self.assertEqual(self._post_login(self.client, "user1", "Wrong!", ip).status_code, 401)

        # Succeed on 4th attempt, then log out
        self.assertEqual(self._post_login(self.client, "user1", "Password123!", ip).status_code, 302)
        dash = self.client.get("/dashboard", environ_base={"REMOTE_ADDR": ip})
        logout_token = self._extract_csrf(dash.get_data(as_text=True))
        self.client.post(
            "/logout",
            data={"csrf_token": logout_token},
            environ_base={"REMOTE_ADDR": ip},
        )

        # 3 more failures should NOT lock out because prior 3 failures were reset on success
        for _ in range(3):
            self.assertEqual(self._post_login(self.client, "user1", "Wrong!", ip).status_code, 401)
        self.assertEqual(self._post_login(self.client, "user1", "Password123!", ip).status_code, 302)

    def test_admin_rbac_and_item_deletion(self):
        # Anonymous -> redirect to /login
        anon = self.client.get("/admin/", follow_redirects=False)
        self.assertEqual(anon.status_code, 302)
        self.assertIn("/login", anon.headers["Location"])

        # Standard user -> 403
        self._post_login(self.client, "user1", "Password123!", "10.0.0.4")
        std_resp = self.client.get("/admin/", environ_base={"REMOTE_ADDR": "10.0.0.4"})
        self.assertEqual(std_resp.status_code, 403)

        # Admin -> 200 and can delete any user's item
        admin_client = self.app.test_client()
        self._post_login(admin_client, "admin", "AdminPass123!", "10.0.0.5")
        adm_resp = admin_client.get("/admin/", environ_base={"REMOTE_ADDR": "10.0.0.5"})
        self.assertEqual(adm_resp.status_code, 200)
        body = adm_resp.get_data(as_text=True)
        self.assertIn("U1 Laptop", body)
        self.assertIn("admin:inventory.admin_dashboard", body)

        csrf_token = self._extract_csrf(body)
        del_resp = admin_client.post(
            f"/admin/items/{self.item1_id}/delete",
            data={"csrf_token": csrf_token},
            environ_base={"REMOTE_ADDR": "10.0.0.5"},
            follow_redirects=False,
        )
        self.assertEqual(del_resp.status_code, 302)
        with self.app.app_context():
            self.assertIsNone(db.session.get(InventoryItem, self.item1_id))


if __name__ == "__main__":
    unittest.main()
