import unittest

from games.blackjack import BlackjackTable


class BlackjackPayoutTests(unittest.TestCase):
    def make_table(self, player_hand, dealer_hand, bet_cents=5000):
        table = BlackjackTable()
        table.player_hand = player_hand
        table.dealer_hand = dealer_hand
        table.bet = bet_cents
        return table

    def test_regular_win_returns_wager_plus_equal_winnings(self):
        table = self.make_table(["10S", "9D"], ["10H", "7C"])

        table.resolve_round()

        self.assertEqual(table.outcome, "win")
        self.assertEqual(table.payout, 10_000)

    def test_natural_blackjack_returns_wager_plus_three_to_two_profit(self):
        table = self.make_table(["AH", "KD"], ["10H", "7C"])

        table.resolve_round()

        self.assertEqual(table.outcome, "blackjack")
        self.assertEqual(table.payout, 12_500)

    def test_push_returns_original_wager(self):
        table = self.make_table(["10S", "8D"], ["9H", "9C"])

        table.resolve_round()

        self.assertEqual(table.outcome, "push")
        self.assertEqual(table.payout, 5_000)


if __name__ == "__main__":
    unittest.main()
