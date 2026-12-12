import random
from collections import Counter
from itertools import combinations

suits = ("C", "H", "S", "D")
ranks = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
Rank_Values = {r: i for i, r in enumerate(ranks,start =2)}
class Deck_OfCards:
    
    

    def __init__(self):
        self.deck =  [f"{cards}{suit}" for suit in suits for cards in ranks]
        self.shuffle()


    # cards = ["AD", "2D","3D", "4D", "5D", "6D", "7D", "8D","9D","10D", "JD", "QD", "KD","AS", "2S","3S", "4S", "5S", "6S", "7S", "8S","9S","10S", "JS", "QS", "KS", "AC", "2C","3C", "4C", "5C", "6C", "7C", "8C","9C","10C", "JC", "QC", "KC", "AH", "2H","3H", "4H", "5H", "6H", "7H", "8H","9H","10H", "JH", "QH", "KH" ]

    def shuffle(self):
      for i in range(len(self.deck) -1, 0 , -1):
        j = random.randint(0,i)
        self.deck[i], self.deck[j] = self.deck[j], self.deck[i]

    def draw(self, count=1):
       if count > len(self.deck):
         raise ValueError("No cards left")     
       
       drawn = [self.deck.pop() for _ in range(count)]

       return drawn[0] if count == 1 else drawn


    
        
def score_black_hand(cards):
   score = 0
   aces = 0
   for card in cards:
    rank = card[:-1]
    if (rank == "A"):
     score += 11
     aces += 1
    elif rank in ("K","Q","J"):
     score +=  10 
    else:
     score += int(rank)
   while score > 21 and aces > 0:
     score -= 10
     aces -= 1

   return score   

def _score_five_card_hand(five_cards):
    values = sorted((Rank_Values[c[:-1]] for c in five_cards), reverse=True)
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

def main():
   deck1 = Deck_OfCards()
   deck2 = Deck_OfCards()

   print(deck1)
   print(deck1.draw())
   print(deck2)
   print(deck2.draw())
   print(Deck_OfCards.shuffle(deck1))
   print(Deck_OfCards.shuffle(deck2))
    


