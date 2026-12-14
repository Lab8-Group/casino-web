import "./PlayingCard.css";

const CARD_THEMES = new Set(["classic", "modern", "dark"]);

const SUIT_META = {
  S: { symbol: "♠", color: "black", label: "Spades" },
  spades: { symbol: "♠", color: "black", label: "Spades" },
  C: { symbol: "♣", color: "black", label: "Clubs" },
  clubs: { symbol: "♣", color: "black", label: "Clubs" },
  H: { symbol: "♥", color: "red", label: "Hearts" },
  hearts: { symbol: "♥", color: "red", label: "Hearts" },
  D: { symbol: "♦", color: "red", label: "Diamonds" },
  diamonds: { symbol: "♦", color: "red", label: "Diamonds" },
};

function normalizeCard(card) {
  if (!card || card === "HIDDEN") {
    return { hidden: true };
  }

  // Supports Blackjack dict format: { rank: "A", suit: "spades" }
  if (typeof card === "object") {
    const meta = SUIT_META[card.suit] || { symbol: "?", color: "black", label: "" };
    return {
      hidden: false,
      rank: String(card.rank),
      symbol: meta.symbol,
      color: meta.color,
      label: `${card.rank} of ${meta.label}`,
    };
  }

  // Supports Poker string format: "AS", "10H", "KD"
  const str = String(card);
  const rank = str.slice(0, -1);
  const suitCode = str.slice(-1);
  const meta = SUIT_META[suitCode] || { symbol: suitCode, color: "black", label: "" };

  return {
    hidden: false,
    rank,
    symbol: meta.symbol,
    color: meta.color,
    label: `${rank} of ${meta.label}`,
  };
}

export default function PlayingCard({
  card,
  size = "md",
  theme = "classic",
  image,
  imageAlt = "",
}) {
  const parsed = normalizeCard(card);
  const selectedTheme = CARD_THEMES.has(theme) ? theme : "classic";

  if (parsed.hidden) {
    return (
      <div
        className={`casino-card casino-card--${size} casino-card--${selectedTheme} casino-card--back`}
        aria-label="Face-down card"
      >
        <div className="casino-card__back-pattern" />
      </div>
    );
  }

  return (
    <div
      className={`casino-card casino-card--${size} casino-card--${selectedTheme} casino-card--${parsed.color}`}
      aria-label={parsed.label}
    >
      <div className="casino-card__corner casino-card__corner--top">
        <span className="casino-card__rank">{parsed.rank}</span>
        <span className="casino-card__suit-sm">{parsed.symbol}</span>
      </div>

      <div className="casino-card__center">
        {image ? (
          <img
            className="casino-card__image"
            src={image}
            alt={imageAlt}
          />
        ) : (
          <span aria-hidden="true">{parsed.symbol}</span>
        )}
      </div>

      <div className="casino-card__corner casino-card__corner--bottom">
        <span className="casino-card__rank">{parsed.rank}</span>
        <span className="casino-card__suit-sm">{parsed.symbol}</span>
      </div>
    </div>
  );
}