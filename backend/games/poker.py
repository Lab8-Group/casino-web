import random
from .deck import Deck_OfCards, evaluate_poker_hand, RANK_VALUES
from .bots import mixed_table_bot_policy

STAGES = ("preflop", "flop", "turn", "river", "showdown")


HAND_RANK_LABELS = {
    0: "High Card",
    1: "One Pair",
    2: "Two Pair",
    3: "Three of a Kind",
    4: "Straight",
    5: "Flush",
    6: "Full House",
    7: "Four of a Kind",
    8: "Straight Flush",
}


def describe_viewer_hand(hand, community, num_opponents=1):
    if not hand or len(hand) < 2:
        return None

    win_chance = _estimate_win_chance(hand, community, num_opponents)

    
    if len(community) < 3:
        v1, v2 = RANK_VALUES[hand[0][:-1]], RANK_VALUES[hand[1][:-1]]
        high, low = max(v1, v2), min(v1, v2)
        suited = hand[0][-1] == hand[1][-1]
        if v1 == v2:
            tier = "Premium Pocket Pair" if high >= 10 else "Pocket Pair"
        elif high == 14 and low >= 10:
            tier = "Premium Broadway"
        elif high >= 12 and low >= 10:
            tier = "Strong Broadway"
        elif suited and (high - low) == 1 and low >= 6:
            tier = "Suited Connector"
        elif high == 14:
            tier = "Ace-High"
        else:
            tier = "Speculative Hand"
        return {"rank": None, "label": tier, "win_chance": win_chance}

    
    score = evaluate_poker_hand(hand + community)
    rank_idx = score[0]
    label = HAND_RANK_LABELS[rank_idx]
    if rank_idx == 8 and score[1] == 14:
        label = "Royal Flush"
    return {"rank": rank_idx, "label": label, "win_chance": win_chance}


def _estimate_win_chance(hand, community, num_opponents, trials=400):
    if num_opponents <= 0:
        return 100
    known = set(hand + community)
    deck = [
        f"{r}{s}"
        for r in RANK_VALUES
        for s in ("S", "H", "D", "C")
        if f"{r}{s}" not in known
    ]
    seed_key = f"{sorted(hand)}|{sorted(community)}|{num_opponents}"
    rng = random.Random(seed_key)
    needed_board = 5 - len(community)
    needed_total = needed_board + (2 * num_opponents)
    wins = 0.0

    for _ in range(trials):
        drawn = rng.sample(deck, needed_total)
        board = community + drawn[:needed_board]
        hero_score = evaluate_poker_hand(hand + board)

        beat_all = True
        ties = 1
        idx = needed_board
        for _ in range(num_opponents):
            opp_hand = drawn[idx : idx + 2]
            idx += 2
            opp_score = evaluate_poker_hand(opp_hand + board)
            if opp_score > hero_score:
                beat_all = False
                break
            elif opp_score == hero_score:
                ties += 1

        if beat_all:
            wins += 1.0 / ties

    return round((wins / trials) * 100)
