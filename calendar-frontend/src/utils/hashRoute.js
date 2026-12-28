// Tiny hash router: #/dashboard  #/markets/crypto  #/symbol/AAPL  #/calendar ...
export function parseHash(h = window.location.hash) {
  const parts = h.replace(/^#\/?/, '').split('/').filter(Boolean).map((p) => { try { return decodeURIComponent(p); } catch { return p; } });
  return { page: parts[0] || 'dashboard', arg: parts[1] || null };
}
export const hrefFor = (page, arg) => `#/${page}${arg ? `/${encodeURIComponent(arg)}` : ''}`;
export const symbolHref = (s) => hrefFor('symbol', s);
