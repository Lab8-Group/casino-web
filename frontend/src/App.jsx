import { useMemo, useState } from "react";
import PlayingCard from "./Card";
import "./App.css";

const SUITS = ["S", "H", "D", "C"];
const RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"];
const BETS = [25, 50, 100, 250];

function makeDeck() {
  return RANKS.flatMap((rank) => SUITS.map((suit) => `${rank}${suit}`))
    .map((card) => ({ card, sort: Math.random() }))
    .sort((a, b) => a.sort - b.sort)
    .map(({ card }) => card);
}

function scoreHand(hand) {
  let score = 0;
  let aces = 0;

  for (const card of hand) {
    const rank = card.slice(0, -1);
    if (rank === "A") {
      score += 11;
      aces += 1;
    } else if (["10", "J", "Q", "K"].includes(rank)) {
      score += 10;
    } else {
      score += Number(rank);
    }
  }

  while (score > 21 && aces > 0) {
    score -= 10;
    aces -= 1;
  }

  return score;
}

function CardRow({ cards, hiddenCount = 0, theme }) {
  return (
    <div className="card-row" aria-label={`${cards.length} cards`}>
      {cards.map((card, index) => (
        <PlayingCard
          key={`${card}-${index}`}
          card={index < hiddenCount ? "HIDDEN" : card}
          theme={theme}
          size="lg"
        />
      ))}
    </div>
  );
}

function Header({ page, setPage }) {
  return (
    <header className="topbar">
      <button className="brand" type="button" onClick={() => setPage("lobby")}>
        <span className="brand-mark">R</span>
        <span>
          <strong>ROYAL FLUSH</strong>
          <small>CASINO</small>
        </span>
      </button>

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
          className={page === "game" ? "active" : ""}
          onClick={() => setPage("game")}
        >
          Blackjack Poker
        </button>
      </nav>

      <div className="profile">
        <span className="status-dot" />
        <span>
          <small>PLAYER BALANCE</small>
          <strong>$1,250.00</strong>
        </span>
      </div>
    </header>
  );
}

function Lobby({ onPlay }) {
  return (
    <main className="lobby">
      <section className="hero-panel">
        <p className="eyebrow">WELCOME TO THE TABLE</p>
        <h1>Choose your game.</h1>
        <p className="hero-copy">
          Play a premium table experience with elegant cards, clear controls,
          and instant results.
        </p>
        <div className="hero-stats">
          <div><strong>24/7</strong><span>Tables live</span></div>
          <div><strong>3</strong><span>Card styles</span></div>
          <div><strong>Instant</strong><span>Game results</span></div>
        </div>
      </section>

      <section className="game-grid">
        <article className="game-card featured">
          <div className="game-card-preview">
            <CardRow cards={["AH", "AH"]} theme="classic" />
          </div>
          <div className="game-card-copy">
            <span className="tag">FEATURED</span>
            <h2>Blackjack Poker</h2>
            <p>
              Chase the highest-ranked hand in this blackjack-inspired table
              game. Two aces of hearts are the top hand.
            </p>
            <button type="button" onClick={onPlay}>Play now <span>→</span></button>
          </div>
        </article>

        <article className="game-card compact">
          <div className="game-card-preview">
            <CardRow cards={["AS", "KD"]} theme="modern" />
          </div>
          <div className="game-card-copy">
            <span className="tag muted">CLASSIC</span>
            <h2>Blackjack</h2>
            <p>Classic blackjack with a refined modern table.</p>
            <button type="button" disabled>Coming soon</button>
          </div>
        </article>

        <article className="game-card compact">
          <div className="game-card-preview">
            <CardRow cards={["10C", "JH"]} theme="dark" />
          </div>
          <div className="game-card-copy">
            <span className="tag muted">POKER</span>
            <h2>Texas Hold&apos;em</h2>
            <p>Community-card poker for every skill level.</p>
            <button type="button" disabled>Coming soon</button>
          </div>
        </article>
      </section>
    </main>
  );
}

