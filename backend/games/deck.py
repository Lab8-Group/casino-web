from collections import Counter
from itertools import combinations
import secrets

SUITS = ("S", "H", "D", "C")
RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
BLACKJACK = 21
RANK_VALUES = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8,
    "9": 9, "10": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}


class Deck_OfCards:
    def __init__(self, num_decks=1):
        self.num_decks = num_decks
        self.deck = [
            f"{rank}{suit}"
            for _ in range(num_decks)
            for suit in SUITS
            for rank in RANKS
        ]
        self.shuffle()

    def shuffle(self):
        secrets.SystemRandom().shuffle(self.deck)

    def draw(self, count=1):
        if len(self.deck) < count:
            raise ValueError("Not enough cards left in the deck")
        if count == 1:
            return self.deck.pop()
        return [self.deck.pop() for _ in range(count)]


def score_black_hand(cards):
    score = 0
    aces = 0
    for card in cards:
        rank = card[:-1]
        if rank == "A":
            score += 11
            aces += 1
        elif rank in ("K", "Q", "J"):
            score += 10
        else:
            score += int(rank)

    while score > BLACKJACK and aces > 0:
        score -= 10
        aces -= 1

    return score


def is_blackjack(cards):
    return len(cards) == 2 and score_black_hand(cards) == BLACKJACK

def _score_five_card_hand(five_cards):
    values = sorted((RANK_VALUES[c[:-1]] for c in five_cards), reverse=True)
    suits = [c[-1] for c in five_cards]
    is_flush = len(set(suits)) == 1

    # Check straight 
    unique_vals = sorted(set(values), reverse=True)
    is_straight = False
    straight_high = 0
    if len(unique_vals) == 5:
        if unique_vals[0] - unique_vals[4] == 4:
            is_straight = True
            straight_high = unique_vals[0]
        elif unique_vals == [14, 5, 4, 3, 2]:
            is_straight = True
            straight_high = 5

    # Group ranks by frequency: [(count, rank_value), ...] sorted highest first
    counts = sorted(((cnt, val) for val, cnt in Counter(values).items()), reverse=True)
    freq = [count for count, _ in counts]
    tiebreakers = [val for _, val in counts]

    if is_straight and is_flush:
        return (8, straight_high)          # Straight Flush / Royal Flush
    if freq == [4, 1]:
        return (7, *tiebreakers)           # Four of a Kind
    if freq == [3, 2]:
        return (6, *tiebreakers)           # Full House
    if is_flush:
        return (5, *values)                # Flush
    if is_straight:
        return (4, straight_high)          # Straight
    if freq == [3, 1, 1]:
        return (3, *tiebreakers)           # Three of a Kind
    if freq == [2, 2, 1]:
        return (2, *tiebreakers)           # Two Pair
    if freq == [2, 1, 1, 1]:
        return (1, *tiebreakers)           # One Pair
    return (0, *values)                    # High Card


def evaluate_poker_hand(seven_cards):
   #Evaluates best score amongst the 5-card sets 
    return max(_score_five_card_hand(combo) for combo in combinations(seven_cards, 5))

#testers

#def Main():
#   deck1 = Deck_OfCards()
#   deck2 = Deck_OfCards()

#   print(deck1.deck)
#   print(deck1.draw())
#   print(deck1.deck)
#   print(deck2.deck)
 #  print(deck2.draw())
 #  print(deck2.deck)
 #  deck1.shuffle()
  # print(deck1.deck)
  # deck2.shuffle()
  # print(deck2.deck)


#Main()


