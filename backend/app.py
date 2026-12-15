# app.py - Deckside Casino API and React host

import os
import re
import secrets
import threading
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

import click
from flask import Blueprint, Flask, current_app, jsonify, request, send_from_directory
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_cors import CORS
from sqlalchemy import create_engine, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from games.poker import PokerTable


from games.blackjack import BlackjackTable, _to_card_str
from games.deck import BLACKJACK, Deck_OfCards, score_black_hand
from games.blackjack_poker import evaluate_hand, settle_wager
from models import BlackjackPokerRound, GameRound, Transaction, User, db, utcnow

poker_tables: dict[int, PokerTable] = {}
poker_rooms: dict[str, PokerTable] = {}
poker_registry_lock = threading.RLock()
BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"

login_manager = LoginManager()
api = Blueprint("api", __name__, url_prefix="/api")

_operation_locks_guard = threading.Lock()
_operation_locks: dict[str, tuple[threading.RLock, int]] = {}


@contextmanager
def operation_lock(*keys):
    """Serialize only operations that share an account or poker table."""
    lock_keys = sorted(set(keys))
    locks = []
    with _operation_locks_guard:
        for key in lock_keys:
            entry = _operation_locks.get(key)
            if entry is None:
                entry = (threading.RLock(), 0)
            lock, references = entry
            _operation_locks[key] = (lock, references + 1)
            locks.append(lock)

    acquired = []
    try:
        for lock in locks:
            lock.acquire()
            acquired.append(lock)
        yield
    finally:
        for lock in reversed(acquired):
            lock.release()
        with _operation_locks_guard:
            for key in lock_keys:
                lock, references = _operation_locks[key]
                if references == 1:
                    del _operation_locks[key]
                else:
                    _operation_locks[key] = (lock, references - 1)


def poker_table_lock_key(table, user_id):
    return f"poker-table:{table.room_code or user_id}"


def get_poker_table(user_id):
    with poker_registry_lock:
        return poker_tables.get(user_id)

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_database_url(url):
    """SQLAlchemy's psycopg3 dialect. Leave sqlite and already-qualified URLs alone."""
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def database_url():
    """Pooled Neon URL for request traffic. SQLite remains the local fallback."""
    return normalize_database_url(os.environ.get("DATABASE_URL", "sqlite:///casino.db"))


def engine_options(url):
    """Long-running Flask keeps SQLAlchemy's pool. Neon PgBouncer needs extra care.

    Web traffic uses the pooled DATABASE_URL. Psycopg prepared statements are
    disabled on the pooler (transaction mode). pool_pre_ping reconnects after
    the compute scales to zero. SQLite tests skip these Postgres-only options.
    """
    if not url.startswith("postgresql"):
        return {}
    options = {"pool_pre_ping": True, "pool_recycle": 300}
    if "-pooler" in url:
        options["connect_args"] = {"prepare_threshold": None}
    return options


def create_app(test_config=None):
    app = Flask(__name__, static_folder=None)
    db_url = database_url()
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-secret-change-me"),
        SQLALCHEMY_DATABASE_URI=db_url,
        SQLALCHEMY_ENGINE_OPTIONS=engine_options(db_url),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("RENDER", "").lower() == "true",
        STARTING_BALANCE_CENTS=100_000,
        CASH_RELOAD_OPTIONS_CENTS=(20_000, 50_000, 100_000, 200_000),
        CASH_RELOAD_LIMIT_CENTS=20_000,
        MIN_BET_CENTS=100,
        MAX_BET_CENTS=50_000,
        ADMIN_USERNAME=os.environ.get("ADMIN_USERNAME", "admin"),
        ADMIN_PASSWORD=os.environ.get("ADMIN_PASSWORD", "Admin123!"),
        SEED_DEMO_PLAYER=os.environ.get("SEED_DEMO_PLAYER", "true").lower() == "true",
    )
    if test_config:
        app.config.update(test_config)
    final_url = app.config["SQLALCHEMY_DATABASE_URI"]
    if not test_config or "SQLALCHEMY_ENGINE_OPTIONS" not in test_config:
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = engine_options(final_url)

    db.init_app(app)
    login_manager.init_app(app)
    app.register_blueprint(api)
    register_frontend(app)
    register_error_handlers(app)
    register_commands(app)

    with app.app_context():
        # DDL goes through the direct connection. PgBouncer transaction pooling
        # drops session state, so schema setup must not use DATABASE_URL.
        direct = os.environ.get("DATABASE_URL_UNPOOLED", "")
        if direct.startswith(("postgres://", "postgresql://")) and final_url.startswith("postgresql"):
            schema_engine = create_engine(normalize_database_url(direct), pool_pre_ping=True)
            db.metadata.create_all(bind=schema_engine)
            schema_engine.dispose()
        else:
            db.create_all()
        seed_accounts(app)

    return app


def register_frontend(app):
    """Serve the built React app from the same service as the API."""

    @app.get("/")
    def serve_index():
        if (FRONTEND_DIST / "index.html").is_file():
            return send_from_directory(FRONTEND_DIST, "index.html")
        return jsonify(
            message="Casino API is running. Build the frontend to serve it here.",
            health="/api/health",
        )

    @app.get("/<path:path>")
    def serve_static(path):
        if path.startswith("api/"):
            return jsonify(error="Not found"), 404
        candidate = (FRONTEND_DIST / path).resolve()
        if FRONTEND_DIST.resolve() in candidate.parents and candidate.is_file():
            return send_from_directory(FRONTEND_DIST, path)
        if (FRONTEND_DIST / "index.html").is_file():
            return send_from_directory(FRONTEND_DIST, "index.html")
        return jsonify(error="Frontend build not found. Run 'npm run build' in frontend/."), 404


def register_commands(app):
    @app.cli.command("seed")
    def seed_command():
        """Create the admin and demo player if they do not exist."""
        seed_accounts(app)
        click.echo("Accounts are ready.")

    @app.cli.command("reset-db")
    def reset_db_command():
        """Drop every table and recreate the demo database."""
        db.drop_all()
        db.create_all()
        seed_accounts(app)
        click.echo("Database reset. Admin and demo player recreated.")


