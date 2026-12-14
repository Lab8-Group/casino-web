import os
import unittest
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("PASSWORD_PEPPER", "blackjack-poker-test-pepper")

import app as backend


class RiggedDeck:
    def __init__(self, cards):
        self.deck = list(reversed(cards))

    def draw(self):
        return self.deck.pop()


class BlackjackPokerApiTests(unittest.TestCase):
    def setUp(self):
        self.app = backend.create_app({
            "TESTING": True,
            "SECRET_KEY": "blackjack-poker-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SEED_DEMO_PLAYER": False,
        })
        self.client = self.app.test_client()
        response = self.client.post("/api/auth/signup", json={
            "username": "decksidetester",
            "password": "DecksideTest123",
            "display_name": "Deckside Tester",
        })
        self.assertEqual(response.status_code, 201, response.get_json())

    def start_with_cards(self, cards):
        with patch.object(
            backend,
            "Deck_OfCards",
            side_effect=lambda num_decks=6: RiggedDeck(cards),
        ):
            return self.client.post("/api/blackjack-poker/start", json={
                "bet_cents": 500,
            })

    def test_ace_hearts_pair_is_22_and_pays_three_to_one(self):
        response = self.start_with_cards(["AH", "5S", "AH", "6D", "10D"])

        self.assertEqual(response.status_code, 200, response.get_json())
        game_round = response.get_json()["round"]
        self.assertEqual(game_round["status"], "finished")
        self.assertEqual(game_round["hands"][0]["total"], 22)
        self.assertEqual(game_round["hands"][0]["outcome"], "win")
        self.assertEqual(game_round["payout_cents"], 2000)

    def test_split_advances_between_hands_and_dealer_draws_are_persisted(self):
        response = self.start_with_cards([
            "8S", "5S", "8H", "6D", "3C", "4C", "10C",
        ])
        game_round = response.get_json()["round"]

        response = self.client.post("/api/blackjack-poker/action", json={
            "round_id": game_round["id"],
            "action": "split",
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        game_round = response.get_json()["round"]
        self.assertEqual(len(game_round["hands"]), 2)

        response = self.client.post("/api/blackjack-poker/action", json={
            "round_id": game_round["id"],
            "action": "stand",
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        game_round = response.get_json()["round"]
        self.assertEqual(game_round["active_hand"], 1)
        self.assertEqual(game_round["status"], "active")

        response = self.client.post("/api/blackjack-poker/action", json={
            "round_id": game_round["id"],
            "action": "stand",
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        game_round = response.get_json()["round"]
        self.assertEqual(game_round["dealer_cards"], ["5S", "6D", "10C"])
        self.assertEqual(game_round["dealer_total"], 21)
        self.assertEqual(game_round["status"], "finished")

    def test_over_21_pushes_against_three_card_dealer_26(self):
        response = self.start_with_cards([
            "10S", "10H", "9D", "6C", "3S", "10D",
        ])
        game_round = response.get_json()["round"]

        response = self.client.post("/api/blackjack-poker/action", json={
            "round_id": game_round["id"],
            "action": "hit",
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        game_round = response.get_json()["round"]
        self.assertEqual(game_round["hands"][0]["total"], 22)
        self.assertEqual(game_round["dealer_total"], 26)
        self.assertEqual(game_round["result"], "push")
        self.assertEqual(game_round["payout_cents"], 500)


if __name__ == "__main__":
    unittest.main()
