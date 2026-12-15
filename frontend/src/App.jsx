import { useEffect, useMemo, useRef, useState } from "react";
import PlayingCard from "./Card";
import AdminDashboard from "./AdminDashboard";
import {
  actOnBlackjackRound,
  actOnBlackjackPokerRound,
  actOnPokerTable,
  cashOutPokerTable,
  getBlackjackRound,
  getBlackjackPokerRound,
  getCurrentUser,
  getPokerLobbies,
  getPokerTable,
  loginAccount,
  logoutAccount,
  reloadPlayMoney,
  signupAccount,
  startBlackjackRound,
  startBlackjackPokerRound,
  createHumanPokerTable,
  joinHumanPokerTable,
  startNextPokerHand,
  startPokerTable,
  sendPokerChatMessage,
  updateAccountProfile,
} from "./api/casinoApi";
import "./App.css";

const BLACKJACK_BETS = [500, 1000, 2500, 5000];
const POKER_BUY_INS = [5000, 10000, 25000, 50000];

function formatMoney(cents = 0) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(cents / 100);
}

function CardRow({ cards, theme, size = "lg" }) {
  return (
    <div className="card-row">
      {cards.map((card, index) => (
        <PlayingCard
          key={`${typeof card === "string" ? card : `${card.rank}${card.suit}`}-${index}`}
          card={card}
          theme={theme}
          size={size}
        />
      ))}
    </div>
  );
}

function Header({
  page,
  setPage,
  user,
  onLogout,
  onReload,
  reloadAmount,
  setReloadAmount,
  busy,
  reloading,
  onAccount,
  onRefreshUser,
}) {
  const [reloadMenuOpen, setReloadMenuOpen] = useState(false);
  const reloadMenuRef = useRef(null);
  const canReload = user.balance_cents <= 20_000;
  const reloadOptions = [
    { amount: 20_000, label: "$200" },
    { amount: 50_000, label: "$500" },
    { amount: 100_000, label: "$1000" },
    { amount: 200_000, label: "$2000" },
  ];

  useEffect(() => {
    function closeMenu(event) {
      if (!reloadMenuRef.current?.contains(event.target)) {
        setReloadMenuOpen(false);
      }
    }

    document.addEventListener("mousedown", closeMenu);
    return () => document.removeEventListener("mousedown", closeMenu);
  }, []);

  function chooseReloadAmount(amount) {
    setReloadAmount(amount);
    setReloadMenuOpen(false);
    onReload(amount);
  }

  async function toggleReloadMenu() {
    if (busy || reloading) return;
    const refreshedUser = await onRefreshUser();
    if (refreshedUser) setReloadMenuOpen((open) => !open);
  }

  return (
    <header className="topbar">
      <button className="brand" type="button" onClick={() => setPage("lobby")}>
        <span className="brand-mark">DC</span>
        <span>
          <strong>DECKSIDE</strong>
          <small>CASINO</small>
        </span>
      </button>

      {user.role === "admin" ? (
      <nav aria-label="Main navigation">
        <button type="button" className="active">Dashboard</button>
      </nav>
      ) : (
      <nav aria-label="Main navigation">
        <button
          type="button"
          className={page === "lobby" ? "active" : ""}
          onClick={() => setPage("lobby")}
        >
          Lobby
        </button>
        <button
          type="button"
          className={page === "blackjack" ? "active" : ""}
          onClick={() => setPage("blackjack")}
        >
          Blackjack
        </button>
        <button
          type="button"
          className={page === "poker" ? "active" : ""}
          onClick={() => setPage("poker")}
        >
          Texas Hold&apos;em
        </button>
        <button
          type="button"
          className={page === "blackjackPoker" ? "active" : ""}
          onClick={() => setPage("blackjackPoker")}
        >
          Blackjack Poker
        </button>
        <button
          type="button"
          className={page === "rules" ? "active" : ""}
          onClick={() => setPage("rules")}
        >
          Rules
        </button>
      </nav>
      )}

      <div className="profile">
        {user.role !== "admin" && (
        <div className="reload-controls" ref={reloadMenuRef}>
          <button
            className="reload-button"
            type="button"
            onClick={toggleReloadMenu}
            aria-expanded={reloadMenuOpen}
            aria-haspopup="menu"
            disabled={busy || reloading}
            title={user.balance_cents > 20_000
              ? "Cash reload is available when your balance is $200 or less."
              : `Add ${formatMoney(reloadAmount)} in demo play money`}
          >
            {reloading
              ? "Reloading…"
              : "Cash reload"}
          </button>
          {reloadMenuOpen && (
            <div className="reload-menu" role="menu" aria-label="Cash reload amount">
              {!canReload ? (
                <p className="reload-menu-notice">Reload available at balances of $200 or less.</p>
              ) : (
                reloadOptions.map(({ amount, label }) => (
                  <button
                    key={amount}
                    type="button"
                    role="menuitem"
                    className={reloadAmount === amount ? "selected" : ""}
                    disabled={busy || reloading}
                    onClick={() => chooseReloadAmount(amount)}
                  >
                    {label}
                  </button>
                ))
              )}
            </div>
          )}
        </div>
        )}
        <div className="profile-actions">
          <button
                className="profile-account"
                type="button"
                onClick={onAccount}
                aria-label={`Open account settings for ${user.display_name || user.username}`}
          >
                <span className="status-dot" />
                <small>{user.display_name || user.username}</small>
                <strong>{user.role === "admin" ? "Admin" : formatMoney(user.balance_cents)}</strong>
          </button>
          <button
                className="logout-button"
                type="button"
                onClick={onLogout}
                disabled={busy}
          >
                Sign out
          </button>
        </div>
      </div>
    </header>
  );
}

