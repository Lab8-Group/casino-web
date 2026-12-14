from .deck import BLACKJACK, Deck_OfCards, is_blackjack, score_black_hand

DEALER_STANDS_ON = 17
SHOE_DECKS = 6
RESHUFFLE_THRESHOLD = 52
WIN_RETURN_MULTIPLIER = 2
BLACKJACK_RETURN_MULTIPLIER_NUMERATOR = 5
BLACKJACK_RETURN_MULTIPLIER_DENOMINATOR = 2

SUIT_TO_WORD = {"S": "spades", "H": "hearts", "D": "diamonds", "C": "clubs"}
WORD_TO_SUIT = {v: k for k, v in SUIT_TO_WORD.items()}


def _to_card_dict(card_str):
    if isinstance(card_str, dict):
        return card_str
    return {"rank": card_str[:-1], "suit": SUIT_TO_WORD[card_str[-1]]}


def _to_card_str(card_obj):
    if isinstance(card_obj, str):
        return card_obj
    return f"{card_obj['rank']}{WORD_TO_SUIT[card_obj['suit']]}"


class BlackjackTable:
    def __init__(self):
        self.deck = Deck_OfCards(num_decks=SHOE_DECKS)
        self.dealer_hand = []
        self.player_hand = []
        self.bet = 0
        self.status = "idle"
        self.outcome = None
        self.payout = 0

    @classmethod
    def from_round(cls, game_round):
        """Hydrate a BlackjackTable instance from a SQLAlchemy GameRound row."""
        table = cls()
        table.deck.deck = [_to_card_str(c) for c in (game_round.deck or [])]
        table.player_hand = [_to_card_str(c) for c in (game_round.player_cards or [])]
        table.dealer_hand = [_to_card_str(c) for c in (game_round.dealer_cards or [])]
        table.bet = game_round.bet_cents
        table.payout = game_round.payout_cents
        table.status = "playing" if game_round.status == "active" else "resolved"
        table.outcome = game_round.result
        return table

    def sync_to_round(self, game_round):
        """Write BlackjackTable state back onto a SQLAlchemy GameRound row."""
        game_round.bet_cents = self.bet
        game_round.payout_cents = self.payout
        game_round.player_cards = [_to_card_dict(c) for c in self.player_hand]
        game_round.dealer_cards = [_to_card_dict(c) for c in self.dealer_hand]
        game_round.player_total = score_black_hand(self.player_hand)
        game_round.dealer_total = score_black_hand(self.dealer_hand)

        if self.status == "playing":
            game_round.status = "active"
            game_round.dealer_hidden = True
            game_round.deck = list(self.deck.deck)
        else:
            game_round.status = "finished"
            game_round.dealer_hidden = False
            game_round.deck = []
            # Map BlackjackTable outcomes ("bust", "loss") to GameRound's "lose"
            outcome_map = {"bust": "lose", "loss": "lose"}
            game_round.result = outcome_map.get(self.outcome, self.outcome)

    def deal_round(self, bet_amount):
        if bet_amount <= 0:
            raise ValueError("Bet amount must be positive")

        if len(self.deck.deck) < RESHUFFLE_THRESHOLD:
            self.deck = Deck_OfCards(num_decks=SHOE_DECKS)

        self.dealer_hand = []
        self.player_hand = []
        self.outcome = None
        self.payout = 0
        self.bet = bet_amount

        while len(self.player_hand) < 2 and len(self.dealer_hand) < 2:
            self.player_hand.append(self.deck.draw())
            self.dealer_hand.append(self.deck.draw())

        if is_blackjack(self.player_hand) or is_blackjack(self.dealer_hand):
            self.resolve_round()
        else:
            self.status = "playing"

    def player_action(self, action):
        if self.status != "playing" or action not in ("hit", "stand", "double"):
            raise ValueError("Not a valid action")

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
        """Settle the hand; payout is the total returned, including the wager."""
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
            self.payout = (
                self.bet * BLACKJACK_RETURN_MULTIPLIER_NUMERATOR
                // BLACKJACK_RETURN_MULTIPLIER_DENOMINATOR
            )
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
            self.payout = self.bet * WIN_RETURN_MULTIPLIER
        elif player_score == dealer_score:
            self.outcome = "push"
            self.payout = self.bet
        else:
            self.outcome = "loss"
            self.payout = 0