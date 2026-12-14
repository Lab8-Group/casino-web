import os
import unittest

os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("PASSWORD_PEPPER", "cash-reload-test-pepper")

import app as backend
from models import Transaction, User, db


class CashReloadApiTests(unittest.TestCase):
    def setUp(self):
        self.app = backend.create_app({
            "TESTING": True,
            "SECRET_KEY": "cash-reload-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SEED_DEMO_PLAYER": False,
            "CASH_RELOAD_CENTS": 100_000,
            "CASH_RELOAD_LIMIT_CENTS": 20_000,
        })
        self.client = self.app.test_client()
        response = self.client.post("/api/auth/signup", json={
            "username": "reloadtester",
            "password": "ReloadTest123",
            "display_name": "Reload Tester",
        })
        self.assertEqual(response.status_code, 201, response.get_json())

    def test_reload_credits_configured_play_money_and_records_transaction(self):
        with self.app.app_context():
            player = User.query.filter_by(username="reloadtester").one()
            player.balance_cents = 20_000
            db.session.commit()

        response = self.client.post("/api/player/cash-reload", json={})

        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["reload_cents"], 100_000)
        self.assertEqual(response.get_json()["user"]["balance_cents"], 120_000)

        with self.app.app_context():
            player = User.query.filter_by(username="reloadtester").one()
            transaction = Transaction.query.filter_by(
                user_id=player.id,
                kind="cash_reload",
            ).one()
            self.assertEqual(transaction.amount_cents, 100_000)
            self.assertEqual(transaction.balance_after_cents, 120_000)

    def test_reload_is_rejected_when_balance_is_over_limit(self):
        response = self.client.post("/api/player/cash-reload", json={})

        self.assertEqual(response.status_code, 409)
        self.assertIn("$200 or less", response.get_json()["error"])
        with self.app.app_context():
            player = User.query.filter_by(username="reloadtester").one()
            self.assertEqual(player.balance_cents, 100_000)
            self.assertEqual(
                Transaction.query.filter_by(user_id=player.id, kind="cash_reload").count(),
                0,
            )

    def test_reload_requires_a_signed_in_player(self):
        self.client.post("/api/auth/logout", json={})
        response = self.client.post("/api/player/cash-reload", json={})

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
