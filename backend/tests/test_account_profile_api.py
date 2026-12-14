import os
import unittest

os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("PASSWORD_PEPPER", "profile-test-pepper")

import app as backend


class AccountProfileApiTests(unittest.TestCase):
    def setUp(self):
        self.app = backend.create_app({
            "TESTING": True,
            "SECRET_KEY": "profile-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SEED_DEMO_PLAYER": False,
        })
        self.client = self.app.test_client()
        self.other_client = self.app.test_client()

        signup = self.client.post("/api/auth/signup", json={
            "username": "profileuser",
            "password": "OriginalPass123",
            "display_name": "Profile User",
        })
        other_signup = self.other_client.post("/api/auth/signup", json={
            "username": "takenuser",
            "password": "OtherUserPass123",
            "display_name": "Other User",
        })
        self.assertEqual(signup.status_code, 201)
        self.assertEqual(other_signup.status_code, 201)

    def test_update_username_name_and_password(self):
        response = self.client.post("/api/auth/profile", json={
            "username": "updateduser",
            "display_name": "Updated Name",
            "current_password": "OriginalPass123",
            "new_password": "ChangedPass123",
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["user"]["username"], "updateduser")
        self.assertEqual(response.get_json()["user"]["display_name"], "Updated Name")
        current_account = self.client.get("/api/auth/me").get_json()["user"]
        self.assertEqual(current_account["username"], "updateduser")
        self.assertEqual(current_account["display_name"], "Updated Name")

        old_login = self.app.test_client().post("/api/auth/login", json={
            "username": "profileuser",
            "password": "OriginalPass123",
        })
        new_login = self.app.test_client().post("/api/auth/login", json={
            "username": "updateduser",
            "password": "ChangedPass123",
        })
        self.assertEqual(old_login.status_code, 401)
        self.assertEqual(new_login.status_code, 200)

    def test_username_only_change_is_persisted(self):
        response = self.client.post("/api/auth/profile", json={
            "username": "renameduser",
            "display_name": "Profile User",
            "current_password": "OriginalPass123",
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(
            self.client.get("/api/auth/me").get_json()["user"]["username"],
            "renameduser",
        )

    def test_profile_update_requires_current_password_and_unique_username(self):
        wrong_password = self.client.post("/api/auth/profile", json={
            "username": "updateduser",
            "display_name": "Updated Name",
            "current_password": "WrongPassword",
        })
        duplicate_username = self.client.post("/api/auth/profile", json={
            "username": "takenuser",
            "display_name": "Profile User",
            "current_password": "OriginalPass123",
        })
        invalid_password = self.client.post("/api/auth/profile", json={
            "username": "profileuser",
            "display_name": "Profile User",
            "current_password": "OriginalPass123",
            "new_password": "short",
        })
        self.assertEqual(wrong_password.status_code, 403)
        self.assertEqual(duplicate_username.status_code, 409)
        self.assertEqual(invalid_password.status_code, 400)


if __name__ == "__main__":
    unittest.main()
