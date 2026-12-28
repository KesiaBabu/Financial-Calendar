// Client-side SIMULATION used ONLY when the backend API itself cannot be reached.
// Output mimics the real API envelope and is always labelled SIMULATED – NOT LIVE.
import catalog from '../data/catalog.json';
import { BY_SYMBOL, GROUPS, searchLocal } from '../utils/catalog';

const RANGE_SPEC = { '1D': [300, 78], '5D': [900, 130], '1M': [86400, 22], '3M': [86400, 64], '6M': [86400, 126],
  YTD: [86400, 240], '1Y': [86400, 252], '5Y': [7 * 86400, 260], MAX: [30 * 86400, 100] };

function hash(str) { let h = 1779033703 ^ str.length; for (let i = 0; i < str.length; i++) { h = Math.imul(h ^ str.charCodeAt(i), 3432918353); h = (h << 13) | (h >>> 19); } return () => { h = Math.imul(h ^ (h >>> 16), 2246822507); h = Math.imul(h ^ (h >>> 13), 3266489909); return (h ^= h >>> 16) >>> 0; }; }
function rng(seed) { let a = hash(String(seed))(); return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const gauss = (r) => { let u = 0; let v = 0; while (!u) u = r(); while (!v) v = r(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); };
const iso = (ms) => new Date(ms).toISOString();

export const envelope = (data, why, extra = {}) => ({
  status: 'SIMULATED', source: 'Browser simulation (backend unreachable)', as_of: null, fetched_at: iso(Date.now()),
  reason: `SIMULATED DATA – NOT LIVE. Backend API unreachable (${why}). Start the backend or check VITE_API_URL.`, offline: true, data, ...extra,
});

function simQuote(sym, why, now = Date.now()) {
  const it = BY_SYMBOL[sym];
  const base = {
    symbol: sym, name: it?.name || sym, asset_class: it?.cls || 'equity', region: it?.region || 'US', fetched_at: iso(now), as_of: null,
    market_state: null, market_hours: '', unit: it?.unit,
  };
  if (!it) return { ...base, price: null, change: null, change_pct: null, status: 'UNAVAILABLE', source: null, age_seconds: null, decimals: 2,
    reason: `Live data unavailable — backend unreachable (${why}) and no simulation reference exists for this symbol.` };
  const day = Math.floor(now / 86400000);
  const prev = it.base * (1 + gauss(rng(`${sym}|${day - 1}`)) * it.vol / 100);
  const target = prev * (1 + gauss(rng(`${sym}|${day}`)) * it.vol / 100);
  const wave = Math.sin(now / 60000 / (7 + (hash(sym)() % 9))) * it.vol / 100 * 0.15;
  const price = target * (1 + wave);
  const r = rng(`${sym}|${Math.floor(now / 30000)}`);
  return { ...base, price, change: price - prev, change_pct: ((price - prev) / prev) * 100, open: prev, high: Math.max(price, prev) * 1.004, low: Math.min(price, prev) * 0.996,
    prev_close: prev, volume: it.cls === 'forex' ? null : Math.round(2e7 * (0.5 + r())), market_cap: (it.mcap_b || 0) * 1e9 || null,
    spark: Array.from({ length: 40 }, (_, i) => prev + (price - prev) * (i / 39) + gauss(rng(`${sym}|s${i}|${day}`)) * it.base * it.vol / 100 * 0.05),
    status: 'SIMULATED', source: 'Browser simulation', age_seconds: 0, decimals: it.cls === 'forex' && it.base < 50 ? 4 : it.base < 1 ? 4 : 2,
    reason: `SIMULATED DATA – NOT LIVE. Backend API unreachable (${why}).` };
}
const quotesEnv = (qs, why) => ({ ...envelope(qs, why), status: qs.every((q) => q.status === 'SIMULATED') ? 'SIMULATED' : 'MIXED',
  counts: qs.reduce((a, q) => ({ ...a, [q.status]: (a[q.status] || 0) + 1 }), {}) });

function simHistory(sym, rangeKey, why, now = Date.now()) {
  const it = BY_SYMBOL[sym]; const [step, n] = RANGE_SPEC[rangeKey] || RANGE_SPEC['1M'];
  if (!it) return { ...envelope({ symbol: sym, range: rangeKey, candles: [], has_volume: false }, why), status: 'UNAVAILABLE', reason: `Live data unavailable — backend unreachable (${why}).` };
  let p = simQuote(sym, why, now).price; const bars = [];
  const t0 = Math.floor(now / 1000 / step) * step;
  for (let i = 0; i < n; i++) {
    const t = t0 - i * step; const r = rng(`${sym}|${rangeKey}|${t}`);
    const ret = gauss(r) * (it.vol / 100) * Math.sqrt(step / 86400 < 1 ? step / 86400 : 1) * (step < 86400 ? 0.9 : 1);
    const o = p / (1 + ret); const hi = Math.max(o, p) * (1 + Math.abs(gauss(r)) * 0.002); const lo = Math.min(o, p) * (1 - Math.abs(gauss(r)) * 0.002);
    bars.push({ t, o, h: hi, l: lo, c: p, v: Math.round(1e6 * (0.4 + r())) }); p = o;
  }
  return envelope({ symbol: sym, name: it.name, range: rangeKey, candles: bars.reverse(), has_volume: it.cls !== 'forex' }, why);
}

const NEWS = ['Treasury yields edge lower as traders await inflation data', 'Dollar steadies against major peers in quiet trade', 'Oil prices drift as market weighs supply outlook',
  'Global equities mixed as central bank speakers take the stage', 'Gold holds near highs on safe-haven demand', 'Bitcoin consolidates as ETF flows slow',
  'Asian shares track Wall Street cues', 'European stocks open flat; banks lead', 'Fed officials signal data-dependent path for rates', 'China data in focus for commodity demand outlook'];
function simNews(sym, why, now = Date.now()) {
  const items = (sym ? NEWS.slice(0, 6).map((h) => `${sym}: ${h.toLowerCase()}`) : NEWS).map((h, i) => ({ id: `sim-${i}`, headline: h, summary: 'Placeholder text – live news is unavailable.',
    url: null, source: 'SIMULATED', ts: now / 1000 - i * 1800, ts_iso: iso(now - i * 1800000), related: sym || '', category: 'general' }));
  return envelope(items, why);
}

function simDay(dayISO, why) {
  const d = new Date(`${dayISO}T12:00:00Z`); if ([0, 6].includes(d.getUTCDay())) return [];
  const r = rng(`ev|${dayISO}`); const rows = []; const reason = `SIMULATED DATA – NOT LIVE. Backend API unreachable (${why}).`;
  const stamp = (x) => ({ id: null, datetime: null, currency: null, impact: null, actual: null, forecast: null, prior: null, symbol: null, estimate_eps: null, actual_eps: null,
    surprise: null, market_cap: null, dividend_amount: null, dividend_yield: null, revenue_estimate: null, revenue_actual: null, hour: null, day: dayISO,
    status: 'SIMULATED', source: 'Browser simulation', as_of: null, reason, ...x });
  [['Core CPI m/m', 'USD', 'High', '0.3%'], ['ISM Manufacturing PMI', 'USD', 'High', '49.0'], ['Initial Jobless Claims', 'USD', 'Medium', '225K'], ['CPI Flash Estimate y/y', 'EUR', 'High', '2.1%'],
    ['GDP m/m', 'GBP', 'Medium', '0.1%'], ['Employment Change', 'CAD', 'High', '20K'], ['Tokyo Core CPI y/y', 'JPY', 'Low', '2.4%']].filter(() => r() > 0.35).forEach(([event, currency, impact, f]) =>
    rows.push(stamp({ category: 'Economic', time: `${String(6 + Math.floor(r() * 13)).padStart(2, '0')}:${r() > 0.5 ? '30' : '00'}`, country: currency, flag: '🌐', event, currency, impact, forecast: f, prior: f })));
  const stocks = catalog.items.filter((i) => i.cls === 'equity'); const pick = [...stocks].sort(() => r() - 0.5).slice(0, 5);
  pick.forEach((s) => { const est = s.base / s.pe / 4;
    rows.push(stamp({ category: 'Earnings', time: r() > 0.5 ? 'Pre-market' : 'After close', hour: 'bmo', country: 'United States', flag: '🇺🇸', event: s.name, symbol: s.symbol, estimate_eps: est.toFixed(2), market_cap: `${s.mcap_b}B USD` }));
    rows.push(stamp({ category: 'Revenue', time: '—', country: 'United States', flag: '🇺🇸', event: s.name, symbol: s.symbol, revenue_estimate: `$${(s.mcap_b / 24).toFixed(2)}B` })); });
  pick.slice(0, 2).forEach((s) => rows.push(stamp({ category: 'Dividends', time: '—', country: 'United States', flag: '🇺🇸', event: s.name, symbol: s.symbol, dividend_amount: `${(s.base * s.dy / 400).toFixed(2)} USD`, dividend_yield: `${s.dy}%` })));
  return rows;
}
const daysBetween = (a, b) => { const out = []; const d = new Date(`${a}T00:00:00Z`); const e = new Date(`${b}T00:00:00Z`); while (d <= e && out.length < 32) { out.push(d.toISOString().slice(0, 10)); d.setUTCDate(d.getUTCDate() + 1); } return out; };
const CATS = ['Economic', 'Earnings', 'Dividends', 'Revenue'];
function eventsFor(a, b, why, cats) {
  const days = daysBetween(a, b); const rows = days.flatMap((d) => simDay(d, why)).filter((r) => !cats || cats.includes(r.category));
  const meta = Object.fromEntries((cats || CATS).map((c) => [c, { status: 'SIMULATED', source: 'Browser simulation', reason: `SIMULATED DATA – NOT LIVE. Backend API unreachable (${why}).`, day_status: Object.fromEntries(days.map((d) => [d, 'SIMULATED'])) }]));
  return { rows, meta, tz: 'UTC' };
}
const COLS = {
  Economic: [['Time', 'Country', 'Event', 'Impact', 'Actual', 'Forecast', 'Prior'], (r) => ({ time: r.time, flag: r.flag, country: r.country, event: r.event, impact: r.impact, actual: r.actual, forecast: r.forecast, prior: r.prior })],
  Earnings: [['Time', 'Symbol', 'Company', 'Estimate EPS', 'Actual EPS', 'Surprise', 'Market Cap'], (r) => ({ time: r.time, symbol: r.symbol, company: r.event, estimate_eps: r.estimate_eps, actual_eps: r.actual_eps, surprise: r.surprise, market_cap: r.market_cap })],
  Dividends: [['Time', 'Company', 'Amount', 'Yield'], (r) => ({ time: r.time, company: r.event, dividend_amount: r.dividend_amount, dividend_yield: r.dividend_yield, symbol: r.symbol })],
  Revenue: [['Time', 'Company', 'Estimate Revenue', 'Actual Revenue'], (r) => ({ time: r.time, company: r.event, revenue_estimate: r.revenue_estimate, revenue_actual: r.revenue_actual, symbol: r.symbol })],
};

function localState(region, now = new Date()) {
  const cfg = catalog.hours[region]; if (!cfg) return { state: 'UNKNOWN', label: '' };
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: cfg[0], weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false }).formatToParts(now).map((p) => [p.type, p.value]));
  const mins = (parseInt(parts.hour, 10) % 24) * 60 + parseInt(parts.minute, 10); const [oh, om] = cfg[1].split(':').map(Number); const [ch, cm] = cfg[2].split(':').map(Number);
  const open = !['Sat', 'Sun'].includes(parts.weekday) && mins >= oh * 60 + om && mins < ch * 60 + cm;
  return { state: open ? 'OPEN' : 'CLOSED', label: `${cfg[1]}-${cfg[2]}` };
}

