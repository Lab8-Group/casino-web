const API_BASE = import.meta.env.VITE_API_URL || "";

export async function getPlayer() {
  const res = await fetch(`${API_BASE}/api/player`);
  return res.json();
}