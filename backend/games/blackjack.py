from deck import Deck_OfCards, score_black_hand

class BlackjackTable:
    def __init__(self):
     self.deck = Deck_OfCards()
     self.dealer_hand = []
     self.player_hand = []
     self.bet = 0 
     self.status = "idle"
     self.outcome = None
     self.payout = 0

    def deal_round(self, bet_amount):
       if bet_amount <= 0:
        raise ValueError("Empty Balance")
        
       if len(self.deck.deck) < 15:
         self.deck = Deck_OfCards()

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

       if ((score_black_hand(self.player_hand) == 21) or (score_black_hand(self.dealer_hand) == 21)):
         self.resolve_round()
       else:
         self.status = "playing"
         #player_action(self,action)

    def player_action(self, action):
       if ((self.status != "playing") or action not in ("hit","stand", "double")):
        raise ValueError("Not valid action")

      #Actions
       if action == "hit":
         self.player_hand.append(self.deck.draw())
         score_black_hand(self.player_hand)

         #Resolve checkker
         if (score_black_hand(self.player_hand) > 21):
           self.outcome = "bust"
           self.payout = 0
           self.status = "resolved"

       elif action == "stand":
         self.resolve_round()


       elif action == "double":
         if len(self.player_hand) == 2:
           self.bet = self.bet * 2
           self.player_hand.append(self.deck.draw())
           score_black_hand(self.player_hand)
           if (score_black_hand(self.player_hand) > 21):
             self.outcome = "bust"
             self.payout = 0
             self.status = "resolved"
           else:
             self.resolve_round()
         else:
          raise ValueError("Can't double after hitting")
         


    def resolve_round(self):
      self.status = "resolved"
      #score_black_hand(self.dealer_hand)
      if len(self.player_hand) == 2 and (score_black_hand(self.player_hand) == 21 and score_black_hand(self.dealer_hand) != 21):
        self.outcome = "win"
        self.payout = int(self.bet * 2.5)

      else:
        if score_black_hand(self.dealer_hand) != 21:
         while score_black_hand(self.dealer_hand) < 17:
            self.dealer_hand.append(self.deck.draw())
            

      #Final Score
        if ((score_black_hand(self.dealer_hand) > 21) or (score_black_hand(self.player_hand) > score_black_hand(self.dealer_hand))) :
            self.outcome = "win"
            self.payout = self.bet * 2

        elif (score_black_hand(self.player_hand) == score_black_hand(self.dealer_hand)):
            self.outcome = "push"
            self.payout = self.bet
        elif (score_black_hand(self.player_hand) < score_black_hand(self.dealer_hand)):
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
         


