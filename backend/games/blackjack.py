from deck import BLACKJACK, Deck_OfCards, is_blackjack, score_black_hand


DEALER_STANDS_ON = 17
SHOE_DECKS = 6
RESHUFFLE_THRESHOLD = 52
class BlackjackTable:
    def __init__(self):
     self.deck = Deck_OfCards(num_decks=SHOE_DECKS)
     self.dealer_hand = []
     self.player_hand = []
     self.bet = 0 
     self.status = "idle"
     self.outcome = None
     self.payout = 0

    def deal_round(self, bet_amount):
       if bet_amount <= 0:
        raise ValueError("Empty Balance")
        
       if len(self.deck.deck) < RESHUFFLE_THRESHOLD:
         self.deck = Deck_OfCards(num_decks=SHOE_DECKS)

        #reset
       self.dealer_hand = []
       self.player_hand = []
       self.outcome = None
       self.payout = 0
       self.bet = bet_amount

        #Initial Dealing
       while ((len(self.player_hand) < 2) and (len(self.dealer_hand) < 2)):
         self.dealer_hand.append(self.deck.draw())
         self.player_hand.append(self.deck.draw())


       #score_black_hand(self.player_hand)
       #score_black_hand(self.dealer_hand)

       if is_blackjack(self.player_hand) or is_blackjack(self.dealer_hand):
            self.resolve_round()
       else:
            self.status = "playing"

    def player_action(self, action):
       if ((self.status != "playing") or action not in ("hit","stand", "double")):
        raise ValueError("Not valid action")

      #Actions
       if action == "hit":
         self.player_hand.append(self.deck.draw())
         if score_black_hand(self.player_hand) > BLACKJACK:
           self.outcome = "bust"
           self.payout = 0
           self.status = "resolved"


       elif action == "stand":
         self.resolve_round()


       elif action == "double":
            if len(self.player_hand) != 2:
                raise ValueError("Cannot double after hitting")
            self.bet *= 2
            self.player_hand.append(self.deck.draw())
            if score_black_hand(self.player_hand) > BLACKJACK:
                self.outcome = "bust"
                self.payout = 0
                self.status = "resolved"
            else:
                self.resolve_round()
      


    def resolve_round(self):
        self.status = "resolved"
        player_score = score_black_hand(self.player_hand)

        if player_score > BLACKJACK:
            self.outcome = "bust"
            self.payout = 0
            return

        if is_blackjack(self.player_hand) and is_blackjack(self.dealer_hand):
            self.outcome = "push"
            self.payout = self.bet
            return

        if is_blackjack(self.player_hand):
            self.outcome = "blackjack"
            self.payout = self.bet * 5 // 2
            return

        if is_blackjack(self.dealer_hand):
            self.outcome = "loss"
            self.payout = 0
            return

        while score_black_hand(self.dealer_hand) < DEALER_STANDS_ON:
            self.dealer_hand.append(self.deck.draw())

        dealer_score = score_black_hand(self.dealer_hand)

        if dealer_score > BLACKJACK or player_score > dealer_score:
            self.outcome = "win"
            self.payout = self.bet * 2
        elif player_score == dealer_score:
            self.outcome = "push"
            self.payout = self.bet
        else:
            self.outcome = "loss"
            self.payout = 0

    def to_dict(self):
      if self.status == "playing":  
        return {
            "status": self.status,
            "bet": self.bet,
            "player_hand": self.player_hand,
            "player_score": score_black_hand(self.player_hand),
            "dealer_hand": [self.dealer_hand[0], "HIDDEN"],
            "dealer_score": score_black_hand([self.dealer_hand[0]]),
            "outcome": self.outcome,
            "payout": self.payout,
        }
      return {
                 "status": self.status,
                 "bet": self.bet,
                 "player_hand": self.player_hand,
                 "player_score": score_black_hand(self.player_hand),
                 "dealer_hand": self.dealer_hand,
                 "dealer_score": score_black_hand(self.dealer_hand),
                 "outcome": self.outcome,
                 "payout": self.payout,
             } 
         


