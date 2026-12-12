# blackjack.py - rules and payouts for one hand

from .deck import BLACKJACK, draw_card, hand_value, is_blackjack

DEALER_STANDS_ON = 17


def dealer_should_hit(cards):
    return hand_value(cards)[0] < DEALER_STANDS_ON


def play_dealer(deck, dealer_cards):
    """Dealer draws until reaching 17 or busting. Cards are mutated in place."""
    while dealer_should_hit(dealer_cards):
        dealer_cards.append(draw_card(deck))
    return dealer_cards


def payout_for_blackjack(bet_cents):
    # Blackjack pays 3:2, so the total returned is 2.5x the bet.
    return bet_cents * 5 // 2


def settle_hand(player_cards, dealer_cards, bet_cents):
    """Return (result, payout_cents, dealer_total). Payout includes the stake."""
    player_total, _ = hand_value(player_cards)
    dealer_total, _ = hand_value(dealer_cards)

    if player_total > BLACKJACK:
        return "lose", 0, dealer_total
    if is_blackjack(player_cards) and is_blackjack(dealer_cards):
        return "push", bet_cents, dealer_total
    if is_blackjack(player_cards):
        return "blackjack", payout_for_blackjack(bet_cents), dealer_total
    if is_blackjack(dealer_cards):
        return "lose", 0, dealer_total
    if dealer_total > BLACKJACK or player_total > dealer_total:
        return "win", bet_cents * 2, dealer_total
    if player_total == dealer_total:
        return "push", bet_cents, dealer_total
    return "lose", 0, dealer_total
