const API_BASE = import.meta.env.VITE_API_URL || "";

async function request(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}/api${path}`, {
    ...options,
    headers,
    credentials: "include",
  });
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const error = new Error(data.error || "The request could not be completed.");
    error.status = response.status;
    throw error;
  }

  return data;
}

function post(path, body) {
  return request(path, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getCurrentUser() {
  return request("/auth/me");
}

export function updateAccountProfile(profile) {
  return post("/auth/profile", profile);
}

export function loginAccount(credentials) {
  return post("/auth/login", credentials);
}

export function signupAccount(account) {
  return post("/auth/signup", account);
}

export function logoutAccount() {
  return post("/auth/logout", {});
}

export function reloadPlayMoney(amountCents) {
  return post("/player/cash-reload", { amount_cents: amountCents });
}

export function getBlackjackRound() {
  return request("/blackjack/active");
}

export function startBlackjackRound(betCents) {
  return post("/blackjack/start", { bet_cents: betCents });
}

export function actOnBlackjackRound(roundId, action) {
  return post("/blackjack/action", { round_id: roundId, action });
}

export function getBlackjackPokerRound() {
  return request("/blackjack-poker/active");
}

export function startBlackjackPokerRound(betCents) {
  return post("/blackjack-poker/start", { bet_cents: betCents });
}

export function actOnBlackjackPokerRound(roundId, action) {
  return post("/blackjack-poker/action", { round_id: roundId, action });
}

export function getPokerTable() {
  return request("/poker/state");
}

export function getPokerLobbies() {
  return request("/poker/lobbies");
}

export function startPokerTable(buyInCents, numBots) {
  return post("/poker/start", {
    buy_in_cents: buyInCents,
    num_bots: numBots,
  });
}

export function createHumanPokerTable(buyInCents, maxPlayers) {
  return post("/poker/human/create", {
    buy_in_cents: buyInCents,
    max_players: maxPlayers,
  });
}

export function joinHumanPokerTable(roomCode) {
  return post("/poker/human/join", {
    room_code: roomCode,
  });
}

export function sendPokerChatMessage(message) {
  return post("/poker/chat", { message });
}

export function actOnPokerTable(action, amountCents = 0) {
  return post("/poker/action", {
    action,
    amount_cents: amountCents,
  });
}

export function startNextPokerHand() {
  return post("/poker/next-hand", {});
}

export function cashOutPokerTable() {
  return post("/poker/cashout", {});
}

// ---- Admin ----
export function getAdminStats() {
  return request("/admin/stats");
}

export function getAdminUsers(search = "") {
  return request(`/admin/users${search ? `?search=${encodeURIComponent(search)}` : ""}`);
}

export function updateUser(userId, changes) {
  return request(`/admin/users/${userId}`, { method: "PATCH", body: JSON.stringify(changes) });
}

export function adjustBalance(userId, amountCents, note = "") {
  return post(`/admin/users/${userId}/balance`, { amount_cents: amountCents, note });
}

export function deleteUser(userId) {
  return request(`/admin/users/${userId}`, { method: "DELETE" });
}

export function getAdminRounds() {
  return request("/admin/rounds?limit=100");
}

export function getAdminPokerTables() {
  return request("/admin/poker-tables");
}

export function getAdminTransactions() {
  return request("/admin/transactions?limit=100");
}
