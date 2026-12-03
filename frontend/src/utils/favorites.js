import { useSyncExternalStore } from 'react';

const STORAGE_KEY = 'pl-favorites-v1';
const EMPTY = Object.freeze({ teams: [], players: [] });

let cachedRaw = null;
let cachedSnapshot = EMPTY;
const listeners = new Set();

function readFromStorage() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw === cachedRaw) return cachedSnapshot;
    cachedRaw = raw;
    if (!raw) {
      cachedSnapshot = EMPTY;
      return cachedSnapshot;
    }
    const parsed = JSON.parse(raw);
    const teams = Array.isArray(parsed?.teams) ? parsed.teams.map(String) : [];
    const players = Array.isArray(parsed?.players) ? parsed.players.map(String) : [];
    cachedSnapshot = Object.freeze({ teams, players });
    return cachedSnapshot;
  } catch {
    return EMPTY;
  }
}

function writeToStorage(next) {
  const payload = {
    teams: [...new Set((next.teams || []).map(String))],
    players: [...new Set((next.players || []).map(String))],
  };
  const raw = JSON.stringify(payload);
  cachedRaw = raw;
  cachedSnapshot = Object.freeze(payload);
  try {
    localStorage.setItem(STORAGE_KEY, raw);
  } catch {}
  listeners.forEach((fn) => fn());
}

function subscribe(listener) {
  listeners.add(listener);
  const onStorage = (e) => {
    if (e.key === STORAGE_KEY) listener();
  };
  window.addEventListener('storage', onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener('storage', onStorage);
  };
}

export function getFavorites() {
  return readFromStorage();
}

export function toggleFavoriteTeam(teamId) {
  if (teamId == null) return false;
  const sid = String(teamId);
  const current = readFromStorage();
  const exists = current.teams.includes(sid);
  const nextTeams = exists ? current.teams.filter((id) => id !== sid) : [...current.teams, sid];
  writeToStorage({ ...current, teams: nextTeams });
  return !exists;
}

export function toggleFavoritePlayer(playerId) {
  if (playerId == null) return false;
  const sid = String(playerId);
  const current = readFromStorage();
  const exists = current.players.includes(sid);
  const nextPlayers = exists ? current.players.filter((id) => id !== sid) : [...current.players, sid];
  writeToStorage({ ...current, players: nextPlayers });
  return !exists;
}

export function useFavorites() {
  const snapshot = useSyncExternalStore(subscribe, readFromStorage, () => EMPTY);
  return {
    teams: snapshot.teams,
    players: snapshot.players,
    isFavoriteTeam: (id) => id != null && snapshot.teams.includes(String(id)),
    isFavoritePlayer: (id) => id != null && snapshot.players.includes(String(id)),
    toggleFavoriteTeam,
    toggleFavoritePlayer,
  };
}