class PokerTable:
    def __init__(
        self,
        small_blind=50,
        big_blind=100,
        bot_policy=mixed_table_bot_policy,
        human_mode=False,
        room_code=None,
        max_players=6,
        buy_in_cents=0,
        host_user_id=None,
    ):
        self.deck = Deck_OfCards(num_decks=1)
        self.community = []
        self.bet = 0
        self.small_blind = small_blind
        self.big_blind = big_blind
        self.human_mode = human_mode
        self.room_code = room_code
        self.max_players = max_players
        self.buy_in_cents = buy_in_cents
        self.host_user_id = host_user_id
        self.bot_policy = bot_policy
        self.status = "idle"
        self.pot = 0
        self.seats = []
        self.chat_messages = []
        self.dealer_idx = 0
        self.active_seat = 0
        self.winners = []

    def _make_seat(self, seat_id, name="Blank", chips=0, is_bot=False, user_id=None):
        return {
            "seat_id": seat_id,
            "user_id": user_id,
            "name": name,
            "is_bot": is_bot,
            "chips": chips,
            "hand": [],
            "acted": False,
            "current_bet": 0,
            "folded": False,
            "all_in": False,
        }

    def add_seat(self, name, chips, is_bot=False, user_id=None):
        seat_id = len(self.seats)
        seat = self._make_seat(
            seat_id=seat_id,
            name=name,
            chips=chips,
            is_bot=is_bot,
            user_id=user_id,
        )
        self.seats.append(seat)
        return seat

    def _next_eligible_seat(self, start_idx, include_all_in=False):
        n = len(self.seats)
        for offset in range(1, n + 1):
            idx = (start_idx + offset) % n
            seat = self.seats[idx]
            if seat["folded"] or (seat["chips"] == 0 and not seat["all_in"]):
                continue
            if not include_all_in and seat["all_in"]:
                continue
            return idx
        return None

    def _post_blind(self, seat_idx, blind_amount):
        seat = self.seats[seat_idx]
        posted = min(seat["chips"], blind_amount)
        seat["chips"] -= posted
        seat["current_bet"] += posted
        self.pot += posted
        if seat["chips"] == 0:
            seat["all_in"] = True
        return posted

    def start_hand(self):
        funded = [s for s in self.seats if s["chips"] > 0]
        if len(funded) < 2:
            raise ValueError("At least 2 players with chips are required to start a hand")

        self.deck = Deck_OfCards(num_decks=1)
        self.community = []
        self.bet = 0
        self.pot = 0
        self.winners = []
        self.status = "preflop"

        for seat in self.seats:
            seat["hand"] = []
            seat["acted"] = False
            seat["current_bet"] = 0
            seat["folded"] = seat["chips"] == 0
            seat["all_in"] = False

        # Rotate dealer button to next funded seat
        self.dealer_idx = self._next_eligible_seat(self.dealer_idx, include_all_in=True)

        # Heads-up (2 players): dealer posts SB, other posts BB; 3+ players: left of dealer posts SB, next posts BB
        if len(funded) == 2:
            sb_idx = self.dealer_idx
            bb_idx = self._next_eligible_seat(sb_idx, include_all_in=True)
        else:
            sb_idx = self._next_eligible_seat(self.dealer_idx, include_all_in=True)
            bb_idx = self._next_eligible_seat(sb_idx, include_all_in=True)

        sb_posted = self._post_blind(sb_idx, self.small_blind)
        bb_posted = self._post_blind(bb_idx, self.big_blind)
        self.bet = max(sb_posted, bb_posted)

        # Deal 2 hole cards to each active seat
        for _ in range(2):
            for seat in self.seats:
                if not seat["folded"]:
                    seat["hand"].append(self.deck.draw())

        # First to act preflop is left of Big Blind
        first_actor = self._next_eligible_seat(bb_idx, include_all_in=False)
        if first_actor is None:
            self._runout_to_showdown()
        else:
            self.active_seat = first_actor
            self._run_bot_turns()

    def apply_action(self, seat_id, action, amount=0):
        if self.status in ("idle", "showdown"):
            raise ValueError("No active hand in progress")
        if seat_id != self.active_seat:
            raise ValueError("Not this seat's turn")

        seat = self.seats[seat_id]
        if seat["folded"] or seat["all_in"]:
            raise ValueError("Seat cannot act")

        action = action.lower()
        to_call = max(0, self.bet - seat["current_bet"])

        if action == "fold":
            seat["folded"] = True
            seat["acted"] = True

        elif action == "check":
            if to_call > 0:
                raise ValueError("Cannot check when facing a bet")
            seat["acted"] = True

        elif action == "call":
            if to_call == 0:
                raise ValueError("Nothing to call; check instead")
            paid = min(seat["chips"], to_call)
            seat["chips"] -= paid
            seat["current_bet"] += paid
            self.pot += paid
            seat["acted"] = True
            if seat["chips"] == 0:
                seat["all_in"] = True

        elif action == "raise":
            # `amount` is the total street bet the player wants to raise TO
            min_raise_to = self.bet + self.big_blind
            max_raise_to = seat["current_bet"] + seat["chips"]
            if max_raise_to <= self.bet:
                raise ValueError("Insufficient chips to raise; call or all-in instead")
            target_bet = max(min(int(amount), max_raise_to), min(min_raise_to, max_raise_to))
            added = target_bet - seat["current_bet"]

            seat["chips"] -= added
            seat["current_bet"] = target_bet
            self.pot += added
            self.bet = target_bet
            if seat["chips"] == 0:
                seat["all_in"] = True

            # Re-open action for all other active seats
            for other in self.seats:
                if not other["folded"] and not other["all_in"]:
                    other["acted"] = False
            seat["acted"] = True

        else:
            raise ValueError("Action must be fold, check, call, or raise")

        self._advance_turn_or_street()

    def _advance_turn_or_street(self):
        contenders = [s for s in self.seats if not s["folded"]]
        if len(contenders) == 1:
            winner = contenders[0]
            winner["chips"] += self.pot
            self.winners = [{"seat_id": winner["seat_id"], "name": winner["name"], "amount": self.pot, "reason": "opponents_folded"}]
            self.pot = 0
            self.status = "showdown"
            return

        can_act = [s for s in contenders if not s["all_in"]]
        street_done = all(s["acted"] and s["current_bet"] == self.bet for s in can_act)

        if street_done:
            if len(can_act) <= 1 or self.status == "river":
                self._runout_to_showdown()
                return

            # Advance to next betting street
            next_stage = STAGES[STAGES.index(self.status) + 1]
            self.status = next_stage
            self.bet = 0
            for s in self.seats:
                s["current_bet"] = 0
                s["acted"] = False

            if next_stage == "flop":
                self.community.extend(self.deck.draw(3))
            elif next_stage in ("turn", "river"):
                self.community.append(self.deck.draw())

            next_actor = self._next_eligible_seat(self.dealer_idx, include_all_in=False)
            if next_actor is None:
                self._runout_to_showdown()
                return
            self.active_seat = next_actor
        else:
            next_actor = self._next_eligible_seat(self.active_seat, include_all_in=False)
            if next_actor is None:
                self._runout_to_showdown()
                return
            self.active_seat = next_actor

        self._run_bot_turns()

    def _run_bot_turns(self):

        while self.status not in ("idle", "showdown"):
            seat = self.seats[self.active_seat]
            if not seat["is_bot"] or seat["folded"] or seat["all_in"]:
                break

            to_call = max(0, self.bet - seat["current_bet"])
            public_state = {
                "active_seat": self.active_seat,
                "stage": self.status,
                "community": list(self.community),
                "pot": self.pot,
                "current_bet": self.bet,
                "to_call": to_call,
                "big_blind": self.big_blind,
                "self_chips": seat["chips"],
                "self_current_bet": seat["current_bet"],
                "seats": [
                    {
                        "seat_id": s["seat_id"],
                        "name": s["name"],
                        "chips": s["chips"],
                        "current_bet": s["current_bet"],
                        "folded": s["folded"],
                        "all_in": s["all_in"],
                    }
                    for s in self.seats
                ],
            }

            try:
                action, amount = self.bot_policy(public_state, list(seat["hand"]))
                self.apply_action(seat["seat_id"], action, amount)
            except Exception:
                # Safe fallback if a custom bot raises an error or picks an illegal action
                fallback = "check" if to_call == 0 else "fold"
                self.apply_action(seat["seat_id"], fallback, 0)

    def _runout_to_showdown(self):
        while len(self.community) < 5:
            self.community.append(self.deck.draw())
        self.status = "showdown"
        self._resolve_showdown()

    def _resolve_showdown(self):
        contenders = [s for s in self.seats if not s["folded"]]
        scored = [(evaluate_poker_hand(s["hand"] + self.community), s) for s in contenders]
        best_rank = max(rank for rank, _ in scored)
        winning_seats = [s for rank, s in scored if rank == best_rank]

        share = self.pot // len(winning_seats)
        remainder = self.pot % len(winning_seats)

        self.winners = []
        for idx, s in enumerate(winning_seats):
            payout = share + (1 if idx < remainder else 0)
            s["chips"] += payout
            self.winners.append({
                "seat_id": s["seat_id"],
                "name": s["name"],
                "amount": payout,
                "hand": list(s["hand"]),
                "rank": best_rank[0],
            })
        self.pot = 0

    def to_dict(self, viewer_seat_id=0):
        """Serialize table state for React, masking opponents' hole cards until showdown."""
        serialized_seats = []
        for s in self.seats:
            reveal = (
                s["seat_id"] == viewer_seat_id
                or (self.status == "showdown" and not s["folded"])
            )
            serialized_seats.append({
                "seat_id": s["seat_id"],
                "is_viewer": s["seat_id"] == viewer_seat_id,
                "name": s["name"],
                "is_bot": s["is_bot"],
                "chips": s["chips"],
                "hand": list(s["hand"]) if reveal else (["HIDDEN", "HIDDEN"] if s["hand"] else []),
                "current_bet": s["current_bet"],
                "folded": s["folded"],
                "all_in": s["all_in"],
            })

        viewer = self.seats[viewer_seat_id] if 0 <= viewer_seat_id < len(self.seats) else None
        is_viewer_turn = self.status not in ("idle", "showdown") and self.active_seat == viewer_seat_id
        to_call = max(0, self.bet - viewer["current_bet"]) if viewer else 0
        active_opponents = sum(
        1 for s in self.seats if s["seat_id"] != viewer_seat_id and not s["folded"] and s["hand"]
        )
        viewer_hand = describe_viewer_hand(viewer["hand"], self.community, active_opponents) if viewer else None
        
        return {
            "room_code": self.room_code,
            "human_mode": self.human_mode,
            "waiting": self.human_mode and self.status == "idle",
            "max_players": self.max_players,
            "status": self.status,
            "community": list(self.community),
            "pot": self.pot,
            "current_bet": self.bet,
            "small_blind": self.small_blind,
            "big_blind": self.big_blind,
            "dealer_idx": self.dealer_idx,
            "active_seat": self.active_seat,
            "to_call": to_call,
            "can_check": is_viewer_turn and to_call == 0,
            "can_call": is_viewer_turn and to_call > 0,
            "can_raise": is_viewer_turn and viewer is not None and (viewer["current_bet"] + viewer["chips"]) > self.bet,
            "viewer_hand": viewer_hand,
            "seats": serialized_seats,
            "winners": self.winners,
            "chat_messages": list(self.chat_messages),
        }