export function offlineResponse(path, why = 'network error') {
  const u = new URL(path, 'http://x'); const p = u.pathname; const q = u.searchParams;
  if (p === '/api/health') return { offline: true, status: 'unreachable', version: null, server_time: iso(Date.now()), database: { backend: 'unknown', note: `Backend unreachable (${why})` }, cache: {}, providers: [] };
  if (p === '/api/quotes') return quotesEnv((q.get('symbols') || '').split(',').filter(Boolean).slice(0, 40).map((s) => simQuote(s.toUpperCase(), why)), why);
  let m = p.match(/^\/api\/markets\/(\w+)$/); if (m && GROUPS[m[1]]) return quotesEnv(GROUPS[m[1]].map((s) => simQuote(s, why)), why);
  if (p === '/api/history') return simHistory((q.get('symbol') || '').toUpperCase(), q.get('range') || '1M', why);
  if (p === '/api/movers') {
    const qs = GROUPS.movers.map((s) => simQuote(s, why)).sort((a, b) => b.change_pct - a.change_pct); const lim = Number(q.get('limit') || 8);
    return { ...quotesEnv(qs, why), data: { gainers: qs.slice(0, lim), losers: qs.slice(-lim).reverse(), active: [...qs].sort((a, b) => b.volume * b.price - a.volume * a.price).slice(0, lim), active_available: true,
      heatmap: qs.map((x) => ({ symbol: x.symbol, name: x.name, change_pct: x.change_pct, price: x.price, status: x.status, sector: BY_SYMBOL[x.symbol]?.sector, weight: BY_SYMBOL[x.symbol]?.mcap_b || 100 })),
      universe: 'Tracked universe: 24 large-cap US stocks (not the full market)' } };
  }
  if (p === '/api/news') return simNews(q.get('symbol'), why);
  m = p.match(/^\/api\/fundamentals\/([^/]+)$/);
  if (m) {
    const s = decodeURIComponent(m[1]).toUpperCase(); const it = BY_SYMBOL[s]; const reason = `SIMULATED DATA – NOT LIVE. Backend API unreachable (${why}).`;
    if (!it || !['equity', 'etf'].includes(it.cls)) return { ...envelope({ symbol: s, applicable: false, sections: {} }, why), status: 'UNAVAILABLE', reason: 'Company fundamentals apply to stocks/ETFs only (or backend unreachable).' };
    const sec = { status: 'SIMULATED', source: 'Browser simulation', as_of: null, reason };
    return envelope({ symbol: s, name: it.name, applicable: true, sections: { profile: sec, metrics: sec, recommendations: sec, earnings: sec },
      profile: { name: it.name, ticker: s, exchange: it.region, industry: it.sector || '—', country: 'US', currency: 'USD', market_cap: (it.mcap_b || 0) * 1e9 },
      metrics: { pe: it.pe || null, eps: it.pe ? it.base / it.pe : null, beta: 1.1, dividend_yield: it.dy, w52_high: it.base * 1.18, w52_low: it.base * 0.74 },
      recommendations: [{ period: 'simulated', strong_buy: 10, buy: 15, hold: 8, sell: 1, strong_sell: 0 }], earnings: [] }, why);
  }
  if (p === '/api/events') { const r = eventsFor(q.get('start'), q.get('end'), why, q.get('categories')?.split(',').filter(Boolean)); return { ...r, fetched_at: iso(Date.now()), offline: true }; }
  if (p === '/events') {
    const day = q.get('day') || new Date().toISOString().slice(0, 10); const cat = q.get('category'); const r = eventsFor(day, day, why, cat ? [cat] : null);
    if (!cat) return { columns: [], data: r.rows, meta: r.meta, offline: true };
    const [columns, shape] = COLS[cat] || [[], () => ({})];
    return { columns, data: r.rows.map((x) => ({ ...shape(x), status: x.status, source: x.source, reason: x.reason })), meta: r.meta, offline: true };
  }
  if (p === '/summary') {
    const ws = q.get('week_start') || new Date().toISOString().slice(0, 10); const end = new Date(`${ws}T00:00:00Z`); end.setUTCDate(end.getUTCDate() + 6);
    const days = daysBetween(ws, end.toISOString().slice(0, 10)); const r = eventsFor(ws, end.toISOString().slice(0, 10), why);
    return { week_start: ws, week_end: end.toISOString().slice(0, 10), offline: true, meta: r.meta,
      days: days.map((d) => ({ iso: d, label: d, counts: r.rows.filter((x) => x.day === d).reduce((a, x) => ({ ...a, [x.category]: (a[x.category] || 0) + 1 }), {}),
        status: Object.fromEntries(CATS.map((c) => [c, 'SIMULATED'])) })) };
  }
  if (p === '/api/macro') return envelope([['CPIAUCSL', 'CPI (index)', 322.1], ['UNRATE', 'Unemployment rate', 4.3], ['FEDFUNDS', 'Fed funds rate', 4.1], ['DGS10', '10-year Treasury yield', 4.2]]
    .map(([id, label, value]) => ({ id, label, value, prior: value, unit: '', status: 'SIMULATED', source: 'Browser simulation', reason: 'SIMULATED DATA – NOT LIVE.' })), why);
  if (p === '/api/market-status') return { as_of: iso(Date.now()), basis: 'Browser clock (holidays not modelled)', offline: true,
    markets: Object.entries(catalog.region_names).map(([region, name]) => ({ region, name, ...localState(region) })) };
  if (p === '/api/search') return { ...envelope(searchLocal(q.get('q') || '').map((x) => ({ ...x, source: 'catalog' })), why), status: 'LOCAL' };
  return null;
}
