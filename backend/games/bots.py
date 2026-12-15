import random
from .deck import evaluate_poker_hand

RANK_VALUES = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8,
    "9": 9, "10": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}


def _card_rank(card: str) -> int:
    return RANK_VALUES[card[:-1]]


def _card_suit(card: str) -> str:
    return card[-1]


def _preflop_strength(hole_cards: list[str]) -> float:
    
    r1, r2 = sorted([_card_rank(c) for c in hole_cards], reverse=True)
    suited = _card_suit(hole_cards[0]) == _card_suit(hole_cards[1])
    gap = r1 - r2

    # Base score from highest card
    base_map = {14: 10, 13: 8, 12: 7, 11: 6}
    score = base_map.get(r1, r1 / 2.0)

    if r1 == r2:
        score = max(5.0, score * 2)
    else:
        if suited:
            score += 2.0
        if gap == 1:
            score += 1.0
        elif gap == 2:
            score -= 1.0
        elif gap == 3:
            score -= 2.0
        elif gap >= 4:
            score -= 4.0

    
    return max(0.0, min(1.0, score / 16.0))


def _has_draw(cards: list[str]) -> bool:
    
    if len(cards) < 5 or len(cards) >= 7:
        return False

  
    suits = [_card_suit(c) for c in cards]
    if any(suits.count(s) == 4 for s in set(suits)):
        return True

    
    ranks = sorted(set(_card_rank(c) for c in cards))
    if 14 in ranks:
        ranks = [1] + ranks
    for i in range(len(ranks) - 3):
        if ranks[i + 3] - ranks[i] == 3:
            return True

    return False


def _postflop_strength(hole_cards: list[str], community: list[str]) -> float:
    
    category, tiebreakers = evaluate_poker_hand(hole_cards + community)
   
    base = min(1.0, (category * 0.16) + (tiebreakers[0] / 14.0) * 0.12)
    if category < 2 and _has_draw(hole_cards + community):
        base = max(base, 0.42)
    return base


class PokerBot:

    PROFILES = {
        "tight_aggressive": {
            "vpip": 0.35,       
            "pfr": 0.62,        
            "aggression": 0.70, 
            "bluff_freq": 0.12,
        },
        "calling_station": {
            "vpip": 0.20,
            "pfr": 0.78,
            "aggression": 0.25,
            "bluff_freq": 0.04,
        },
        "maniac": {
            "vpip": 0.18,
            "pfr": 0.40,
            "aggression": 0.85,
            "bluff_freq": 0.35,
        },
        "balanced": {
            "vpip": 0.28,
            "pfr": 0.55,
            "aggression": 0.55,
            "bluff_freq": 0.16,
        },
    }

    def __init__(self, style: str = "balanced"):
        if style not in self.PROFILES:
            raise ValueError(f"Unknown bot style: {style}")
        self.style = style
        self.cfg = self.PROFILES[style]

    def decide(self, public_state: dict, hole_cards: list[str]) -> tuple[str, int]:
        to_call = public_state["to_call"]
        can_check = to_call == 0
        pot = max(public_state["pot"], 1)
        big_blind = public_state["big_blind"]
        current_bet = public_state["current_bet"]
        chips = public_state["self_chips"]
        community = public_state["community"]

        if chips <= 0:
            return ("check" if can_check else "fold", 0)

        pot_odds = to_call / (pot + to_call) if to_call > 0 else 0.0
        strength = (
            _preflop_strength(hole_cards)
            if not community
            else _postflop_strength(hole_cards, community)
        )

        
        raise_increment = max(big_blind * 2, int(pot * 0.65))
        raise_to = current_bet + raise_increment
        can_raise = chips > to_call + big_blind

        # 1. Strong hand 
        if strength >= self.cfg["pfr"]:
            if can_raise and random.random() < self.cfg["aggression"]:
                return ("raise", raise_to)
            return ("check" if can_check else "call", 0)

        # 2. Playable hand 
        if strength >= self.cfg["vpip"]:
            if can_check:
                
                if can_raise and random.random() < self.cfg["bluff_freq"]:
                    return ("raise", raise_to)
                return ("check", 0)
            if strength >= pot_odds * 1.15 or to_call <= big_blind:
                return ("call", 0)
            return ("fold", 0)

        # 3. Weak hand 
        if can_check:
            if can_raise and random.random() < (self.cfg["bluff_freq"] * 0.6):
                return ("raise", raise_to)
            return ("check", 0)

        if pot_odds <= 0.35 and strength >= pot_odds * 0.5:
            return ("call", 0)
        if can_raise and to_call <= big_blind * 2 and random.random() < self.cfg["bluff_freq"]:
            return ("raise", raise_to)

        return ("fold", 0)



tight_bot = PokerBot("tight_aggressive").decide
station_bot = PokerBot("calling_station").decide
maniac_bot = PokerBot("maniac").decide
balanced_bot = PokerBot("balanced").decide


def mixed_table_bot_policy(public_state: dict, hole_cards: list[str]) -> tuple[str, int]:
    seat_id = public_state.get("active_seat", 1)
    rotation = [tight_bot, station_bot, maniac_bot, balanced_bot]
    policy = rotation[seat_id % len(rotation)]
    return policy(public_state, hole_cards)