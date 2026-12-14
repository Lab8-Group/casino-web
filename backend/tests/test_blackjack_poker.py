import unittest

from games.blackjack_poker import compare_hands, evaluate_hand, settle_wager


class BlackjackPokerRulesTests(unittest.TestCase):
    def test_ace_is_eleven_when_it_keeps_hand_at_or_below_21(self):
        self.assertEqual(evaluate_hand(["AH", "9S"]).total, 20)
        self.assertEqual(evaluate_hand(["AH", "9S", "5D"]).total, 15)

    def test_special_and_split_hands_use_published_payouts(self):
        ordinary_pair = evaluate_hand(["AH", "AH"])
        split_pair = evaluate_hand(["AH", "AH"], was_split=True)
        blackjack = evaluate_hand(["AH", "10S"])
        split_blackjack = evaluate_hand(["AH", "10S"], was_split=True)

        self.assertEqual((ordinary_pair.rank, ordinary_pair.profit_numerator), (1, 3))
        self.assertEqual(ordinary_pair.total, 22)
        self.assertEqual((split_pair.rank, split_pair.profit_numerator), (3, 1))
        self.assertEqual((blackjack.rank, blackjack.profit_numerator), (2, 6))
        self.assertEqual((split_blackjack.rank, split_blackjack.profit_numerator), (4, 1))

    def test_same_total_pushes_and_higher_total_wins(self):
        self.assertEqual(compare_hands(["10S", "8D"], ["9S", "9D"]), "push")
        self.assertEqual(compare_hands(["10S", "9D"], ["9S", "9D"]), "win")

    def test_ace_hearts_pair_beats_other_hands_and_pushes_against_itself(self):
        self.assertEqual(compare_hands(["AH", "AH"], ["KS", "QD"]), "win")
        self.assertEqual(compare_hands(["AH", "AH"], ["AH", "AH"]), "push")

    def test_over_21_player_hand_only_pushes_against_three_card_26(self):
        self.assertEqual(compare_hands(["10S", "9D", "5C"], ["10H", "9H", "7H"]), "push")
        self.assertEqual(compare_hands(["10S", "9D", "5C"], ["10H", "9H"]), "loss")

    def test_settlement_returns_stake_plus_the_published_win(self):
        blackjack = settle_wager(500, ["AH", "10S"], ["9S", "8D"])
        ordinary = settle_wager(500, ["10S", "9D"], ["9S", "8D"])
        push = settle_wager(500, ["10S", "8D"], ["9S", "9D"])

        self.assertEqual((blackjack.outcome, blackjack.payout_cents), ("win", 1100))
        self.assertEqual((ordinary.outcome, ordinary.payout_cents), ("win", 1000))
        self.assertEqual((push.outcome, push.payout_cents), ("push", 500))


if __name__ == "__main__":
    unittest.main()
