# deck.py - a six-deck blackjack shoe

import secrets

SUITS = ("spades", "hearts", "diamonds", "clubs")
RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
RANK_VALUES = {
    "A": 11, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6,
    "7": 7, "8": 8, "9": 9, "10": 10, "J": 10, "Q": 10, "K": 10,
}

BLACKJACK = 21
DECKS_IN_SHOE = 6


def new_shoe(decks=DECKS_IN_SHOE):
    """Build a shuffled shoe. The deck lives on the server, never the browser."""
    cards = [
        {"rank": rank, "suit": suit}
        for _ in range(decks)
        for suit in SUITS
        for rank in RANKS
    ]
    secrets.SystemRandom().shuffle(cards)
    return cards


def draw_card(deck):
    if not deck:
        raise ValueError("The shoe is empty")
    return deck.pop()


def hand_value(cards):
    """Return (best total, is_soft). Aces count as 11 until the hand would bust."""
    total = sum(RANK_VALUES[card["rank"]] for card in cards)
    aces = sum(1 for card in cards if card["rank"] == "A")
    while total > BLACKJACK and aces:
        total -= 10
        aces -= 1
    return total, aces > 0


def is_blackjack(cards):
    return len(cards) == 2 and hand_value(cards)[0] == BLACKJACK
