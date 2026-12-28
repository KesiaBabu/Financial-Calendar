export const isNum = (x) => typeof x === 'number' && Number.isFinite(x);

export function decimalsFor(q) {
  if (q?.decimals != null) return q.decimals;
  const p = q?.price;
  if (!isNum(p)) return 2;
  if (q?.asset_class === 'forex') return p > 50 ? 2 : 4;
  return p < 1 ? 4 : 2;
}
export const fmtNum = (x, d = 2) => (isNum(x) ? x.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }) : '—');
export const fmtPrice = (q) => (isNum(q?.price) ? fmtNum(q.price, decimalsFor(q)) : '—');
export const fmtChange = (q) => (isNum(q?.change) ? `${q.change > 0 ? '+' : ''}${fmtNum(q.change, decimalsFor(q))}` : '—');
export const fmtPct = (x) => (isNum(x) ? `${x > 0 ? '+' : ''}${x.toFixed(2)}%` : '—');
export const dir = (x) => (!isNum(x) || x === 0 ? 'flat' : x > 0 ? 'up' : 'down');

export function fmtCompact(x) {
  if (!isNum(x)) return '—';
  const a = Math.abs(x);
  for (const [d, s] of [[1e12, 'T'], [1e9, 'B'], [1e6, 'M'], [1e3, 'K']]) if (a >= d) return `${(x / d).toFixed(2)}${s}`;
  return x.toFixed(0);
}
export const fmtMoney = (x) => (isNum(x) ? `$${fmtCompact(x)}` : '—');

export function timeAgo(iso, now = Date.now()) {
  if (!iso) return '—';
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (Number.isNaN(s)) return '—';
  if (s < 90) return `${s}s ago`;
  if (s < 5400) return `${Math.round(s / 60)}m ago`;
  if (s < 172800) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}
export function fmtClock(iso, tz = 'local', opts = { hour: '2-digit', minute: '2-digit', second: '2-digit' }) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleTimeString([], { ...opts, ...(tz === 'UTC' ? { timeZone: 'UTC' } : {}) });
}
export const fmtDateTime = (iso, tz = 'local') => {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString([], { dateStyle: 'medium', timeStyle: 'medium', ...(tz === 'UTC' ? { timeZone: 'UTC' } : {}) }) + (tz === 'UTC' ? ' UTC' : '');
};
export const browserTz = () => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'; } catch { return 'UTC'; } };
export const toISODate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

// Only http(s) links are ever rendered as <a href>. Anything else (javascript:, data:) is dropped.
export const safeHref = (u) => (typeof u === 'string' && /^https?:\/\//i.test(u) ? u : null);

// The backend expects an IANA zone; 'local' means the browser's zone.
export const calendarTz = (tz) => (tz === 'UTC' ? 'UTC' : browserTz());
