from dataclasses import dataclass
from typing import Mapping


_CARD_RANKS = frozenset(
    ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
)
_SUIT_ALIASES = {
    "S": "S",
    "SPADE": "S",
    "SPADES": "S",
    "H": "H",
    "HEART": "H",
    "HEARTS": "H",
    "D": "D",
    "DIAMOND": "D",
    "DIAMONDS": "D",
    "C": "C",
    "CLUB": "C",
    "CLUBS": "C",
}


@dataclass(frozen=True)
class HandValue:
    total: int
    rank: int | None
    name: str
    profit_numerator: int
    profit_denominator: int
    ace_hearts_pair: bool


@dataclass(frozen=True)
class Settlement:
    outcome: str
    payout_cents: int
    player_hand: HandValue
    dealer_hand: HandValue


def _normalize_card(card: str | Mapping[str, str]) -> tuple[str, str]:
    if isinstance(card, str):
        rank, suit = card[:-1].upper(), card[-1:].upper()
    else:
        rank = str(card.get("rank", "")).upper()
        suit = str(card.get("suit", "")).upper()

    normalized_suit = _SUIT_ALIASES.get(suit)
    if rank not in _CARD_RANKS or normalized_suit is None:
        raise ValueError(f"Invalid card: {card!r}")
    return rank, normalized_suit


def evaluate_hand(
    cards: list[str | Mapping[str, str]], was_split: bool = False
) -> HandValue:
    """Evaluate a hand using the Deckside Casino Blackjack Poker hand chart."""
    if not cards:
        raise ValueError("A hand must contain at least one card")

    normalized = [_normalize_card(card) for card in cards]
    aces_of_hearts = sum(rank == "A" and suit == "H" for rank, suit in normalized)
    ace_hearts_pair = len(normalized) == 2 and aces_of_hearts == 2

    values = [
        10 if rank in ("10", "J", "Q", "K") else 1 if rank == "A" else int(rank)
        for rank, _ in normalized
    ]
    total = sum(values)
    if any(rank == "A" for rank, _ in normalized) and total + 10 <= 21:
        total += 10

    if ace_hearts_pair:
        total = 22
        if was_split:
            return HandValue(total, 3, "split_ace_hearts_pair", 1, 1, True)
        return HandValue(total, 1, "ace_hearts_pair", 3, 1, True)

    blackjack = (
        len(normalized) == 2
        and any(rank == "A" for rank, _ in normalized)
        and any(rank in ("10", "J", "Q", "K") for rank, _ in normalized)
    )
    if blackjack:
        if was_split:
            return HandValue(total, 4, "split_blackjack", 1, 1, False)
        return HandValue(total, 2, "blackjack", 6, 5, False)

    if 12 <= total <= 21:
        return HandValue(total, 5 + 21 - total, f"total_{total}", 1, 1, False)
    return HandValue(total, None, "over_21", 1, 1, False)


def compare_hands(
    player_cards: list[str | Mapping[str, str]],
    dealer_cards: list[str | Mapping[str, str]],
    *,
    player_was_split: bool = False,
    dealer_was_split: bool = False,
) -> str:
    """Return win, loss, or push according to the page's showdown conditions."""
    player = evaluate_hand(player_cards, was_split=player_was_split)
    dealer = evaluate_hand(dealer_cards, was_split=dealer_was_split)

    if player.ace_hearts_pair and dealer.ace_hearts_pair:
        return "push"
    if player.ace_hearts_pair:
        return "win"
    if dealer.ace_hearts_pair:
        return "loss"

    if player.total > 21:
        if dealer.total == 26 and len(dealer_cards) == 3:
            return "push"
        return "loss"
    if dealer.total > 21:
        return "win"
    if player.total == dealer.total:
        return "push"
    return "win" if player.total > dealer.total else "loss"


def settle_wager(
    bet_cents: int,
    player_cards: list[str | Mapping[str, str]],
    dealer_cards: list[str | Mapping[str, str]],
    *,
    player_was_split: bool = False,
    dealer_was_split: bool = False,
) -> Settlement:
    """Settle a wager; payout_cents is the total returned, including the bet."""
    if isinstance(bet_cents, bool) or not isinstance(bet_cents, int) or bet_cents <= 0:
        raise ValueError("Bet amount must be a positive integer number of cents")

    player = evaluate_hand(player_cards, was_split=player_was_split)
    dealer = evaluate_hand(dealer_cards, was_split=dealer_was_split)
    outcome = compare_hands(
        player_cards,
        dealer_cards,
        player_was_split=player_was_split,
        dealer_was_split=dealer_was_split,
    )

    if outcome == "push":
        payout = bet_cents
    elif outcome == "loss":
        payout = 0
    else:
        payout = bet_cents + (
            bet_cents * player.profit_numerator // player.profit_denominator
        )

    return Settlement(outcome, payout, player, dealer)
