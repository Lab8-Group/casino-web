# models.py - database tables for the casino

from datetime import datetime, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
#from werkzeug.security import check_password_hash, generate_password_hash
from secure import Verifier, Hashing
db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc)


class User(db.Model, UserMixin):
    """One row = one account. Admins manage data; players place bets."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="player")
    balance_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    rounds: Mapped[list["GameRound"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    blackjack_poker_rounds: Mapped[list["BlackjackPokerRound"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    # Flask-Login checks this property on every request. Returning False
    # invalidates the session of an account an admin has disabled.
    @property
    def is_active(self):
        return self.active

    def set_password(self, user_password: str):
           self.password_hash = Hashing(user_password)
    
    def check_password(self, user_password: str) -> bool:
        return Verifier(self.password_hash, user_password)

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "display_name": self.display_name,
            "role": self.role,
            "balance_cents": self.balance_cents,
            "is_active": self.active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class GameRound(db.Model):
    """One row = one blackjack hand, including its server-owned deck."""

    __tablename__ = "game_rounds"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    bet_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    payout_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    result: Mapped[str | None] = mapped_column(String(16), nullable=True)
    player_cards: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    dealer_cards: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    deck: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    player_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dealer_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dealer_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="rounds")


class BlackjackPokerRound(db.Model):
    """One Deckside Blackjack Poker wager, including its server-owned deck."""

    __tablename__ = "blackjack_poker_rounds"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    bet_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    payout_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    result: Mapped[str | None] = mapped_column(String(16), nullable=True)
    player_hands: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    active_hand: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dealer_cards: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    deck: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    dealer_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="blackjack_poker_rounds")


class Transaction(db.Model):
    """One row = one balance change. Money is stored as integer cents."""

    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    balance_after_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    user: Mapped["User"] = relationship(back_populates="transactions")

    def to_dict(self):
        return {
            "id": self.id,
            "amount_cents": self.amount_cents,
            "kind": self.kind,
            "balance_after_cents": self.balance_after_cents,
            "note": self.note,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
