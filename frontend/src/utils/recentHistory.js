const STORAGE_KEY = 'pl-recent-history-v1';
const MAX_ITEMS = 6;

export function getRecentHistory() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

/**
 * Push a visited entity to the front of recent history.
 * item: { type: 'team' | 'player' | 'match', id: string|number, label: string, subtitle?: string, competition?: string }
 */
export function pushRecentHistory(item) {
  if (!item || !item.type || item.id == null || !item.label) return;
  const key = `${item.type}:${item.id}`;
  const current = getRecentHistory();
  const filtered = current.filter((entry) => `${entry.type}:${entry.id}` !== key);
  const next = [{ ...item, id: String(item.id), visitedAt: Date.now() }, ...filtered].slice(0, MAX_ITEMS);
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {}
}

export function clearRecentHistory() {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {}
}