def seed_accounts(app):
    """Create an admin (and optionally a demo player) on a fresh database."""
    created = []
    admin_username = app.config["ADMIN_USERNAME"].strip().lower()
    if not User.query.filter_by(username=admin_username).first():
        admin = User(
            username=admin_username,
            display_name="Casino Administrator",
            role="admin",
            balance_cents=0,
        )
        admin.set_password(app.config["ADMIN_PASSWORD"])
        db.session.add(admin)
        created.append(admin_username)

    if app.config["SEED_DEMO_PLAYER"] and not User.query.filter_by(username="player").first():
        player = User(
            username="player",
            display_name="Demo Player",
            role="player",
            email="player@example.com",
            balance_cents=app.config["STARTING_BALANCE_CENTS"],
        )
        player.set_password("Player123!")
        db.session.add(player)
        db.session.flush()
        db.session.add(
            Transaction(
                user_id=player.id,
                amount_cents=app.config["STARTING_BALANCE_CENTS"],
                kind="signup_bonus",
                balance_after_cents=player.balance_cents,
                note="Demo account welcome bonus",
            )
        )
        created.append("player")

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
    if created:
        app.logger.warning(
            "Seeded accounts: %s. Change ADMIN_PASSWORD before deploying.",
            ", ".join(created),
        )


@login_manager.user_loader
def load_user(user_id):
    try:
        user = db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None
    return user if user and user.is_active else None


@login_manager.unauthorized_handler
def unauthorized():
    return jsonify(error="Please sign in to continue."), 401


def json_error(message, status=400):
    return jsonify(error=message), status


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user.role != "admin":
            return json_error("Admin access required.", 403)
        return view(*args, **kwargs)

    return wrapped


def parse_bet(value):
    try:
        bet = int(value)
    except (TypeError, ValueError):
        return None
    if bet < current_app.config["MIN_BET_CENTS"] or bet > current_app.config["MAX_BET_CENTS"]:
        return None
    return bet


def record_transaction(user, amount_cents, kind, note=""):
    user.balance_cents += amount_cents
    db.session.add(
        Transaction(
            user_id=user.id,
            amount_cents=amount_cents,
            kind=kind,
            balance_after_cents=user.balance_cents,
            note=note,
        )
    )


def serialize_round(game_round, user=None, reveal=False):
    player_total = score_black_hand([_to_card_str(c) for c in game_round.player_cards])
    hidden = game_round.status == "active" and game_round.dealer_hidden and not reveal
    if hidden and game_round.dealer_cards:
        dealer_cards = game_round.dealer_cards[:1]
        dealer_total = score_black_hand([_to_card_str(c) for c in dealer_cards])
    else:
        dealer_cards = game_round.dealer_cards
        dealer_total = game_round.dealer_total or score_black_hand(
            [_to_card_str(c) for c in game_round.dealer_cards]
        )

    active = game_round.status == "active"
    can_double = (
        active
        and len(game_round.player_cards) == 2
        and user is not None
        and user.balance_cents >= game_round.bet_cents
)

    message = "Your move."
    if not active:
        messages = {
            "blackjack": "Blackjack!",
            "win": "You win!",
            "push": "Push. Your bet is returned.",
            "lose": "Dealer wins.",
        }
        message = messages.get(game_round.result, "Hand finished.")
        if game_round.result == "lose" and player_total > BLACKJACK:
            message = "Bust. Dealer wins."
    elif player_total == BLACKJACK:
        message = "21! Stand to let the dealer play."

    return {
        "id": game_round.id,
        "bet_cents": game_round.bet_cents,
        "payout_cents": game_round.payout_cents,
        "net_result_cents": game_round.payout_cents - game_round.bet_cents,
        "status": game_round.status,
        "result": game_round.result,
        "player_cards": game_round.player_cards,
        "dealer_cards": dealer_cards,
        "dealer_hidden": hidden,
        "player_total": player_total,
        "dealer_total": dealer_total,
        "can_hit": active and player_total < BLACKJACK,
        "can_stand": active,
        "can_double": can_double,
        "message": message,
        "created_at": game_round.created_at.isoformat() if game_round.created_at else None,
        "finished_at": game_round.finished_at.isoformat() if game_round.finished_at else None,
    }


def serialize_blackjack_poker_round(game_round, user):
    hands = game_round.player_hands
    active_hand = (
        hands[game_round.active_hand]
        if game_round.status == "active" and game_round.active_hand < len(hands)
        else None
    )
    dealer_cards = (
        game_round.dealer_cards
        if not game_round.dealer_hidden
        else game_round.dealer_cards[:1]
    )
    dealer_total = evaluate_hand(dealer_cards).total if dealer_cards else 0
    serialized_hands = []

    for index, hand in enumerate(hands):
        cards = hand["cards"]
        value = evaluate_hand(cards, was_split=hand["was_split"])
        outcome = hand.get("outcome")
        serialized_hands.append({
            "cards": cards,
            "total": value.total,
            "was_split": hand["was_split"],
            "bet_cents": hand["bet_cents"],
            "outcome": outcome,
            "active": game_round.status == "active" and index == game_round.active_hand,
        })

    active_value = (
        evaluate_hand(active_hand["cards"], was_split=active_hand["was_split"])
        if active_hand
        else None
    )
    can_split = bool(
        active_hand
        and not active_hand["was_split"]
        and len(hands) == 1
        and len(active_hand["cards"]) == 2
        and active_hand["cards"][0][:-1] == active_hand["cards"][1][:-1]
        and user.balance_cents >= active_hand["bet_cents"]
    )
    message = "Choose hit, stand, or split." if game_round.status == "active" else {
        "win": "You win!",
        "loss": "Player-dealer wins.",
        "push": "Push. Your wager is returned.",
        "mixed": "Your split hands have settled.",
    }.get(game_round.result, "Hand finished.")

    return {
        "id": game_round.id,
        "bet_cents": game_round.bet_cents,
        "payout_cents": game_round.payout_cents,
        "status": game_round.status,
        "result": game_round.result,
        "hands": serialized_hands,
        "active_hand": game_round.active_hand,
        "dealer_cards": dealer_cards,
        "dealer_hidden": game_round.dealer_hidden,
        "dealer_total": dealer_total,
        "can_hit": bool(active_hand and active_value.total < 21),
        "can_stand": bool(active_hand),
        "can_split": can_split,
        "message": message,
        "created_at": game_round.created_at.isoformat() if game_round.created_at else None,
        "finished_at": game_round.finished_at.isoformat() if game_round.finished_at else None,
    }


def _draw_blackjack_poker_card(game_round):
    if not game_round.deck:
        raise ValueError("The deck is empty.")
    deck = list(game_round.deck)
    card = deck.pop()
    game_round.deck = deck
    return card


def _play_blackjack_poker_dealer(game_round):
    while evaluate_hand(game_round.dealer_cards).total < 17:
        game_round.dealer_cards = [
            *game_round.dealer_cards,
            _draw_blackjack_poker_card(game_round),
        ]


