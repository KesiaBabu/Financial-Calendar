import catalog from '../data/catalog.json';
export const ITEMS = catalog.items;
export const GROUPS = catalog.groups;
export const BY_SYMBOL = Object.fromEntries(ITEMS.map((i) => [i.symbol, i]));
export const SYMBOL_RE = /^[A-Za-z0-9.\-^=]{1,15}$/;
export const nameOf = (s) => BY_SYMBOL[s]?.name || s;
export function searchLocal(q, limit = 10) {
  const t = q.trim().toLowerCase(); if (!t) return [];
  return ITEMS.map((i) => {
    const s = i.symbol.toLowerCase(); const n = i.name.toLowerCase();
    const score = s === t ? 100 : s.startsWith(t) ? 80 : n.startsWith(t) ? 60 : s.includes(t) || n.includes(t) ? 40 : 0;
    return { score, symbol: i.symbol, name: i.name, type: i.cls };
  }).filter((x) => x.score).sort((a, b) => b.score - a.score).slice(0, limit);
}
