import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { GROUPS, SYMBOL_RE } from '../utils/catalog';

const KEY = 'fmi.watchlists.v1';
const DEFAULT = { active: 'main', lists: { main: { name: 'My Watchlist', symbols: GROUPS.default_watchlist } } };

export function loadWatchlists() {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY));
    if (raw && raw.lists && raw.lists[raw.active]) {
      // sanitise: never trust stored data
      const lists = {};
      for (const [id, l] of Object.entries(raw.lists)) lists[String(id).slice(0, 40)] = { name: String(l.name || 'List').slice(0, 40), symbols: (l.symbols || []).filter((s) => typeof s === 'string' && SYMBOL_RE.test(s)).slice(0, 60) };
      return { active: lists[raw.active] ? raw.active : Object.keys(lists)[0], lists };
    }
  } catch { /* storage unavailable or corrupt */ }
  return structuredClone(DEFAULT);
}

export const WatchlistContext = createContext(null);
export const useWatchlists = () => useContext(WatchlistContext);

/** State logic; instantiated exactly once by <WatchlistProvider/> so every component shares it. */
export function useWatchlistState() {
  const [state, setState] = useState(loadWatchlists);
  useEffect(() => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch { /* private mode */ } }, [state]);
  useEffect(() => { // keep several tabs / components in sync
    const on = (e) => { if (e.key === KEY) setState(loadWatchlists()); };
    window.addEventListener('storage', on); return () => window.removeEventListener('storage', on);
  }, []);
  const active = state.lists[state.active];
  const add = useCallback((sym) => { const s = String(sym).trim().toUpperCase(); if (!SYMBOL_RE.test(s)) return false;
    setState((st) => { const l = st.lists[st.active]; if (l.symbols.includes(s) || l.symbols.length >= 60) return st; return { ...st, lists: { ...st.lists, [st.active]: { ...l, symbols: [...l.symbols, s] } } }; }); return true; }, []);
  const remove = useCallback((sym) => setState((st) => { const l = st.lists[st.active]; return { ...st, lists: { ...st.lists, [st.active]: { ...l, symbols: l.symbols.filter((x) => x !== sym) } } }; }), []);
  const toggle = useCallback((sym) => setState((st) => { const l = st.lists[st.active]; const has = l.symbols.includes(sym);
    return { ...st, lists: { ...st.lists, [st.active]: { ...l, symbols: has ? l.symbols.filter((x) => x !== sym) : [...l.symbols, sym].slice(0, 60) } } }; }), []);
  const create = useCallback((name) => setState((st) => { const id = `l${Date.now().toString(36)}`; return { active: id, lists: { ...st.lists, [id]: { name: String(name || 'New list').slice(0, 40), symbols: [] } } }; }), []);
  const rename = useCallback((name) => setState((st) => ({ ...st, lists: { ...st.lists, [st.active]: { ...st.lists[st.active], name: String(name).slice(0, 40) || 'List' } } })), []);
  const del = useCallback(() => setState((st) => { const ids = Object.keys(st.lists); if (ids.length <= 1) return st; const { [st.active]: _gone, ...rest } = st.lists; return { active: Object.keys(rest)[0], lists: rest }; }), []);
  const select = useCallback((id) => setState((st) => (st.lists[id] ? { ...st, active: id } : st)), []);
  return { state, active, symbols: active.symbols, add, remove, toggle, create, rename, del, select, has: (s) => active.symbols.includes(s) };
}
