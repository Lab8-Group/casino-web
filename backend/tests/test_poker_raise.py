import unittest
from unittest.mock import patch

from games.bots import mixed_table_bot_policy
from games.poker import PokerTable


class PokerRaiseTests(unittest.TestCase):
    def test_raise_continues_to_flop_when_opponent_calls(self):
        def call_or_check(public_state, _hole_cards):
            return ("call", 0) if public_state["to_call"] else ("check", 0)

        table = PokerTable(small_blind=50, big_blind=100, bot_policy=call_or_check)
        table.add_seat("Player", 10000)
        table.add_seat("Bot", 10000, is_bot=True)
        table.start_hand()

        table.apply_action(seat_id=0, action="raise", amount=300)

        self.assertEqual(table.status, "flop")
        self.assertGreater(table.pot, 0)
        self.assertEqual(table.winners, [])

    def test_bots_call_marginal_hands_when_pot_odds_are_favorable(self):
        public_state = {
            "active_seat": 1,
            "stage": "preflop",
            "community": [],
            "pot": 300,
            "current_bet": 200,
            "to_call": 100,
            "big_blind": 100,
            "self_chips": 10000,
            "self_current_bet": 100,
            "seats": [],
        }

        with patch("games.bots.random.random", return_value=1):
            action, _amount = mixed_table_bot_policy(public_state, ["8C", "5D"])

        self.assertEqual(action, "call")


if __name__ == "__main__":
    unittest.main()
