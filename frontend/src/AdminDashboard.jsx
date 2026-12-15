// AdminDashboard.jsx - live operations view for casino staff.

import { useCallback, useEffect, useState } from "react";
import {
  adjustBalance,
  deleteUser,
  getAdminRounds,
  getAdminStats,
  getAdminTransactions,
  getAdminUsers,
  updateUser,
} from "./api/casinoApi";
import "./AdminDashboard.css";

function formatMoney(cents) {
  return ((cents || 0) / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });
}

function formatSigned(cents) {
  if (!cents) return formatMoney(0);
  return (cents > 0 ? "+" : "-") + formatMoney(Math.abs(cents));
}

function dollarsToCents(text) {
  const value = Number(text);
  return Number.isFinite(value) ? Math.round(value * 100) : null;
}

function formatDate(value) {
  if (!value) return "—";
  // SQLite drops the time zone; the server always stores UTC.
  const date = new Date(/(Z|[+-]\d\d:\d\d)$/.test(value) ? value : `${value}Z`);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function StatCard({ label, value, hint, tone }) {
  return (
    <div className={`stat-card ${tone || ""}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      {hint && <small>{hint}</small>}
    </div>
  );
}

export default function AdminDashboard({ user }) {
  const [message, setMessage] = useState(null);
  const notify = useCallback((type, text) => setMessage({ type, text }), []);

  useEffect(() => {
    if (!message) return undefined;
    const timer = setTimeout(() => setMessage(null), 4000);
    return () => clearTimeout(timer);
  }, [message]);
  const [stats, setStats] = useState(null);
  const [users, setUsers] = useState([]);
  const [rounds, setRounds] = useState([]);
  const [transactions, setTransactions] = useState([]);
  const [search, setSearch] = useState("");
  const [amounts, setAmounts] = useState({});
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [tab, setTab] = useState("players");

  const loadStats = useCallback(async () => {
    const data = await getAdminStats();
    setStats(data.stats);
  }, []);

  const loadUsers = useCallback(async (term) => {
    const data = await getAdminUsers(term);
    setUsers(data.users);
  }, []);

  const loadFeeds = useCallback(async () => {
    const [roundData, txnData] = await Promise.all([getAdminRounds(), getAdminTransactions()]);
    setRounds(roundData.rounds);
    setTransactions(txnData.transactions);
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        await Promise.all([loadStats(), loadUsers(""), loadFeeds()]);
      } catch (err) {
        notify("error", err.message);
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [loadStats, loadUsers, loadFeeds, notify]);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadUsers(search).catch((err) => notify("error", err.message));
    }, 300);
    return () => clearTimeout(timer);
  }, [search, loadUsers, notify]);

  useEffect(() => {
    const timer = setInterval(() => {
      Promise.all([loadStats(), loadUsers(search), loadFeeds()])
        .catch((err) => notify("error", err.message));
    }, 15_000);
    return () => clearInterval(timer);
  }, [loadStats, loadUsers, loadFeeds, notify, search]);

  async function refreshDashboard() {
    setRefreshing(true);
    try {
      await Promise.all([loadStats(), loadUsers(search), loadFeeds()]);
      notify("ok", "Dashboard data refreshed.");
    } catch (err) {
      notify("error", err.message);
    } finally {
      setRefreshing(false);
    }
  }

  async function run(id, action) {
    setBusyId(id);
    try {
      await action();
    } catch (err) {
      notify("error", err.message);
    } finally {
      setBusyId(null);
    }
  }

  function adjust(player, sign) {
    const cents = dollarsToCents(amounts[player.id] || "0");
    if (!cents || cents <= 0) return notify("error", "Enter a dollar amount greater than zero.");
    if (cents > 10_000_000) return notify("error", "Single adjustments are capped at $100,000.");
    run(player.id, async () => {
      const data = await adjustBalance(
        player.id,
        sign * cents,
        sign > 0 ? "Admin credit" : "Admin debit"
      );
      setUsers((current) =>
        current.map((row) => (row.id === data.user.id ? { ...row, ...data.user } : row))
      );
      setAmounts((current) => ({ ...current, [player.id]: "" }));
      await Promise.all([loadStats(), loadFeeds()]);
      notify("ok", `${sign > 0 ? "Credited" : "Debited"} ${formatMoney(cents)} ${sign > 0 ? "to" : "from"} ${player.username}.`);
    });
  }

  function toggleActive(player) {
    run(player.id, async () => {
      const data = await updateUser(player.id, { active: !player.is_active });
      setUsers((current) =>
        current.map((row) => (row.id === data.user.id ? { ...row, ...data.user } : row))
      );
      notify("ok", `${player.username} is now ${data.user.is_active ? "active" : "disabled"}.`);
    });
  }

  function remove(player) {
    if (!window.confirm(`Delete ${player.username} and all of their hands and transactions?`)) {
      return;
    }
    run(player.id, async () => {
      await deleteUser(player.id);
      setUsers((current) => current.filter((row) => row.id !== player.id));
      await Promise.all([loadStats(), loadFeeds()]);
      notify("ok", `${player.username} was deleted.`);
    });
  }

  if (loading) return <p className="muted">Loading the floor…</p>;

  return (
    <main className="admin-page">
      {message && (
        <div className={`admin-toast ${message.type}`} role="status">{message.text}</div>
      )}
      <div className="page-heading">
        <div>
          <h2>Casino operations</h2>
          <p>Signed in as {user.display_name}. Every change is written to the database.</p>
        </div>
        <span className="pill admin">Admin</span>
      </div>

      {stats && (
        <section className="stat-grid">
          <StatCard label="Players" value={stats.players} hint={`${stats.active_players} active`} />
          <StatCard label="Blackjack hands" value={stats.rounds_played} hint={`${stats.active_rounds} in play`} />
          <StatCard label="Total wagered" value={formatMoney(stats.total_wagered_cents)} />
          <StatCard label="Total paid out" value={formatMoney(stats.total_paid_cents)} />
          <StatCard
            label="House result"
            value={formatMoney(stats.house_profit_cents)}
            tone={stats.house_profit_cents >= 0 ? "up" : "down"}
            hint="All games, wagered minus paid"
          />
        </section>
      )}

      <div className="segmented" role="tablist" aria-label="Admin section">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "players"}
          className={tab === "players" ? "active" : ""}
          onClick={() => setTab("players")}
        >
          Players
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "rounds"}
          className={tab === "rounds" ? "active" : ""}
          onClick={() => setTab("rounds")}
        >
          Blackjack hands
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "ledger"}
          className={tab === "ledger" ? "active" : ""}
          onClick={() => setTab("ledger")}
        >
          Ledger
        </button>
      </div>

      {tab === "players" && (
        <section className="panel">
          <div className="panel-head">
            <h3>Player accounts</h3>
            <div className="player-tools">
              <input
                type="search"
                className="search"
                placeholder="Search username, name, email"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                aria-label="Search players"
              />
              <button
                type="button"
                className="btn small"
                onClick={refreshDashboard}
                disabled={refreshing}
              >
                {refreshing ? "Refreshing…" : "Refresh"}
              </button>
            </div>
          </div>

          {users.length === 0 ? (
            <p className="empty-state">No players match that search.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Player</th>
                    <th className="num">Balance</th>
                    <th className="num">BJ hands</th>
                    <th>Status</th>
                    <th>Adjust balance</th>
                    <th className="actions">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((player) => (
                    <tr key={player.id} className={player.is_active ? "" : "disabled-row"}>
                      <td>
                        <strong>{player.display_name}</strong>
                        <div className="sub">
                          @{player.username}
                          {player.email ? ` · ${player.email}` : ""}
                        </div>
                      </td>
                      <td className="num">{formatMoney(player.balance_cents)}</td>
                      <td className="num">{player.rounds_played}</td>
                      <td>
                        <span className={`pill ${player.is_active ? "win" : "lose"}`}>
                          {player.is_active ? "Active" : "Disabled"}
                        </span>
                      </td>
                      <td>
                        <div className="adjust">
                          <span aria-hidden="true">$</span>
                          <input
                            type="number"
                            min="0"
                            step="1"
                            placeholder="0.00"
                            value={amounts[player.id] || ""}
                            onChange={(event) =>
                              setAmounts((current) => ({
                                ...current,
                                [player.id]: event.target.value,
                              }))
                            }
                            aria-label={`Adjustment for ${player.username}`}
                          />
                          <button
                            type="button"
                            className="btn small"
                            onClick={() => adjust(player, 1)}
                            disabled={busyId === player.id}
                          >
                            Credit
                          </button>
                          <button
                            type="button"
                            className="btn small danger"
                            onClick={() => adjust(player, -1)}
                            disabled={busyId === player.id}
                          >
                            Debit
                          </button>
                        </div>
                      </td>
                      <td className="actions">
                        <button
                          type="button"
                          className="btn small"
                          onClick={() => toggleActive(player)}
                          disabled={busyId === player.id || player.id === user.id}
                        >
                          {player.is_active ? "Disable" : "Enable"}
                        </button>
                        <button
                          type="button"
                          className="btn small danger"
                          onClick={() => remove(player)}
                          disabled={busyId === player.id || player.id === user.id}
                        >
                          Delete
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === "rounds" && (
        <section className="panel">
          <div className="panel-head">
            <h3>Most recent Blackjack hands</h3>
            <span className="muted">{rounds.length} shown</span>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Hand</th>
                  <th>Player</th>
                  <th>Result</th>
                  <th className="num">Bet</th>
                  <th className="num">Payout</th>
                  <th className="num">Net</th>
                  <th>Played</th>
                </tr>
              </thead>
              <tbody>
                {rounds.map((row) => {
                  const net = row.payout_cents - row.bet_cents;
                  return (
                    <tr key={row.id}>
                      <td>#{row.id}</td>
                      <td>
                        {row.display_name} <span className="sub">@{row.username}</span>
                      </td>
                      <td>
                        <span className={`pill ${row.result || "active"}`}>
                          {row.status === "active" ? "In play" : row.result}
                        </span>
                      </td>
                      <td className="num">{formatMoney(row.bet_cents)}</td>
                      <td className="num">{formatMoney(row.payout_cents)}</td>
                      <td className={`num ${net > 0 ? "up" : net < 0 ? "down" : ""}`}>
                        {formatSigned(net)}
                      </td>
                      <td>{formatDate(row.created_at)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "ledger" && (
        <section className="panel">
          <div className="panel-head">
            <h3>Money ledger</h3>
            <span className="muted">{transactions.length} shown</span>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Player</th>
                  <th>Type</th>
                  <th>Note</th>
                  <th className="num">Amount</th>
                  <th className="num">Balance after</th>
                  <th>When</th>
                </tr>
              </thead>
              <tbody>
                {transactions.map((row) => (
                  <tr key={row.id}>
                    <td>
                      {row.display_name} <span className="sub">@{row.username}</span>
                    </td>
                    <td>
                      <span className="pill neutral">{row.kind.replaceAll("_", " ")}</span>
                    </td>
                    <td>{row.note || "—"}</td>
                    <td className={`num ${row.amount_cents >= 0 ? "up" : "down"}`}>
                      {formatSigned(row.amount_cents)}
                    </td>
                    <td className="num">{formatMoney(row.balance_after_cents)}</td>
                    <td>{formatDate(row.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </main>
  );
}