def _finish_blackjack_poker_round(game_round, user):
    _play_blackjack_poker_dealer(game_round)
    game_round.dealer_hidden = False
    total_payout = 0
    outcomes = []

    settled_hands = []
    for hand in game_round.player_hands:
        hand = dict(hand)
        settlement = settle_wager(
            hand["bet_cents"],
            hand["cards"],
            game_round.dealer_cards,
            player_was_split=hand["was_split"],
        )
        hand["outcome"] = settlement.outcome
        settled_hands.append(hand)
        total_payout += settlement.payout_cents
        outcomes.append(settlement.outcome)

    game_round.player_hands = settled_hands
    game_round.payout_cents = total_payout
    game_round.status = "finished"
    if all(outcome == "push" for outcome in outcomes):
        game_round.result = "push"
    elif all(outcome == "win" for outcome in outcomes):
        game_round.result = "win"
    elif all(outcome == "loss" for outcome in outcomes):
        game_round.result = "loss"
    else:
        game_round.result = "mixed"

    game_round.deck = []
    game_round.finished_at = utcnow()
    if total_payout:
        record_transaction(
            user, total_payout, "payout", f"Blackjack Poker {game_round.result} payout"
        )


def _advance_blackjack_poker_hand(game_round, user):
    hands = game_round.player_hands
    while game_round.active_hand < len(hands) and hands[game_round.active_hand]["stood"]:
        game_round.active_hand += 1

    if game_round.active_hand == len(hands):
        _finish_blackjack_poker_round(game_round, user)


# ---------------------------------------------------------------------------
# Health and authentication
# ---------------------------------------------------------------------------


@api.get("/health")
def health():
    return jsonify(status="ok", service="royal-flush-casino")


@api.post("/auth/signup")
def signup():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lower()
    email = str(data.get("email", "")).strip().lower() or None
    display_name = str(data.get("display_name", "")).strip() or username
    password = str(data.get("password", ""))

    if not USERNAME_RE.match(username):
        return json_error("Username must be 3-20 letters, numbers, or underscores.")
    if email and not EMAIL_RE.match(email):
        return json_error("Enter a valid email address.")
    if not 8 <= len(password) <= 128:
        return json_error("Password must be at least 8 characters.")
    if len(display_name) > 80:
        return json_error("Display name is too long.")
    if User.query.filter_by(username=username).first():
        return json_error("That username is already taken.", 409)
    if email and User.query.filter_by(email=email).first():
        return json_error("That email is already registered.", 409)

    user = User(
        username=username,
        email=email,
        display_name=display_name,
        role="player",
        balance_cents=current_app.config["STARTING_BALANCE_CENTS"],
    )
    user.set_password(password)
    db.session.add(user)
    try:
        db.session.flush()
        db.session.add(
            Transaction(
                user_id=user.id,
                amount_cents=user.balance_cents,
                kind="signup_bonus",
                balance_after_cents=user.balance_cents,
                note="Welcome bonus",
            )
        )
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return json_error("That username or email is already registered.", 409)
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Signup failed")
        return json_error("Could not create the account.", 500)

    login_user(user)
    return jsonify(user=user.to_dict()), 201