function BlackjackPoker() {
  const [bet, setBet] = useState(50);
  const [playerCards, setPlayerCards] = useState([]);
  const [dealerCards, setDealerCards] = useState([]);
  const [phase, setPhase] = useState("betting");
  const [message, setMessage] = useState("Choose your wager, then deal.");
  const [theme, setTheme] = useState("classic");

  const playerScore = useMemo(() => scoreHand(playerCards), [playerCards]);
  const dealerScore = useMemo(() => scoreHand(dealerCards), [dealerCards]);

  function deal() {
    const deck = makeDeck();
    const nextPlayer = [deck.pop(), deck.pop()];
    const nextDealer = [deck.pop(), deck.pop()];
    setPlayerCards(nextPlayer);
    setDealerCards(nextDealer);
    setPhase("playing");
    setMessage("Hit or stand?");
  }

  function hit() {
    const deck = makeDeck();
    const nextPlayer = [...playerCards, deck.pop()];
    setPlayerCards(nextPlayer);

    if (scoreHand(nextPlayer) > 21) {
      setPhase("finished");
      setMessage("Bust. The dealer wins.");
    }
  }

  function stand() {
    let nextDealer = [...dealerCards];
    const deck = makeDeck();
    while (scoreHand(nextDealer) < 17) {
      nextDealer = [...nextDealer, deck.pop()];
    }
    setDealerCards(nextDealer);

    const finalPlayer = scoreHand(playerCards);
    const finalDealer = scoreHand(nextDealer);
    setPhase("finished");

    if (finalPlayer > 21) {
      setMessage("Bust. The dealer wins.");
    } else if (finalDealer > 21 || finalPlayer > finalDealer) {
      setMessage(`You win $${bet.toFixed(2)}.`);
    } else if (finalPlayer === finalDealer) {
      setMessage("Push. Your wager is returned.");
    } else {
      setMessage("The dealer wins this hand.");
    }
  }

  function reset() {
    setPlayerCards([]);
    setDealerCards([]);
    setPhase("betting");
    setMessage("Choose your wager, then deal.");
  }

  return (
    <main className="game-page">
      <div className="game-heading">
        <div>
          <p className="eyebrow">LIVE TABLE</p>
          <h1>Blackjack Poker</h1>
          <p>Get as close to 21 as possible. Two aces of hearts is the top hand.</p>
        </div>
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
      </div>

      <section className="table-shell">
        <div className="table-felt">
          <div className="table-label">PLAYER-DEALER</div>
          <div className="hand-area dealer-area">
            <div className="hand-title">
              <span>Dealer</span>
              {dealerCards.length > 0 && (
                <strong>{phase === "playing" ? "?" : dealerScore}</strong>
              )}
            </div>
            {dealerCards.length > 0 ? (
              <CardRow
                cards={dealerCards}
                hiddenCount={phase === "playing" ? 1 : 0}
                theme={theme}
              />
            ) : (
              <div className="empty-hand">Waiting for deal</div>
            )}
          </div>

          <div className="table-message">{message}</div>

          <div className="hand-area player-area">
            <div className="hand-title">
              <span>Your hand</span>
              {playerCards.length > 0 && <strong>{playerScore}</strong>}
            </div>
            {playerCards.length > 0 ? (
              <CardRow cards={playerCards} theme={theme} />
            ) : (
              <div className="empty-hand">Place a wager to begin</div>
            )}
          </div>
        </div>

        <aside className="control-panel">
          <div className="control-heading">
            <span>YOUR WAGER</span>
            <strong>${bet.toFixed(2)}</strong>
          </div>

          <div className="bet-grid">
            {BETS.map((amount) => (
              <button
                type="button"
                key={amount}
                disabled={phase !== "betting"}
                className={bet === amount ? "active" : ""}
                onClick={() => setBet(amount)}
              >
                <span>${amount}</span>
              </button>
            ))}
          </div>

          <div className="action-grid">
            {phase === "betting" && (
              <button className="primary" type="button" onClick={deal}>Deal cards</button>
            )}
            {phase === "playing" && (
              <>
                <button className="primary" type="button" onClick={hit}>Hit</button>
                <button type="button" onClick={stand}>Stand</button>
              </>
            )}
            {phase === "finished" && (
              <button className="primary" type="button" onClick={reset}>New hand</button>
            )}
          </div>

          <div className="rules-card">
            <strong>Hand rankings</strong>
            <div><span>1</span><p>Two aces of hearts</p><b>3:1</b></div>
            <div><span>2</span><p>Natural blackjack</p><b>6:5</b></div>
            <div><span>3</span><p>Totals 21–12</p><b>Even</b></div>
          </div>
        </aside>
      </section>
    </main>
  );
}

function App() {
  const [page, setPage] = useState("lobby");

  return (
    <div className="app">
      <Header page={page} setPage={setPage} />
      {page === "lobby" ? (
        <Lobby onPlay={() => setPage("game")} />
      ) : (
        <BlackjackPoker />
      )}
      <footer>
        <span>ROYAL FLUSH CASINO</span>
        <span>Play responsibly · 21+</span>
      </footer>
    </div>
  );
}

export default App;