function AccountSettings({ user, onClose, onSaved }) {
  const [username, setUsername] = useState(user.username);
  const [displayName, setDisplayName] = useState(user.display_name || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setSaved(false);
    if (newPassword !== confirmPassword) {
      setError("New passwords do not match.");
      return;
    }

    setBusy(true);
    try {
      const response = await updateAccountProfile({
        username,
        display_name: displayName,
        current_password: currentPassword,
        new_password: newPassword,
      });
      onSaved(response.user);
      setUsername(response.user.username);
      setDisplayName(response.user.display_name);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setSaved(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="account-overlay" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose();
    }}>
      <section
        className="account-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="account-settings-title"
      >
        <button className="account-close" type="button" onClick={onClose} aria-label="Close account settings">
          ×
        </button>
        <p className="eyebrow">ACCOUNT</p>
        <h2 id="account-settings-title">Account settings</h2>
        <p className="account-settings-copy">Update your username or name, or choose a new password.</p>
        <form className="auth-form account-form" onSubmit={submit}>
          <label>
            Username
            <input
              autoComplete="username"
              minLength={3}
              maxLength={20}
              pattern="[A-Za-z0-9_]{3,20}"
              required
              value={username}
              onChange={(event) => setUsername(event.target.value)}
            />
          </label>
          <label>
            Name
            <input
              autoComplete="name"
              maxLength={80}
              required
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
            />
          </label>
          <label>
            Current password <span className="optional-label">required to save changes</span>
            <input
              type="password"
              autoComplete="current-password"
              required
              value={currentPassword}
              onChange={(event) => setCurrentPassword(event.target.value)}
            />
          </label>
          <label>
            New password <span className="optional-label">leave blank to keep current</span>
            <input
              type="password"
              autoComplete="new-password"
              minLength={8}
              maxLength={128}
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
            />
          </label>
          {newPassword && (
            <label>
              Confirm new password
              <input
                type="password"
                autoComplete="new-password"
                required
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
              />
            </label>
          )}
          {error && <div className="error-banner" role="alert">{error}</div>}
          {saved && <p className="account-success" role="status">Account updated.</p>}
          <div className="account-actions">
            <button className="auth-submit" type="submit" disabled={busy}>
              {busy ? "Saving…" : "Save changes"}
            </button>
            <button className="account-cancel" type="button" onClick={onClose} disabled={busy}>
              Close
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

function AuthScreen({ onAuthenticated, initialError }) {
  const [mode, setMode] = useState("login");
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(initialError || "");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);

    try {
      const response = mode === "login"
        ? await loginAccount({ username, password })
        : await signupAccount({
          username,
          password,
          display_name: displayName,
          email,
        });
      onAuthenticated(response.user);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  function changeMode(nextMode) {
    setMode(nextMode);
    setError("");
  }

  return (
    <main className="auth-page">
      <section className="auth-card">
        <div className="auth-brand">
          <span className="brand-mark">DC</span>
          <p className="eyebrow">DECKSIDE CASINO</p>
        </div>
        <h1>{mode === "login" ? "Welcome back." : "Join the table."}</h1>
        <p className="auth-copy">
          Sign in to play with your account balance and saved game sessions.
        </p>

        <div className="auth-tabs">
          <button
            type="button"
            className={mode === "login" ? "active" : ""}
            onClick={() => changeMode("login")}
          >
            Sign in
          </button>
          <button
            type="button"
            className={mode === "signup" ? "active" : ""}
            onClick={() => changeMode("signup")}
          >
            Create account
          </button>
        </div>

        <form className="auth-form" onSubmit={submit}>
          {mode === "signup" && (
            <>
              <label>
                Display name
                <input
                  autoComplete="name"
                  maxLength="80"
                  value={displayName}
                  onChange={(event) => setDisplayName(event.target.value)}
                  placeholder="Your name at the table"
                />
              </label>
              <label>
                Email <span className="optional-label">optional</span>
                <input
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@example.com"
                />
              </label>
            </>
          )}
          <label>
            Username
            <input
              autoComplete="username"
              minLength="3"
              maxLength="20"
              required
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              placeholder="Your username"
            />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              minLength={mode === "signup" ? 8 : undefined}
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder={mode === "signup" ? "At least 8 characters" : "Your password"}
            />
          </label>
          {error && <div className="error-banner" role="alert">{error}</div>}
          <button className="auth-submit" type="submit" disabled={busy}>
            {busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
          </button>
        </form>

        <p className="auth-footnote">
          Demo accounts are created by the backend seed command. Keep your
          account credentials private.
        </p>
      </section>
    </main>
  );
}

function GameCard({ cards, theme }) {
  return (
    <div className="game-card-preview">
      <CardRow cards={cards} theme={theme} />
    </div>
  );
}

function Lobby({ user, onPlay }) {
  return (
    <main className="lobby">
      <section className="hero-panel">
        <p className="eyebrow">WELCOME, {(user.display_name || user.username).toUpperCase()}</p>
        <h1>Choose your game.</h1>
        <p className="hero-copy">
          Choose a table to begin; wagers and results are managed by the casino server.
        </p>
        <div className="hero-stats">
          <div><strong>Blackjack</strong><span>Dealer table</span></div>
          <div><strong>Texas Hold&apos;em</strong><span>Server-based table</span></div>
          <div><strong>3 styles</strong><span>Card themes</span></div>
        </div>
      </section>

      <section className="game-grid">
        <article className="game-card featured">
          <GameCard cards={["AS", "KH"]} theme="classic" />
          <div className="game-card-copy">
            <span className="tag">DEALER TABLE</span>
            <h2>Blackjack</h2>
            <p>
              Play a server-dealt hand with hit, stand, and double-down actions.
              Your balance updates when the round settles.
            </p>
            <button type="button" onClick={() => onPlay("blackjack")}>
              Play Blackjack <span>→</span>
            </button>
          </div>
        </article>

        <article className="game-card compact">
          <GameCard cards={["10C", "JH"]} theme="dark" />
          <div className="game-card-copy">
            <span className="tag muted">SERVER-BASED TABLE</span>
            <h2>Texas Hold&apos;em</h2>
            <p>Join a table, play each betting street, and cash out your chips.</p>
            <button type="button" onClick={() => onPlay("poker")}>
              Play Poker <span>→</span>
            </button>
          </div>
        </article>

        <article className="game-card compact">
          <GameCard cards={["AH", "AH"]} theme="modern" />
          <div className="game-card-copy">
            <span className="tag muted">GAME VARIANT</span>
            <h2>Blackjack Poker</h2>
            <p>Play the variant, including its special hands, split payouts, and 22+ rule.</p>
            <button type="button" onClick={() => onPlay("blackjackPoker")}>
              Play Blackjack Poker <span>→</span>
            </button>
          </div>
        </article>
      </section>
      <button className="rules-link" type="button" onClick={() => onPlay("rules")}>
        New to the tables? Read the game rules <span>→</span>
      </button>
    </main>
  );
}

function RulesPage({ onPlay }) {
  return (
    <main className="rules-page">
      <section className="rules-hero">
        <p className="eyebrow">HOW TO PLAY</p>
        <h1>Table rules,<br />made clear.</h1>
        <p>
          Quick guides to the games available at Deckside Casino. These
          tables use play-money balances; no real-money deposits are processed.
        </p>
      </section>

      <div className="rules-sections">
        <section className="rules-section" id="blackjack-rules">
          <div className="rules-section-heading">
            <span className="rules-index">01</span>
            <div>
              <p className="eyebrow">THE CLASSIC</p>
              <h2>Blackjack</h2>
            </div>
            <button type="button" onClick={() => onPlay("blackjack")}>Play Blackjack →</button>
          </div>
          <div className="rules-content-grid">
            <article className="rules-copy">
              <h3>Objective</h3>
              <p>Beat the dealer by getting closer to 21 without going over. Number cards count at face value, J/Q/K count as 10, and an ace counts as 1 or 11.</p>
              <h3>On your turn</h3>
              <p>You are dealt two cards. Choose <b>Hit</b> to take another card, <b>Stand</b> to keep your total, or <b>Double</b> to double your wager and take exactly one more card.</p>
            </article>
            <article className="rules-payout">
              <h3>Payouts</h3>
              <div><span>Regular win</span><strong>2× wager returned</strong></div>
              <div><span>Natural blackjack</span><strong>2.5× wager returned</strong></div>
              <div><span>Push (tie)</span><strong>Wager returned</strong></div>
              <div><span>Loss or bust</span><strong>No payout</strong></div>
              <p>Example: a $50 regular win returns $100 total ($50 stake + $50 winnings).</p>
            </article>
          </div>
        </section>

        <section className="rules-section" id="holdem-rules">
          <div className="rules-section-heading">
            <span className="rules-index">02</span>
            <div>
              <p className="eyebrow">COMMUNITY-CARD POKER</p>
              <h2>Texas Hold&apos;em</h2>
            </div>
            <button type="button" onClick={() => onPlay("poker")}>Play Hold&apos;em →</button>
          </div>
          <div className="rules-content-grid">
            <article className="rules-copy">
              <h3>Objective</h3>
              <p>Make the best five-card poker hand using any combination of your two private cards and the five community cards. The best hand wins the pot; if hands tie, the pot is split.</p>
              <h3>Betting rounds</h3>
              <p>Each hand moves through pre-flop, flop (three community cards), turn (fourth card), and river (fifth card). On your turn you may <b>Fold</b>, <b>Check</b> when no bet is due, <b>Call</b> a bet, or <b>Raise</b>. Players who remain see a showdown.</p>
              <p>The table posts small and big blinds before dealing. Opponents are computer-controlled players or other server players.</p>
            </article>
            <article className="rules-payout">
              <h3>Hand rankings</h3>
              <ol className="hand-rankings">
                <li><span>Royal / straight flush</span><b>Highest</b></li>
                <li><span>Four of a kind</span></li>
                <li><span>Full house</span></li>
                <li><span>Flush</span></li>
                <li><span>Straight</span></li>
                <li><span>Three of a kind</span></li>
                <li><span>Two pair</span></li>
                <li><span>One pair</span></li>
                <li><span>High card</span><b>Lowest</b></li>
              </ol>
              <p>Folded players leave the hand and cannot win the pot. The table stack is separate from your account balance until you cash out.</p>
            </article>
          </div>
        </section>

        <section className="rules-section" id="blackjack-poker-rules">
          <div className="rules-section-heading">
            <span className="rules-index">03</span>
            <div>
              <p className="eyebrow">DECKSIDE CASINO </p>
              <h2>Blackjack Poker</h2>
            </div>
            <button type="button" onClick={() => onPlay("blackjackPoker")}>Play Blackjack Poker →</button>
          </div>
          <div className="rules-content-grid">
            <article className="rules-copy">
              <h3>Objective and card values</h3>
              <p>Compete against the player-dealer. Number cards count at face value, 10/J/Q/K count as 10, and an ace counts as 1 or 11 when that keeps the hand at 21 or below. The best total up to 21 wins, unless a special rule applies.</p>
              <h3>Play and showdown</h3>
              <p>After the initial two-card deal, choose <b>Hit</b>, <b>Stand</b>, or <b>Split</b> when your first two cards match in rank. The dealer draws to at least 17. Equal totals at 21 or less push.</p>
              <p>For a hand over 21, the player loses except when the dealer has exactly three cards totaling 26; that result is a push. Two Aces of Hearts is the highest hand and beats other hands.</p>
            </article>
            <article className="rules-payout">
              <h3>Published hand chart</h3>
              <ol className="royal-flush-rankings">
                <li><span>Two Aces of Hearts</span><b>3:1</b></li>
                <li><span>Blackjack (ace + 10-value)</span><b>6:5</b></li>
                <li><span>Split Aces of Hearts</span><b>Even</b></li>
                <li><span>Split ace + 10-value</span><b>Even</b></li>
                <li><span>Totals 21 down to 12</span><b>Even</b></li>
              </ol>
              <p>Split Aces receive one additional card and then stand. This implementation permits one split. A six-deck shoe is used so the special two-Aces-of-Hearts hand can be dealt.</p>
            </article>
          </div>
        </section>
      </div>
      <p className="rules-disclaimer">Rules summarize this app&apos;s current implementation and the Deckside Casino published hand chart. Play responsibly.</p>
    </main>
  );
}

function ThemePicker({ theme, setTheme }) {
  return (
    <div className="theme-picker" aria-label="Card theme">
      {["classic", "modern", "dark"].map((option) => (
        <button
          type="button"
          key={option}
          className={theme === option ? "active" : ""}
          onClick={() => setTheme(option)}
        >
          {option}
        </button>
      ))}
    </div>
  );
}

function BlackjackPokerGame({ user, setUser }) {
  const [round, setRound] = useState(null);
  const [bet, setBet] = useState(1000);
  const [theme, setTheme] = useState("classic");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getBlackjackPokerRound()
      .then((response) => {
        if (active) {
          setRound(response.round);
          setUser(response.user);
        }
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setBusy(false);
      });

    return () => { active = false; };
  }, [setUser]);

  async function runAction(callback) {
    setBusy(true);
    setError("");
    try {
      const response = await callback();
      setRound(response.round);
      setUser(response.user);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  const active = round?.status === "active";
  const dealerCards = round
    ? [...round.dealer_cards, ...(round.dealer_hidden ? ["HIDDEN"] : [])]
    : [];
  const activeHand = round?.hands?.find((hand) => hand.active);

  return (
    <main className="game-page">
      <div className="game-heading">
        <div>
          <p className="eyebrow">DECKSIDE CASINO · SERVER-DEALT</p>
          <h1>Blackjack Poker</h1>
          <p>
            Build the strongest total. Two aces of hearts is the top hand.
          </p>
        </div>
        <ThemePicker theme={theme} setTheme={setTheme} />
      </div>

      <section className="table-shell">
        <div className="table-felt">
          <div className="table-label">PLAYER-DEALER</div>
          <div className="hand-area dealer-area">
            <div className="hand-title">
              <span>Player-dealer</span>
              {round && <strong>{round.dealer_hidden ? "?" : round.dealer_total}</strong>}
            </div>
            {dealerCards.length
              ? <CardRow cards={dealerCards} theme={theme} />
              : <div className="empty-hand">Waiting for deal</div>}
          </div>

          <div className="table-message" role="status">
            {busy && !round ? "Loading your table…" : round?.message || "Choose a wager, then deal."}
          </div>

          <div className="hand-area player-area blackjack-poker-hands">
            <div className="hand-title">
              <span>{round?.hands?.length > 1 ? `Hand ${(round.active_hand ?? 0) + 1}` : "Your hand"}</span>
              {activeHand && <strong>{activeHand.total}</strong>}
            </div>
            {round?.hands?.length
              ? (
                <div className={`player-hands ${round.hands.length > 1 ? "split-hands" : ""}`}>
                  {round.hands.map((hand, index) => (
                    <div className={`player-hand ${hand.active ? "active" : ""}`} key={`hand-${index}`}>
                      {round.hands.length > 1 && (
                        <div className="split-hand-label">
                          Hand {index + 1}
                          {hand.active && <span>YOUR TURN</span>}
                          {!active && hand.outcome && <span>{hand.outcome.toUpperCase()}</span>}
                        </div>
                      )}
                      <CardRow cards={hand.cards} theme={theme} />
                      <div className="split-hand-total">
                        <span>Total {hand.total}</span>
                        <span>Wager {formatMoney(hand.bet_cents)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )
              : <div className="empty-hand">Place a wager to begin</div>}
          </div>
        </div>

        <aside className="control-panel">
          <div className="control-heading">
            <span>{active ? "TOTAL WAGER" : "YOUR WAGER"}</span>
            <strong>{formatMoney(round?.bet_cents ?? bet)}</strong>
          </div>

          {!active && (
            <div className="bet-grid">
              {[500, 1000, 2500, 5000].map((amount) => (
                <button
                  type="button"
                  key={amount}
                  disabled={busy || amount > user.balance_cents}
                  className={bet === amount ? "active" : ""}
                  onClick={() => setBet(amount)}
                >
                  <span>{formatMoney(amount)}</span>
                </button>
              ))}
            </div>
          )}

          <div className="action-grid">
            {!round && (
              <button
                className="primary"
                type="button"
                disabled={busy || bet > user.balance_cents}
                onClick={() => runAction(() => startBlackjackPokerRound(bet))}
              >
                Deal cards
              </button>
            )}
            {active && activeHand && (
              <>
                <button
                  className="primary"
                  type="button"
                  disabled={busy || !round.can_hit}
                  onClick={() => runAction(() => actOnBlackjackPokerRound(round.id, "hit"))}
                >
                  Hit
                </button>
                <button
                  type="button"
                  disabled={busy || !round.can_stand}
                  onClick={() => runAction(() => actOnBlackjackPokerRound(round.id, "stand"))}
                >
                  Stand
                </button>
                {round.can_split && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => runAction(() => actOnBlackjackPokerRound(round.id, "split"))}
                  >
                    Split
                  </button>
                )}
              </>
            )}
            {round && !active && (
              <button
                className="primary"
                type="button"
                disabled={busy}
                onClick={() => {
                  setRound(null);
                  setError("");
                }}
              >
                New hand
              </button>
            )}
          </div>

          {error && <div className="error-banner" role="alert">{error}</div>}
          {round && !active && (
            <div className="settlement-card" role="status">
              <span>Round payout</span>
              <strong>{formatMoney(round.payout_cents)}</strong>
              <span className="settlement-result">{round.result}</span>
            </div>
          )}
          <div className="rules-card">
            <strong>Game hand chart</strong>
            <div><span>1</span><p>Two aces of hearts</p><b>3:1</b></div>
            <div><span>2</span><p>Natural blackjack</p><b>6:5</b></div>
            <div><span>3</span><p>Totals 21 to 12</p><b>Even</b></div>
            <div><span>4</span><p>Split blackjack / hearts</p><b>Even</b></div>
            <p className="rule-note">A 22+ hand loses unless the player-dealer has a three-card 26 (push).</p>
          </div>
        </aside>
      </section>
    </main>
  );
}

function BlackjackGame({ user, setUser }) {
  const [round, setRound] = useState(null);
  const [bet, setBet] = useState(1000);
  const [theme, setTheme] = useState("classic");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getBlackjackRound()
      .then((response) => {
        if (active) {
          setRound(response.round);
          setUser(response.user);
        }
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setBusy(false);
      });

    return () => { active = false; };
  }, [setUser]);


  
  async function runAction(callback) {
    setBusy(true);
    setError("");
    try {
      const response = await callback();
      setRound(response.round);
      setUser(response.user);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  const active = round?.status === "active";
  const dealerCards = round
    ? [...round.dealer_cards, ...(round.dealer_hidden ? ["HIDDEN"] : [])]
    : [];

  return (
    <main className="game-page">
      <div className="game-heading">
        <div>
          <p className="eyebrow">SERVER-DEALT TABLE</p>
          <h1>Blackjack</h1>
          <p>Hit, stand, or double down.</p>
        </div>
        <ThemePicker theme={theme} setTheme={setTheme} />
      </div>

      <section className="table-shell">
        <div className="table-felt">
          <div className="table-label">DEALER</div>
          <div className="hand-area dealer-area">
            <div className="hand-title">
              <span>Dealer</span>
              {round && <strong>{round.dealer_hidden ? "?" : round.dealer_total}</strong>}
            </div>
            {dealerCards.length > 0
              ? <CardRow cards={dealerCards} theme={theme} />
              : <div className="empty-hand">Waiting for deal</div>}
          </div>

          <div className="table-message" role="status">
            {busy && !round ? "Loading your table…" : round?.message || "Choose a wager, then deal."}
          </div>

          <div className="hand-area player-area">
            <div className="hand-title">
              <span>Your hand</span>
              {round && <strong>{round.player_total}</strong>}
            </div>
            {round?.player_cards?.length
              ? <CardRow cards={round.player_cards} theme={theme} />
              : <div className="empty-hand">Place a wager to begin</div>}
          </div>
        </div>

        <aside className="control-panel">
          <div className="control-heading">
            <span>{active ? "CURRENT WAGER" : "YOUR WAGER"}</span>
            <strong>{formatMoney(round?.bet_cents ?? bet)}</strong>
          </div>
          {!active && (
            <div className="bet-grid">
              {BLACKJACK_BETS.map((amount) => (
                <button
                  type="button"
                  key={amount}
                  disabled={busy || amount > user.balance_cents}
                  className={bet === amount ? "active" : ""}
                  onClick={() => setBet(amount)}
                >
                  <span>{formatMoney(amount)}</span>
                </button>
              ))}
            </div>
          )}

          <div className="action-grid">
            {!round && (
              <button
                className="primary"
                type="button"
                disabled={busy || bet > user.balance_cents}
                onClick={() => runAction(() => startBlackjackRound(bet))}
              >
                Deal cards
              </button>
            )}
            {active && (
              <>
                <button
                  className="primary"
                  type="button"
                  disabled={busy || !round.can_hit}
                  onClick={() => runAction(() => actOnBlackjackRound(round.id, "hit"))}
                >
                  Hit
                </button>
                <button
                  type="button"
                  disabled={busy || !round.can_stand}
                  onClick={() => runAction(() => actOnBlackjackRound(round.id, "stand"))}
                >
                  Stand
                </button>
                {round.can_double && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => runAction(() => actOnBlackjackRound(round.id, "double"))}
                  >
                    Double
                  </button>
                )}
              </>
            )}
            {round && !active && (
              <button
                className="primary"
                type="button"
                disabled={busy}
                onClick={() => {
                  setRound(null);
                  setError("");
                }}
              >
                New hand
              </button>
            )}
          </div>

          {error && <div className="error-banner" role="alert">{error}</div>}
          {round && !active && (
            <div className="settlement-card" role="status">
              <span>Total returned (includes wager)</span>
              <strong>{formatMoney(round.payout_cents)}</strong>
              <span className="settlement-result">
                {round.net_result_cents > 0
                  ? `Net win: ${formatMoney(round.net_result_cents)}`
                  : round.net_result_cents === 0
                    ? "Net result: even"
                    : `Net loss: ${formatMoney(Math.abs(round.net_result_cents))}`}
              </span>
            </div>
          )}
          <div className="rules-card">
            <strong>Regular win returns 2× wager</strong>
            <div><span>1</span><p>$50 wager win</p><b>$100 back</b></div>
            <div><span>2</span><p>Natural blackjack</p><b>3:2 profit</b></div>
            <div><span>3</span><p>Dealer stands on 17</p><b>Rule</b></div>
            <div><span>4</span><p>Same total</p><b>Push</b></div>
            <div><span>5</span><p>Over 21</p><b>Bust</b></div>
          </div>
        </aside>
      </section>
    </main>
  );
}

function PokerGame({ user, setUser }) {
  const [table, setTable] = useState(null);
  const [buyIn, setBuyIn] = useState(10000);
  const [numBots, setNumBots] = useState(3);
  const [opponentMode, setOpponentMode] = useState("computer");
  const [maxPlayers, setMaxPlayers] = useState(4);
  const [lobbies, setLobbies] = useState([]);
  const [roomCode, setRoomCode] = useState("");
  const [chatError, setChatError] = useState("");
  const [raiseTo, setRaiseTo] = useState(0);
  const [theme, setTheme] = useState("modern");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function refresh() {
      try {
        const [tableResponse, lobbyResponse] = await Promise.all([
          getPokerTable(),
          getPokerLobbies(),
        ]);
        if (!active) return;
        setTable(tableResponse.table);
        setUser(tableResponse.user);
        setLobbies(lobbyResponse.lobbies);
        setError("");
      } catch (requestError) {
        if (active) setError(requestError.message);
      } finally {
        if (active) setBusy(false);
      }
    }

    refresh();
    const interval = window.setInterval(refresh, 2000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [setUser]);

  async function runAction(callback) {
    setBusy(true);
    setError("");
    try {
      const response = await callback();
      if (response.table !== undefined) setTable(response.table);
      if (response.user) setUser(response.user);
      if (response.cashout_cents !== undefined) setTable(null);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function sendChatMessage(message) {
    setBusy(true);
    setChatError("");
    try {
      const response = await sendPokerChatMessage(message);
      setTable(response.table);
      return true;
    } catch (requestError) {
      setChatError(requestError.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  const viewer = table?.seats?.find((seat) => seat.is_viewer) || table?.seats?.[0];
  const viewerSeatId = viewer?.seat_id ?? 0;
  const maxRaise = viewer ? viewer.current_bet + viewer.chips : 0;
  const minimumRaise = table ? table.current_bet + table.big_blind : 0;
  const hasTable = Boolean(table);

  const effectiveRaiseTo = Math.min(
    Math.max(raiseTo || minimumRaise, minimumRaise),
    maxRaise,
  );

  return (
    <main className="game-page">
      <div className="game-heading">
        <div>
          <p className="eyebrow">{opponentMode === "human" || table?.human_mode ? "REGULAR-PLAYER OR SERVER-MANAGED TABLE" : "SERVER-MANAGED TABLE"}</p>
          <h1>Texas Hold&apos;em</h1>
          <p>Actions, cards, and chip stacks come from the poker table.</p>
        </div>
        <ThemePicker theme={theme} setTheme={setTheme} />
      </div>

      {!hasTable ? (
        <section className="poker-lobby-panel">
          <div className="poker-intro">
            <span className="poker-emblem">♠</span>
            <div>
              <p className="eyebrow">START A TABLE</p>
              <h2>Choose your table.</h2>
              <p>Play against computer opponents or other server players. Your buy-in is debited from your account and returned when you cash out.</p>
            </div>
          </div>
          <div className="poker-setup">
              <label>
                Opponent mode
                <select value={opponentMode} onChange={(event) => setOpponentMode(event.target.value)}>
                  <option value="computer">Computer players</option>
                  <option value="human">Regular players</option>
                </select>
              </label>
            <label>
              Buy-in
              <select value={buyIn} onChange={(event) => setBuyIn(Number(event.target.value))}>
                {POKER_BUY_INS.map((amount) => (
                  <option key={amount} value={amount} disabled={amount > user.balance_cents}>
                    {formatMoney(amount)}
                  </option>
                ))}
              </select>
            </label>
            {opponentMode === "computer" ? (
              <>
                <label>
                  Opponents
                  <select value={numBots} onChange={(event) => setNumBots(Number(event.target.value))}>
                    {[1, 2, 3, 4, 5].map((count) => (
                      <option key={count} value={count}>{count} {count === 1 ? "bot" : "bots"}</option>
                    ))}
                  </select>
                </label>
                <button
                  className="auth-submit"
                  type="button"
                  disabled={busy || buyIn > user.balance_cents}
                  onClick={() => runAction(() => startPokerTable(buyIn, numBots))}
                >
                  {busy ? "Loading table…" : "Join table"}
                </button>
              </>
            ) : (
              <>
                <label>
                  Table size
                  <select value={maxPlayers} onChange={(event) => setMaxPlayers(Number(event.target.value))}>
                    {[2, 3, 4, 5, 6].map((count) => (
                      <option key={count} value={count}>{count} players</option>
                    ))}
                  </select>
                </label>
                <button
                  className="auth-submit"
                  type="button"
                  disabled={busy || buyIn > user.balance_cents}
                  onClick={() => runAction(() => createHumanPokerTable(buyIn, maxPlayers))}
                >
                  {busy ? "Creating table…" : "Create table"}
                </button>
              </>
            )}
          </div>
          {opponentMode === "human" && (
            <div className="poker-lobbies">
              <h3>Open tables for regular players</h3>
              <form
                className="poker-code-entry"
                onSubmit={(event) => {
                  event.preventDefault();
                  runAction(() => joinHumanPokerTable(roomCode.trim()));
                }}
              >
                <label className="visually-hidden" htmlFor="poker-room-code">
                  Enter room code
                </label>
                <input
                  id="poker-room-code"
                  className="poker-code-input"
                  type="text"
                  value={roomCode}
                  onChange={(event) => setRoomCode(event.target.value.toUpperCase())}
                  placeholder="Enter room code"
                  maxLength={6}
                  autoComplete="off"
                />
                <button type="submit" disabled={busy || !roomCode.trim()}>
                  Join by code
                </button>
              </form>
              {lobbies.length === 0 ? (
                <p>No open tables. Create one to get a room code.</p>
              ) : (
                lobbies.map((lobby) => (
                  <div className="poker-lobby-row" key={lobby.room_code}>
                    <span>
                      <strong>{lobby.room_code}</strong>
                      <small>{lobby.host_name} · {lobby.player_count}/{lobby.max_players} · {formatMoney(lobby.buy_in_cents)} buy-in</small>
                    </span>
                    <button
                      type="button"
                      disabled={busy || lobby.buy_in_cents > user.balance_cents}
                      onClick={() => runAction(() => joinHumanPokerTable(lobby.room_code))}
                    >
                      Join
                    </button>
                  </div>
                ))
              )}
            </div>
          )}
          {error && <div className="error-banner" role="alert">{error}</div>}
        </section>
      ) : table.waiting ? (
        <section className="poker-lobby-panel">
          <div className="poker-intro">
            <span className="poker-emblem">♠</span>
            <div>
              <p className="eyebrow">REGULAR-PLAYER TABLE</p>
              <h2>Waiting for players.</h2>
              <p>Share room code <strong>{table.room_code}</strong>. The hand starts when all {table.max_players} seats are filled.</p>
            </div>
          </div>
          <div className="poker-lobbies">
            {table.seats.map((seat) => (
              <div className="poker-lobby-row" key={seat.seat_id}>
                <span>
                  <strong>{seat.name}</strong>
                  <small>{seat.is_viewer ? "Your seat" : "Player"} · {formatMoney(seat.chips)} stack</small>
                </span>
              </div>
            ))}
          </div>
          <PokerChat
            messages={table.chat_messages || []}
            busy={busy}
            error={chatError}
            onSend={sendChatMessage}
          />
          <button
            type="button"
            className="auth-submit"
            disabled={busy}
            onClick={() => runAction(cashOutPokerTable)}
          >
            Leave and cash out
          </button>
          {error && <div className="error-banner" role="alert">{error}</div>}
        </section>
      ) : (
        <section className="poker-table-layout">
          <div className="poker-table-main">
            <div className="poker-board">
              <div className="poker-pot">POT <strong>{formatMoney(table.pot)}</strong></div>
              <div className="community-cards">
                {table.community.length
                  ? <CardRow cards={table.community} theme={theme} size="md" />
                  : <span className="board-placeholder">Community cards appear here</span>}
              </div>
              <span className="poker-stage">{table.status.replace("-", " ")}</span>
            </div>

            <div className="poker-seats">
              {table.seats.map((seat) => (
                <article
                  className={`poker-seat ${seat.seat_id === table.active_seat && table.status !== "showdown" ? "turn" : ""} ${seat.folded ? "folded" : ""}`}
                  key={seat.seat_id}
                >
                  <div className="seat-heading">
                    <strong>{seat.name}{seat.is_viewer ? " (You)" : ""}</strong>
                    <span>{seat.is_bot ? "BOT" : "PLAYER"}</span>
                  </div>
                  {seat.is_viewer && table.viewer_hand && (
                    <p className="seat-hand-rank">
                      <strong>{table.viewer_hand.label}</strong>
                      {table.viewer_hand.win_chance != null && ` · ${table.viewer_hand.win_chance}% win`}
                    </p>
                  )}
                  <p className="seat-stack">Stack {formatMoney(seat.chips)}</p>
                  {seat.hand.length > 0 && (
                    <CardRow cards={seat.hand} theme={theme} size="sm" />
                  )}
                  {seat.folded && <span className="seat-state">Folded</span>}
                  {seat.all_in && <span className="seat-state">All in</span>}
                  {seat.current_bet > 0 && <span className="seat-bet">Bet {formatMoney(seat.current_bet)}</span>}
                </article>
              ))}
            </div>

            {table.winners.length > 0 && (
              <div className="winner-banner" role="status">
                {table.winners.map((winner) => `${winner.name} wins ${formatMoney(winner.amount)}`).join(" · ")}
              </div>
            )}
            {table.human_mode && (
              <PokerChat
                messages={table.chat_messages || []}
                busy={busy}
                error={chatError}
                onSend={sendChatMessage}
              />
            )}
          </div>

          <aside className="control-panel poker-controls">
            <div className="control-heading">
              <span>YOUR TABLE STACK</span>
              <strong>{formatMoney(viewer.chips)}</strong>
            </div>
            <div className="poker-info">
              <div><span>Street</span><strong>{table.status}</strong></div>
              <div>
                <span>Your hand</span>
                <strong>
                  {table.viewer_hand
                    ? `${table.viewer_hand.label} (${table.viewer_hand.win_chance}%)`
                    : "—"}
                </strong>
              </div>
              <div><span>Pot</span><strong>{formatMoney(table.pot)}</strong></div>
              <div><span>To call</span><strong>{formatMoney(table.to_call)}</strong></div>
              <div><span>Big blind</span><strong>{formatMoney(table.big_blind)}</strong></div>
            </div>

            {table.status !== "showdown" && table.active_seat === viewerSeatId && (
              <>
                <div className="action-grid poker-action-grid">
                  <button type="button" disabled={busy} onClick={() => runAction(() => actOnPokerTable("fold"))}>Fold</button>
                  {table.can_check && (
                    <button className="primary" type="button" disabled={busy} onClick={() => runAction(() => actOnPokerTable("check"))}>Check</button>
                  )}
                  {table.can_call && (
                    <button className="primary" type="button" disabled={busy} onClick={() => runAction(() => actOnPokerTable("call"))}>
                      Call {formatMoney(table.to_call)}
                    </button>
                  )}
                  {table.can_raise && (
                    <div className="raise-control">
                      <label>
                        Raise to
                        <input
                          type="number"
                          min={minimumRaise}
                          max={maxRaise}
                          step={table.big_blind}
                          value={effectiveRaiseTo}
                          onChange={(event) => setRaiseTo(Number(event.target.value))}
                        />
                      </label>
                      <button
                        type="button"
                        disabled={busy || effectiveRaiseTo <= table.current_bet}
                        onClick={() => runAction(() => actOnPokerTable("raise", effectiveRaiseTo))}
                      >
                        Raise
                      </button>
                    </div>
                  )}
                </div>
                <p className="turn-hint">Your turn — choose an action.</p>
              </>
            )}
            {table.status !== "showdown" && table.active_seat !== viewerSeatId && (
              <p className="turn-hint">Waiting for the other players to act.</p>
            )}

            {table.status === "showdown" && (
              <div className="action-grid poker-finished-actions">
                <button
                  className="primary"
                  type="button"
                  disabled={busy || viewer.chips === 0}
                  onClick={() => runAction(startNextPokerHand)}
                >
                  Next hand
                </button>
                <button type="button" disabled={busy} onClick={() => runAction(cashOutPokerTable)}>
                  Cash out
                </button>
              </div>
            )}
            {error && <div className="error-banner" role="alert">{error}</div>}
          </aside>
        </section>
      )}
    </main>
  );
}

function PokerChat({ messages, busy, error, onSend }) {
  const [draft, setDraft] = useState("");
  const messagesContainerRef = useRef(null);
  const prevCountRef = useRef(messages.length);

  useEffect(() => {
    const container = messagesContainerRef.current;
    if (!container) return;

    const hasNewMessages = messages.length > prevCountRef.current;
    prevCountRef.current = messages.length;

    if (hasNewMessages) {
      container.scrollTo({
        top: container.scrollHeight,
        behavior: "smooth",
      });
    }
  }, [messages]);

  async function submit(event) {
    event.preventDefault();
    const message = draft.trim();
    if (!message || busy) return;
    if (await onSend(message)) setDraft("");
  }

  return (
    <section className="poker-chat" aria-label="Poker table chat">
      <h3>Table chat</h3>
      <div
        ref={messagesContainerRef}
        className="poker-chat-messages"
        aria-live="polite"
      >
        {messages.length === 0 ? (
          <p className="poker-chat-empty">No messages yet. Say hello!</p>
        ) : (
          messages.map((entry, index) => (
            <p className="poker-chat-message" key={`${entry.created_at}-${index}`}>
              <strong>{entry.sender}</strong>
              <span>{entry.message}</span>
            </p>
          ))
        )}
      </div>
      <form className="poker-chat-form" onSubmit={submit}>
        <label className="visually-hidden" htmlFor="poker-chat-message">
          Write a table chat message
        </label>
        <input
          id="poker-chat-message"
          value={draft}
          maxLength={300}
          onChange={(event) => setDraft(event.target.value)}
          placeholder="Write a message…"
          autoComplete="off"
        />
        <button type="submit" disabled={busy || !draft.trim()}>Send</button>
      </form>
      {error && <div className="error-banner" role="alert">{error}</div>}
    </section>
  );
}

function App() {
  const [user, setUser] = useState(null);
  const [page, setPage] = useState("lobby");
  const [authStatus, setAuthStatus] = useState("loading");
  const [authError, setAuthError] = useState("");
  const [logoutBusy, setLogoutBusy] = useState(false);
  const [reloadBusy, setReloadBusy] = useState(false);
  const [reloadAmount, setReloadAmount] = useState(20_000);
  const [accountOpen, setAccountOpen] = useState(false);

  useEffect(() => {
    let active = true;
    getCurrentUser()
      .then((response) => {
        if (active) {
          setUser(response.user);
          setAuthStatus("signed-in");
        }
      })
      .catch((error) => {
        if (!active) return;
        if (error.status === 401) {
          setAuthStatus("signed-out");
        } else {
          setAuthError(error.message);
          setAuthStatus("signed-out");
        }
      });
    return () => { active = false; };
  }, []);

  const updateUser = useMemo(() => (nextUser) => setUser(nextUser), []);

  async function signOut() {
    setLogoutBusy(true);
    setAuthError("");
    try {
      await logoutAccount();
      setUser(null);
      setPage("lobby");
      setAuthStatus("signed-out");
    } catch (error) {
      setAuthError(error.message);
    } finally {
      setLogoutBusy(false);
    }
  }

  async function reloadBalance(amountCents) {
    setReloadBusy(true);
    setAuthError("");
    try {
      const response = await reloadPlayMoney(amountCents);
      setUser(response.user);
    } catch (error) {
      setAuthError(error.message);
    } finally {
      setReloadBusy(false);
    }
  }

  async function refreshAccount() {
    try {
      const response = await getCurrentUser();
      setUser(response.user);
      setAuthError("");
      return response.user;
    } catch (error) {
      setAuthError(error.message);
      return null;
    }
  }

  if (authStatus === "loading") {
    return <main className="auth-page"><p className="loading-label">Connecting to the casino…</p></main>;
  }

  if (authStatus !== "signed-in" || !user) {
    return (
      <AuthScreen
        initialError={authError}
        onAuthenticated={(authenticatedUser) => {
          setUser(authenticatedUser);
          setAuthError("");
          setAuthStatus("signed-in");
        }}
      />
    );
  }

  return (
    <div className="app">
      <Header
        page={page}
        setPage={setPage}
        user={user}
        onLogout={signOut}
        onReload={reloadBalance}
        reloadAmount={reloadAmount}
        setReloadAmount={setReloadAmount}
        busy={logoutBusy}
        reloading={reloadBusy}
        onAccount={() => setAccountOpen(true)}
        onRefreshUser={refreshAccount}
      />
      {accountOpen && (
        <AccountSettings
          user={user}
          onClose={() => setAccountOpen(false)}
          onSaved={setUser}
        />
      )}
      {authError && <div className="global-error error-banner" role="alert">{authError}</div>}
      {user.role === "admin" ? (
        <AdminDashboard user={user} />
      ) : (
        <>
      {page === "lobby" && <Lobby user={user} onPlay={setPage} />}
      {page === "blackjack" && <BlackjackGame user={user} setUser={updateUser} />}
      {page === "poker" && <PokerGame user={user} setUser={updateUser} />}
      {page === "blackjackPoker" && <BlackjackPokerGame user={user} setUser={updateUser} />}
      {page === "rules" && <RulesPage onPlay={setPage} />}
        </>
      )}
      <footer>
        <span>DECKSIDE CASINO</span>
        <span>Play responsibly · 21+</span>
      </footer>
    </div>
  );
}

export default App;