@api.post("/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lower()
    password = str(data.get("password", ""))
    user = User.query.filter_by(username=username).first()
    if user is None or not user.check_password(password):
        return json_error("Invalid username or password.", 401)
    if not user.is_active:
        return json_error("This account has been disabled.", 403)
    login_user(user)
    return jsonify(user=user.to_dict())


@api.post("/auth/logout")
@login_required
def logout():
    logout_user()
    return jsonify(ok=True)


@api.get("/auth/me")
@login_required
def me():
    return jsonify(user=current_user.to_dict())


@api.post("/auth/profile")
@login_required
def update_profile():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lower()
    display_name = str(data.get("display_name", "")).strip()
    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")
    user = db.session.get(User, current_user.id, with_for_update=True)
    if user is None:
        return json_error("Account not found.", 404)

    if not USERNAME_RE.match(username):
        return json_error("Username must be 3-20 letters, numbers, or underscores.")
    if not display_name or len(display_name) > 80:
        return json_error("Name must be 1-80 characters.")
    if not isinstance(current_password, str) or not user.check_password(current_password):
        return json_error("Current password is incorrect.", 403)
    if not isinstance(new_password, str):
        return json_error("New password must be text.")
    if new_password and not 8 <= len(new_password) <= 128:
        return json_error("New password must be 8-128 characters.")

    existing_user = User.query.filter_by(username=username).first()
    if existing_user is not None and existing_user.id != user.id:
        return json_error("That username is already taken.", 409)

    user.username = username
    user.display_name = display_name
    if new_password:
        user.set_password(new_password)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return json_error("That username is already taken.", 409)
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Could not update account profile")
        return json_error("Could not update your account.", 500)

    table = get_poker_table(user.id)
    if table and table.human_mode:
        with operation_lock(poker_table_lock_key(table, user.id)):
            for seat in table.seats:
                if seat["user_id"] == user.id:
                    seat["name"] = display_name

    return jsonify(user=user.to_dict())


# ---------------------------------------------------------------------------
# Player data
# ---------------------------------------------------------------------------


@api.post("/player/cash-reload")
@login_required
def cash_reload():
    if current_user.role != "player":
        return json_error("Only players can reload their play-money balance.", 403)

    with operation_lock(f"user:{current_user.id}"):
        user = db.session.get(User, current_user.id, with_for_update=True)
        limit = current_app.config["CASH_RELOAD_LIMIT_CENTS"]
        if user.balance_cents > limit:
            return json_error(
                "Cash reload is available only when your balance is $200 or less.",
                409,
            )

        amount = (request.get_json(silent=True) or {}).get("amount_cents")
        allowed_amounts = current_app.config["CASH_RELOAD_OPTIONS_CENTS"]
        if isinstance(amount, bool) or not isinstance(amount, int) or amount not in allowed_amounts:
            return json_error("Choose a reload amount of $200, $500, $1,000, or $2,000.")

        record_transaction(
            user, amount, "cash_reload", f"${amount / 100:,.2f} play-money cash reload"
        )

        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Could not reload a player's play-money balance")
            return json_error("Database error", 500)

        return jsonify(
            reload_cents=amount,
            user=user.to_dict(),
        )


@api.get("/player/summary")
@login_required
def player_summary():
    rounds = GameRound.query.filter_by(
        user_id=current_user.id, status="finished"
    ).all()
    wins = sum(1 for row in rounds if row.result in ("win", "blackjack"))
    losses = sum(1 for row in rounds if row.result == "lose")
    pushes = sum(1 for row in rounds if row.result == "push")
    blackjacks = sum(1 for row in rounds if row.result == "blackjack")
    wagered = sum(row.bet_cents for row in rounds)
    paid = sum(row.payout_cents for row in rounds)
    return jsonify(
        summary={
            "rounds_played": len(rounds),
            "wins": wins,
            "losses": losses,
            "pushes": pushes,
            "blackjacks": blackjacks,
            "total_wagered_cents": wagered,
            "net_cents": paid - wagered,
            "biggest_win_cents": max(
                (row.payout_cents - row.bet_cents for row in rounds), default=0
            ),
        }
    )


@api.get("/player/rounds")
@login_required
def player_rounds():
    rows = GameRound.query.filter_by(user_id=current_user.id).order_by(
        GameRound.id.desc()
    ).limit(50).all()
    return jsonify(
        rounds=[
            serialize_round(row, current_user, reveal=row.status == "finished")
            for row in rows
        ]
    )


@api.get("/player/transactions")
@login_required
def player_transactions():
    rows = Transaction.query.filter_by(user_id=current_user.id).order_by(
        Transaction.id.desc()
    ).limit(50).all()
    return jsonify(transactions=[row.to_dict() for row in rows])


# ---------------------------------------------------------------------------
# Blackjack
# ---------------------------------------------------------------------------


@api.get("/blackjack/active")
@login_required
def active_round():
    if current_user.role != "player":
        return jsonify(round=None, user=current_user.to_dict())
    game_round = GameRound.query.filter_by(
        user_id=current_user.id, status="active"
    ).order_by(GameRound.id.desc()).first()
    return jsonify(
        round=serialize_round(game_round, current_user) if game_round else None,
        user=current_user.to_dict(),
    )


@api.post("/blackjack/start")
@login_required
def start_round():
    if current_user.role != "player":
        return json_error("Admins cannot place bets.", 403)

    bet = parse_bet((request.get_json(silent=True) or {}).get("bet_cents"))
    if bet is None:
        low = current_app.config["MIN_BET_CENTS"] // 100
        high = current_app.config["MAX_BET_CENTS"] // 100
        return json_error(f"Bet must be between ${low} and ${high}.", 400)

    with operation_lock(f"user:{current_user.id}"):
        user = db.session.get(User, current_user.id, with_for_update=True)
        if user.balance_cents < bet:
            return json_error("Not enough balance for that bet.", 400)
        active = GameRound.query.filter_by(user_id=user.id, status="active").first()
        if active:
            return json_error("Finish your current hand first.", 409)

        table = BlackjackTable()
        table.deal_round(bet)

        game_round = GameRound(user_id=user.id, bet_cents=bet)
        table.sync_to_round(game_round)
        db.session.add(game_round)
        record_transaction(user, -bet, "bet", "Blackjack bet")

        if game_round.status == "finished":
            game_round.finished_at = utcnow()
            if game_round.payout_cents:
                record_transaction(
                    user, game_round.payout_cents, "payout", f"{game_round.result} payout"
                )

        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Could not start a blackjack round")
            return json_error("Database error", 500)

        return jsonify(round=serialize_round(game_round, user), user=user.to_dict())

@api.post("/blackjack/action")
@login_required
def blackjack_action():
    if current_user.role != "player":
        return json_error("Admins cannot place bets.", 403)

    data = request.get_json(silent=True) or {}
    action = str(data.get("action", "")).lower()
    if action not in ("hit", "stand", "double"):
        return json_error("Action must be hit, stand, or double.")
    try:
        round_id = int(data.get("round_id"))
    except (TypeError, ValueError):
        return json_error("A valid round id is required.")

    with operation_lock(f"user:{current_user.id}"):
        user = db.session.get(User, current_user.id, with_for_update=True)
        game_round = db.session.get(GameRound, round_id, with_for_update=True)
        if game_round is None or game_round.user_id != user.id:
            return json_error("Round not found.", 404)
        if game_round.status != "active":
            return json_error("That hand is already finished.", 409)

        if action == "double" and user.balance_cents < game_round.bet_cents:
            return json_error("Not enough balance to double.")

        table = BlackjackTable.from_round(game_round)
        try:
            table.player_action(action)
        except ValueError as err:
            return json_error(str(err), 400)

        if action == "double":
            record_transaction(user, -game_round.bet_cents, "bet", "Double down")

        table.sync_to_round(game_round)

        if game_round.status == "finished":
            game_round.finished_at = utcnow()
            if game_round.payout_cents:
                record_transaction(
                    user, game_round.payout_cents, "payout", f"{game_round.result} payout"
                )

        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Could not update a blackjack round")
            return json_error("Database error", 500)

        return jsonify(round=serialize_round(game_round, user), user=user.to_dict())


# ---------------------------------------------------------------------------
# Deckside Blackjack Poker
# ---------------------------------------------------------------------------


@api.get("/blackjack-poker/active")
@login_required
def blackjack_poker_active():
    if current_user.role != "player":
        return jsonify(round=None, user=current_user.to_dict())

    game_round = BlackjackPokerRound.query.filter_by(
        user_id=current_user.id, status="active"
    ).order_by(BlackjackPokerRound.id.desc()).first()
    return jsonify(
        round=(
            serialize_blackjack_poker_round(game_round, current_user)
            if game_round else None
        ),
        user=current_user.to_dict(),
    )


@api.post("/blackjack-poker/start")
@login_required
def blackjack_poker_start():
    if current_user.role != "player":
        return json_error("Admins cannot place bets.", 403)

    bet = parse_bet((request.get_json(silent=True) or {}).get("bet_cents"))
    if bet is None:
        low = current_app.config["MIN_BET_CENTS"] // 100
        high = current_app.config["MAX_BET_CENTS"] // 100
        return json_error(f"Bet must be between ${low} and ${high}.", 400)

    with operation_lock(f"user:{current_user.id}"):
        user = db.session.get(User, current_user.id, with_for_update=True)
        if user.balance_cents < bet:
            return json_error("Not enough balance for that wager.", 400)
        active = BlackjackPokerRound.query.filter_by(
            user_id=user.id, status="active"
        ).first()
        if active:
            return json_error("Finish your current Blackjack Poker hand first.", 409)

        # Multiple decks make the published two-aces-of-hearts special hand
        # possible; a single standard deck cannot contain duplicate cards.
        deck = Deck_OfCards(num_decks=6)
        player_cards = []
        dealer_cards = []
        for _ in range(2):
            player_cards.append(deck.draw())
            dealer_cards.append(deck.draw())

        player_hand = {
            "cards": player_cards,
            "was_split": False,
            "stood": False,
            "bet_cents": bet,
            "outcome": None,
        }
        game_round = BlackjackPokerRound(
            user_id=user.id,
            bet_cents=bet,
            status="active",
            player_hands=[player_hand],
            active_hand=0,
            dealer_cards=dealer_cards,
            deck=list(deck.deck),
            dealer_hidden=True,
        )
        db.session.add(game_round)
        record_transaction(user, -bet, "bet", "Blackjack Poker wager")

        player_value = evaluate_hand(player_cards)
        if player_value.total == 21 or player_value.ace_hearts_pair:
            player_hand["stood"] = True
            game_round.player_hands = [player_hand]
            _advance_blackjack_poker_hand(game_round, user)

        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Could not start a Blackjack Poker round")
            return json_error("Database error", 500)

        return jsonify(
            round=serialize_blackjack_poker_round(game_round, user),
            user=user.to_dict(),
        )


@api.post("/blackjack-poker/action")
@login_required
def blackjack_poker_action():
    if current_user.role != "player":
        return json_error("Admins cannot place bets.", 403)

    data = request.get_json(silent=True) or {}
    action = str(data.get("action", "")).lower()
    if action not in ("hit", "stand", "split"):
        return json_error("Action must be hit, stand, or split.", 400)
    try:
        round_id = int(data.get("round_id"))
    except (TypeError, ValueError):
        return json_error("A valid round id is required.")

    with operation_lock(f"user:{current_user.id}"):
        user = db.session.get(User, current_user.id, with_for_update=True)
        game_round = db.session.get(
            BlackjackPokerRound, round_id, with_for_update=True
        )
        if game_round is None or game_round.user_id != user.id:
            return json_error("Round not found.", 404)
        if game_round.status != "active":
            return json_error("That hand is already finished.", 409)

        hands = [dict(hand, cards=list(hand["cards"])) for hand in game_round.player_hands]
        if game_round.active_hand >= len(hands):
            return json_error("No active hand to play.", 409)
        hand = hands[game_round.active_hand]
        if hand["stood"]:
            return json_error("That hand has already stood.", 409)

        try:
            if action == "split":
                can_split = (
                    len(hands) == 1
                    and not hand["was_split"]
                    and len(hand["cards"]) == 2
                    and hand["cards"][0][:-1] == hand["cards"][1][:-1]
                )
                if not can_split:
                    return json_error("You can split only a matching two-card hand.")
                if user.balance_cents < hand["bet_cents"]:
                    return json_error("Not enough balance to split.")

                first_card, second_card = hand["cards"]
                is_ace_split = first_card[:-1] == "A"
                split_hands = []
                for card in (first_card, second_card):
                    split_cards = [card, _draw_blackjack_poker_card(game_round)]
                    split_value = evaluate_hand(split_cards, was_split=True)
                    split_hands.append({
                        "cards": split_cards,
                        "was_split": True,
                        "stood": is_ace_split or split_value.total >= 21,
                        "bet_cents": hand["bet_cents"],
                        "outcome": None,
                    })
                hands = split_hands
                game_round.bet_cents += hand["bet_cents"]
                record_transaction(user, -hand["bet_cents"], "bet", "Blackjack Poker split")
                game_round.active_hand = 0

            elif action == "hit":
                hand["cards"] = [
                    *hand["cards"],
                    _draw_blackjack_poker_card(game_round),
                ]
                if evaluate_hand(hand["cards"], was_split=hand["was_split"]).total >= 21:
                    hand["stood"] = True

            elif action == "stand":
                hand["stood"] = True

            game_round.player_hands = hands
            _advance_blackjack_poker_hand(game_round, user)
        except ValueError as err:
            return json_error(str(err), 400)

        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Could not update a Blackjack Poker round")
            return json_error("Database error", 500)

        return jsonify(
            round=serialize_blackjack_poker_round(game_round, user),
            user=user.to_dict(),
        )


# ---------------------------------------------------------------------------
# Texas Hold'em
# ---------------------------------------------------------------------------


@api.get("/poker/state")
@login_required
def poker_state():
    if current_user.role != "player":
        return jsonify(table=None, user=current_user.to_dict())

    table = get_poker_table(current_user.id)
    if table is None:
        return jsonify(table=None, user=current_user.to_dict())
    with operation_lock(
        f"user:{current_user.id}",
        poker_table_lock_key(table, current_user.id),
    ):
        if get_poker_table(current_user.id) is not table:
            return jsonify(table=None, user=current_user.to_dict())
        viewer_seat_id = next(
            (
                seat["seat_id"]
                for seat in table.seats
                if seat["is_bot"] is False
                and (seat["user_id"] == current_user.id if table.human_mode else seat["seat_id"] == 0)
            ),
            0,
        )
        return jsonify(
            table=table.to_dict(viewer_seat_id=viewer_seat_id),
            user=current_user.to_dict(),
        )


@api.post("/poker/chat")
@login_required
def poker_chat():
    if current_user.role != "player":
        return json_error("Only players can use poker chat.", 403)

    data = request.get_json(silent=True) or {}
    message = data.get("message")
    if not isinstance(message, str):
        return json_error("Chat message must be text.", 400)
    message = message.strip()
    if not message:
        return json_error("Chat message cannot be empty.", 400)
    if len(message) > 300:
        return json_error("Chat messages must be 300 characters or fewer.", 400)

    table = get_poker_table(current_user.id)
    if table is None or not table.human_mode:
        return json_error("You are not seated at a regular-player table.", 404)
    with operation_lock(
        f"user:{current_user.id}",
        poker_table_lock_key(table, current_user.id),
    ):
        if get_poker_table(current_user.id) is not table:
            return json_error("You are not seated at a regular-player table.", 404)
        if not any(
            seat["user_id"] == current_user.id and not seat["is_bot"]
            for seat in table.seats
        ):
            return json_error("You are not seated at this table.", 403)

        table.chat_messages.append({
            "sender": current_user.display_name,
            "message": message,
            "created_at": utcnow().isoformat(),
        })
        del table.chat_messages[:-100]
        viewer_seat_id = next(
            seat["seat_id"]
            for seat in table.seats
            if seat["user_id"] == current_user.id and not seat["is_bot"]
        )
        return jsonify(
            table=table.to_dict(viewer_seat_id=viewer_seat_id),
            user=current_user.to_dict(),
        )


@api.get("/poker/lobbies")
@login_required
def poker_lobbies():
    if current_user.role != "player":
        return jsonify(lobbies=[], user=current_user.to_dict())

    with poker_registry_lock:
        tables = list(poker_rooms.values())
    lobbies = []
    for table in tables:
        with operation_lock(poker_table_lock_key(table, current_user.id)):
            if (
                not table.human_mode
                or table.status != "idle"
                or len(table.seats) >= table.max_players
            ):
                continue
            lobbies.append({
                "room_code": table.room_code,
                "host_name": table.seats[0]["name"] if table.seats else "",
                "player_count": len(table.seats),
                "max_players": table.max_players,
                "buy_in_cents": table.buy_in_cents,
            })
    lobbies.sort(key=lambda lobby: lobby["room_code"])
    return jsonify(lobbies=lobbies, user=current_user.to_dict())


@api.post("/poker/human/create")
@login_required
def poker_human_create():
    if current_user.role != "player":
        return json_error("Admins cannot join poker tables.", 403)

    data = request.get_json(silent=True) or {}
    buy_in = parse_bet(data.get("buy_in_cents"))
    if buy_in is None:
        low = current_app.config["MIN_BET_CENTS"] // 100
        high = current_app.config["MAX_BET_CENTS"] // 100
        return json_error(f"Buy-in must be between ${low} and ${high}.", 400)

    try:
        max_players = int(data.get("max_players", 4))
    except (TypeError, ValueError):
        return json_error("Invalid player count.", 400)
    if not 2 <= max_players <= 6:
        return json_error("Choose between 2 and 6 human players.", 400)

    with operation_lock(f"user:{current_user.id}"):
        with poker_registry_lock:
            has_table = current_user.id in poker_tables
        if has_table:
            return json_error("You already have an active poker table.", 409)

        user = db.session.get(User, current_user.id, with_for_update=True)
        if user.balance_cents < buy_in:
            return json_error("Not enough balance for that buy-in.", 400)

        small_blind = max(10, buy_in // 100)
        table = PokerTable(
            small_blind=small_blind,
            big_blind=small_blind * 2,
            human_mode=True,
            max_players=max_players,
            buy_in_cents=buy_in,
            host_user_id=user.id,
        )
        table.add_seat(
            name=user.display_name,
            chips=buy_in,
            is_bot=False,
            user_id=user.id,
        )

        record_transaction(user, -buy_in, "bet", "Texas Hold'em human-table buy-in")
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Could not create human poker table")
            return json_error("Database error", 500)

        with poker_registry_lock:
            room_code = secrets.token_hex(3).upper()
            while room_code in poker_rooms:
                room_code = secrets.token_hex(3).upper()
            table.room_code = room_code
            poker_rooms[room_code] = table
            poker_tables[user.id] = table

        return jsonify(
            table=table.to_dict(viewer_seat_id=0),
            room_code=room_code,
            user=user.to_dict(),
        )


@api.post("/poker/human/join")
@login_required
def poker_human_join():
    if current_user.role != "player":
        return json_error("Admins cannot join poker tables.", 403)

    data = request.get_json(silent=True) or {}
    room_code = str(data.get("room_code", "")).strip().upper()

    with operation_lock(f"user:{current_user.id}", f"poker-table:{room_code}"):
        with poker_registry_lock:
            table = poker_rooms.get(room_code)
        if table is None:
            return json_error("Poker room not found.", 404)
        with poker_registry_lock:
            room_is_current = poker_rooms.get(room_code) is table
        if not room_is_current:
            return json_error("Poker room not found.", 404)
        if table.status != "idle":
            return json_error("That poker room has already started.", 409)
        if len(table.seats) >= table.max_players:
            return json_error("That poker room is full.", 409)
        if any(seat["user_id"] == current_user.id for seat in table.seats):
            return json_error("You are already seated at this table.", 409)
        with poker_registry_lock:
            has_table = current_user.id in poker_tables
        if has_table:
            return json_error("You already have an active poker table.", 409)

        user = db.session.get(User, current_user.id, with_for_update=True)
        buy_in = table.buy_in_cents
        if user.balance_cents < buy_in:
            return json_error("Not enough balance for that buy-in.", 400)

        seat = table.add_seat(
            name=user.display_name,
            chips=buy_in,
            is_bot=False,
            user_id=user.id,
        )
        with poker_registry_lock:
            poker_tables[user.id] = table
        record_transaction(user, -buy_in, "bet", f"Texas Hold'em room {room_code} buy-in")

        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            table.seats.remove(seat)
            with poker_registry_lock:
                poker_tables.pop(user.id, None)
            current_app.logger.exception("Could not join human poker table")
            return json_error("Database error", 500)

        if len(table.seats) >= table.max_players:
            table.start_hand()

        return jsonify(
            table=table.to_dict(viewer_seat_id=seat["seat_id"]),
            room_code=room_code,
            user=user.to_dict(),
        )


@api.post("/poker/start")
@login_required
def poker_start():
    if current_user.role != "player":
        return json_error("Admins cannot place bets.", 403)

    data = request.get_json(silent=True) or {}
    buy_in = parse_bet(data.get("buy_in_cents"))
    if buy_in is None:
        low = current_app.config["MIN_BET_CENTS"] // 100
        high = current_app.config["MAX_BET_CENTS"] // 100
        return json_error(f"Buy-in must be between ${low} and ${high}.", 400)

    try:
        num_bots = int(data.get("num_bots", 3))
    except (TypeError, ValueError):
        return json_error("Invalid bot count.", 400)
    if not 1 <= num_bots <= 5:
        return json_error("Choose between 1 and 5 bots.", 400)

    with operation_lock(f"user:{current_user.id}"):
        with poker_registry_lock:
            has_table = current_user.id in poker_tables
        if has_table:
            return json_error("You already have an active poker table.", 409)

        user = db.session.get(User, current_user.id, with_for_update=True)
        if user.balance_cents < buy_in:
            return json_error("Not enough balance for that buy-in.", 400)

        small_blind = max(10, buy_in // 100)
        big_blind = small_blind * 2

        table = PokerTable(small_blind=small_blind, big_blind=big_blind)
        table.add_seat(name=user.display_name, chips=buy_in, is_bot=False)

        bot_names = ["Alice", "Bob", "Charlie", "Diana", "Eve"]
        for i in range(num_bots):
            table.add_seat(name=f"Bot {bot_names[i]}", chips=buy_in, is_bot=True)

        table.start_hand()
        record_transaction(user, -buy_in, "bet", "Texas Hold'em buy-in")

        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Could not start poker table")
            return json_error("Database error", 500)

        with poker_registry_lock:
            poker_tables[user.id] = table
        return jsonify(table=table.to_dict(viewer_seat_id=0), user=user.to_dict())


@api.post("/poker/next-hand")
@login_required
def poker_next_hand():
    if current_user.role != "player":
        return json_error("Admins cannot place bets.", 403)

    table = get_poker_table(current_user.id)
    if table is None:
        return json_error("No active poker table found.", 404)
    with operation_lock(
        f"user:{current_user.id}",
        poker_table_lock_key(table, current_user.id),
    ):
        if get_poker_table(current_user.id) is not table:
            return json_error("No active poker table found.", 404)
        if table.status != "showdown":
            return json_error("Finish the current hand first.", 409)

        viewer_seat_id = next(
            (
                seat["seat_id"]
                for seat in table.seats
                if (seat["user_id"] == current_user.id if table.human_mode else seat["seat_id"] == 0)
            ),
            None,
        )
        if viewer_seat_id is None:
            return json_error("You are not seated at this table.", 404)

        if table.human_mode:
            funded_players = [
                seat for seat in table.seats
                if not seat["is_bot"] and seat["chips"] > 0
            ]
            if len(funded_players) < 2:
                return json_error("At least two funded human players are required.", 400)
            if table.seats[viewer_seat_id]["chips"] == 0:
                return json_error("You are out of chips. Cash out and start a new table.", 400)
        else:
            starting_stack = table.big_blind * 50
            for seat in table.seats:
                if seat["is_bot"] and seat["chips"] == 0:
                    seat["chips"] = starting_stack

            if table.seats[0]["chips"] == 0:
                return json_error("You are out of chips. Cash out and start a new table.", 400)

        try:
            table.start_hand()
        except ValueError as err:
            return json_error(str(err), 400)

        return jsonify(
            table=table.to_dict(viewer_seat_id=viewer_seat_id),
            user=current_user.to_dict(),
        )


@api.post("/poker/action")
@login_required
def poker_action():
    if current_user.role != "player":
        return json_error("Admins cannot place bets.", 403)

    data = request.get_json(silent=True) or {}
    action = str(data.get("action", "")).lower()
    if action not in ("fold", "check", "call", "raise"):
        return json_error("Action must be fold, check, call, or raise.", 400)

    try:
        amount = int(data.get("amount_cents", 0))
    except (TypeError, ValueError):
        return json_error("Invalid raise amount.", 400)

    table = get_poker_table(current_user.id)
    if table is None:
        return json_error("No active poker table found.", 404)
    with operation_lock(
        f"user:{current_user.id}",
        poker_table_lock_key(table, current_user.id),
    ):
        if get_poker_table(current_user.id) is not table:
            return json_error("No active poker table found.", 404)

        viewer_seat_id = next(
            (
                seat["seat_id"]
                for seat in table.seats
                if (seat["user_id"] == current_user.id if table.human_mode else seat["seat_id"] == 0)
            ),
            None,
        )
        if viewer_seat_id is None:
            return json_error("You are not seated at this table.", 404)

        try:
            table.apply_action(seat_id=viewer_seat_id, action=action, amount=amount)
        except ValueError as err:
            return json_error(str(err), 400)

        return jsonify(
            table=table.to_dict(viewer_seat_id=viewer_seat_id),
            user=current_user.to_dict(),
        )


@api.post("/poker/cashout")
@login_required
def poker_cashout():
    if current_user.role != "player":
        return json_error("Admins cannot place bets.", 403)

    table = get_poker_table(current_user.id)
    if table is None:
        return json_error("No active poker table found.", 404)
    with operation_lock(
        f"user:{current_user.id}",
        poker_table_lock_key(table, current_user.id),
    ):
        if get_poker_table(current_user.id) is not table:
            return json_error("No active poker table found.", 404)
        if table.status not in ("idle", "showdown"):
            return json_error("Finish or fold the current hand before cashing out.", 409)

        user = db.session.get(User, current_user.id, with_for_update=True)
        seat_id = next(
            (
                seat["seat_id"]
                for seat in table.seats
                if (seat["user_id"] == user.id if table.human_mode else seat["seat_id"] == 0)
            ),
            None,
        )
        if seat_id is None:
            return json_error("You are not seated at this table.", 404)

        cashout_cents = table.seats[seat_id]["chips"]

        if cashout_cents > 0:
            record_transaction(user, cashout_cents, "payout", "Texas Hold'em cashout")

        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Could not cash out poker table")
            return json_error("Database error", 500)

        if table.human_mode:
            table.seats.remove(table.seats[seat_id])
            for index, remaining_seat in enumerate(table.seats):
                remaining_seat["seat_id"] = index
        with poker_registry_lock:
            poker_tables.pop(user.id, None)
            if table.human_mode:
                for remaining_seat in table.seats:
                    if remaining_seat["user_id"] in poker_tables:
                        poker_tables[remaining_seat["user_id"]] = table
                if table.room_code in poker_rooms:
                    if not table.seats:
                        del poker_rooms[table.room_code]
                    else:
                        poker_rooms[table.room_code] = table
        return jsonify(cashout_cents=cashout_cents, user=user.to_dict())


# ---------------------------------------------------------------------------
# Admin API
# ---------------------------------------------------------------------------


@api.get("/admin/stats")
@admin_required
def admin_stats():
    players = db.session.scalar(
        db.select(func.count(User.id)).where(User.role == "player")
    ) or 0
    active_players = db.session.scalar(
        db.select(func.count(User.id)).where(User.role == "player", User.active.is_(True))
    ) or 0
    finished_rounds = db.session.scalar(
        db.select(func.count(GameRound.id)).where(GameRound.status == "finished")
    ) or 0
    active_rounds = db.session.scalar(
        db.select(func.count(GameRound.id)).where(GameRound.status == "active")
    ) or 0
    # The ledger records every game, so these totals cover all three.
    wagered = -(db.session.scalar(
        db.select(func.coalesce(func.sum(Transaction.amount_cents), 0)).where(
            Transaction.kind == "bet"
        )
    ) or 0)
    paid = db.session.scalar(
        db.select(func.coalesce(func.sum(Transaction.amount_cents), 0)).where(
            Transaction.kind == "payout"
        )
    ) or 0
    return jsonify(
        stats={
            "players": players,
            "active_players": active_players,
            "rounds_played": finished_rounds,
            "active_rounds": active_rounds,
            "total_wagered_cents": wagered,
            "total_paid_cents": paid,
            "house_profit_cents": wagered - paid,
        }
    )


@api.get("/admin/users")
@admin_required
def admin_users():
    search = request.args.get("search", "").strip()
    query = db.select(User).where(User.role == "player")
    if search:
        like = "%" + search + "%"
        query = query.where(
            db.or_(
                User.username.ilike(like),
                User.display_name.ilike(like),
                User.email.ilike(like),
            )
        )
    users = db.session.execute(
        query.order_by(User.created_at.desc(), User.id.desc()).limit(100)
    ).scalars().all()
    return jsonify(
        users=[
            {
                **user.to_dict(),
                "rounds_played": sum(1 for row in user.rounds if row.status == "finished"),
            }
            for user in users
        ]
    )


@api.patch("/admin/users/<int:user_id>")
@admin_required
def admin_update_user(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        return json_error("User not found.", 404)
    data = request.get_json(silent=True) or {}

    if user.id == current_user.id and ("role" in data or "active" in data):
        return json_error("You cannot change your own role or status.")

    if "display_name" in data:
        display_name = str(data.get("display_name", "")).strip()
        if not display_name or len(display_name) > 80:
            return json_error("Display name must be 1-80 characters.")
        user.display_name = display_name

    if "role" in data:
        role = str(data.get("role", "")).strip()
        if role not in ("player", "admin"):
            return json_error("Role must be player or admin.")
        if user.role == "admin" and role == "player":
            admin_count = db.session.scalar(
                db.select(func.count(User.id)).where(User.role == "admin")
            ) or 0
            if admin_count <= 1:
                return json_error("The casino must keep at least one admin.")
        user.role = role

    if "active" in data:
        user.active = bool(data.get("active"))

    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Could not update user")
        return json_error("Database error", 500)
    return jsonify(user=user.to_dict())


@api.post("/admin/users/<int:user_id>/balance")
@admin_required
def admin_adjust_balance(user_id):
    with operation_lock(f"user:{user_id}"):
        return _adjust_balance(user_id)


def _adjust_balance(user_id):
    user = db.session.get(User, user_id, with_for_update=True)
    if user is None:
        return json_error("User not found.", 404)
    data = request.get_json(silent=True) or {}
    try:
        amount = int(data.get("amount_cents"))
    except (TypeError, ValueError):
        return json_error("Enter a whole number of cents.")
    if amount == 0:
        return json_error("Amount cannot be zero.")
    if abs(amount) > 10_000_000:
        return json_error("Adjustment is too large.")
    if user.balance_cents + amount < 0:
        return json_error("The balance cannot go negative.")

    note = str(data.get("note", "")).strip()[:200]
    if not note:
        note = "Admin credit" if amount > 0 else "Admin debit"
    kind = "admin_credit" if amount > 0 else "admin_debit"
    record_transaction(user, amount, kind, note)

    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Could not adjust balance")
        return json_error("Database error", 500)
    return jsonify(user=user.to_dict())


@api.delete("/admin/users/<int:user_id>")
@admin_required
def admin_delete_user(user_id):
    with operation_lock(f"user:{user_id}"):
        user = db.session.get(User, user_id)
        if user is None:
            return json_error("User not found.", 404)
        if user.id == current_user.id:
            return json_error("You cannot delete your own account.")
        with poker_registry_lock:
            is_at_poker_table = user.id in poker_tables
        if is_at_poker_table:
            return json_error("This player is at a poker table. Disable them or wait for cash out.", 409)
        db.session.delete(user)
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Could not delete user")
            return json_error("Database error", 500)
        return jsonify(ok=True)


@api.get("/admin/rounds")
@admin_required
def admin_rounds():
    try:
        limit = min(int(request.args.get("limit", 50)), 200)
    except ValueError:
        limit = 50
    blackjack_rows = GameRound.query.order_by(GameRound.id.desc()).limit(limit).all()
    blackjack_poker_rows = (
        BlackjackPokerRound.query.order_by(BlackjackPokerRound.id.desc())
        .limit(limit)
        .all()
    )
    rows = [
        *[
            {
                "game": "blackjack",
                "game_label": "Blackjack",
                "row": row,
            }
            for row in blackjack_rows
        ],
        *[
            {
                "game": "blackjack_poker",
                "game_label": "Blackjack Poker",
                "row": row,
            }
            for row in blackjack_poker_rows
        ],
    ]
    rows.sort(
        key=lambda item: item["row"].created_at.isoformat()
        if item["row"].created_at
        else "",
        reverse=True,
    )
    rows = rows[:limit]

    serialized = []
    for item in rows:
        row = item["row"]
        if item["game"] == "blackjack":
            data = serialize_round(row, row.user, reveal=row.status == "finished")
        else:
            data = serialize_blackjack_poker_round(row, row.user)
        serialized.append(
            {
                **data,
                "round_id": row.id,
                "game": item["game"],
                "game_label": item["game_label"],
                "username": row.user.username,
                "display_name": row.user.display_name,
            }
        )
    return jsonify(
        rounds=serialized
    )


@api.get("/admin/poker-tables")
@admin_required
def admin_poker_tables():
    tables = []
    seen = set()
    with poker_registry_lock:
        active_tables = list(poker_tables.items())
    for user_id, table in active_tables:
        table_key = id(table)
        if table_key in seen:
            continue
        seen.add(table_key)
        with operation_lock(poker_table_lock_key(table, user_id)):
            active_seat = (
                table.seats[table.active_seat]
                if 0 <= table.active_seat < len(table.seats)
                else None
            )
            tables.append({
                "id": table.room_code or f"bot-{table.host_user_id}",
                "room_code": table.room_code,
                "mode": "Human" if table.human_mode else "Bots",
                "waiting": table.human_mode and table.status == "idle",
                "status": table.status,
                "pot": table.pot,
                "community_card_count": len(table.community),
                "current_bet": table.bet,
                "max_players": table.max_players,
                "active_seat": active_seat["name"] if active_seat else None,
                "seats": [
                    {
                        "seat_id": seat["seat_id"],
                        "name": seat["name"],
                        "is_bot": seat["is_bot"],
                        "chips": seat["chips"],
                        "current_bet": seat["current_bet"],
                        "folded": seat["folded"],
                        "all_in": seat["all_in"],
                    }
                    for seat in table.seats
                ],
            })
    tables.sort(key=lambda table: table["id"])
    return jsonify(tables=tables)


@api.get("/admin/transactions")
@admin_required
def admin_transactions():
    try:
        limit = min(int(request.args.get("limit", 100)), 200)
    except ValueError:
        limit = 100
    rows = Transaction.query.order_by(Transaction.id.desc()).limit(limit).all()
    return jsonify(
        transactions=[
            {
                **row.to_dict(),
                "username": row.user.username,
                "display_name": row.user.display_name,
            }
            for row in rows
        ]
    )


def register_error_handlers(app):
    """API mistakes return JSON; unknown pages fall through to the React app."""

    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith("/api/"):
            return jsonify(error="Not found"), 404
        if (FRONTEND_DIST / "index.html").is_file():
            return send_from_directory(FRONTEND_DIST, "index.html")
        return jsonify(error="Not found"), 404

    @app.errorhandler(405)
    def method_not_allowed(error):
        return jsonify(error="Method not allowed"), 405

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        return jsonify(error="Something went wrong on the server."), 500


app = create_app()


if __name__ == "__main__":
    app.run(
        debug=os.environ.get("FLASK_DEBUG", "1") == "1",
        port=int(os.environ.get("PORT", "5000")),
        threaded=True,
    )
