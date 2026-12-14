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
            "CASH_RELOAD_OPTIONS_CENTS": (20_000, 50_000, 100_000, 200_000),
            "CASH_RELOAD_LIMIT_CENTS": 20_000,
        })
        self.client = self.app.test_client()
        response = self.client.post("/api/auth/signup", json={
            "username": "reloadtester",
            "password": "ReloadTest123",
            "display_name": "Reload Tester",
        })
        self.assertEqual(response.status_code, 201, response.get_json())

    def test_reload_supports_all_configured_amounts_and_records_them(self):
        for amount_cents in (20_000, 50_000, 100_000, 200_000):
            with self.subTest(amount_cents=amount_cents):
                with self.app.app_context():
                    player = User.query.filter_by(username="reloadtester").one()
                    player.balance_cents = 20_000
                    db.session.query(Transaction).filter_by(
                        user_id=player.id,
                        kind="cash_reload",
                    ).delete()
                    db.session.commit()

                response = self.client.post(
                    "/api/player/cash-reload",
                    json={"amount_cents": amount_cents},
                )

                self.assertEqual(response.status_code, 200, response.get_json())
                self.assertEqual(response.get_json()["reload_cents"], amount_cents)
                self.assertEqual(
                    response.get_json()["user"]["balance_cents"],
                    20_000 + amount_cents,
                )

                with self.app.app_context():
                    player = User.query.filter_by(username="reloadtester").one()
                    transaction = Transaction.query.filter_by(
                        user_id=player.id,
                        kind="cash_reload",
                    ).one()
                    self.assertEqual(transaction.amount_cents, amount_cents)
                    self.assertEqual(
                        transaction.balance_after_cents,
                        20_000 + amount_cents,
                    )

    def test_reload_rejects_amounts_outside_available_options(self):
        with self.app.app_context():
            player = User.query.filter_by(username="reloadtester").one()
            player.balance_cents = 20_000
            db.session.commit()

        for amount_cents in (None, 10_000, 200_001, "20000", True):
            with self.subTest(amount_cents=amount_cents):
                response = self.client.post(
                    "/api/player/cash-reload",
                    json={"amount_cents": amount_cents},
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("$2,000", response.get_json()["error"])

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
