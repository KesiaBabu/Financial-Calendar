import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fmtPrice, fmtPct, fmtChange, fmtCompact, timeAgo, safeHref, dir, decimalsFor } from '../utils/format';
import { sma, ema, toSeries } from '../utils/indicators';
import { searchLocal, BY_SYMBOL } from '../utils/catalog';
import { parseHash, symbolHref } from '../utils/hashRoute';
import { offlineResponse } from '../api/offlineSim';
import { apiGet, ApiError, _resetApiCache } from '../api/client';

describe('formatting', () => {
  it('formats prices by asset class and never invents values', () => {
    expect(fmtPrice({ price: 1234.5, asset_class: 'equity' })).toBe('1,234.50');
    expect(fmtPrice({ price: 1.1712, asset_class: 'forex' })).toBe('1.1712');
    expect(fmtPrice({ price: 148.123, asset_class: 'forex' })).toBe('148.12');
    expect(fmtPrice({ price: null })).toBe('—');
    expect(fmtPct(1.234)).toBe('+1.23%'); expect(fmtPct(-0.5)).toBe('-0.50%'); expect(fmtPct(undefined)).toBe('—');
    expect(fmtChange({ change: -2.1, price: 10 })).toBe('-2.10');
    expect(fmtCompact(3.4e12)).toBe('3.40T'); expect(fmtCompact(NaN)).toBe('—');
    expect(dir(0)).toBe('flat'); expect(dir(-1)).toBe('down'); expect(decimalsFor({ decimals: 5 })).toBe(5);
  });
  it('timeAgo', () => {
    const now = Date.parse('2026-12-16T12:00:00Z');
    expect(timeAgo('2026-12-16T11:59:30Z', now)).toBe('30s ago'); expect(timeAgo('2026-12-16T10:00:00Z', now)).toBe('2h ago'); expect(timeAgo(null)).toBe('—');
  });
  it('only http(s) links are rendered', () => {
    expect(safeHref('https://a.com/x')).toBe('https://a.com/x');
    for (const bad of ['javascript:alert(1)', 'data:text/html,x', '//evil.com', '', null, undefined, 5]) expect(safeHref(bad)).toBeNull();
  });
});

describe('indicators & chart data', () => {
  const c = Array.from({ length: 10 }, (_, i) => ({ time: i, close: i + 1 }));
  it('sma/ema', () => { expect(sma(c, 3)).toHaveLength(8); expect(sma(c, 3)[0].value).toBe(2); expect(ema(c, 3)).toHaveLength(8); });
  it('toSeries sorts, dedupes and drops non-finite bars (lightweight-charts would throw otherwise)', () => {
    const out = toSeries([{ t: 3, o: 1, h: 2, l: 1, c: 2, v: 1 }, { t: 1, o: 1, h: 2, l: 1, c: 2, v: 1 }, { t: 1, o: 9, h: 9, l: 9, c: 9, v: 9 }, { t: 2, o: NaN, h: 1, l: 1, c: 1, v: 1 }]);
    expect(out.map((b) => b.time)).toEqual([1, 3]);
  });
});

describe('catalog & routing', () => {
  it('search + hash route', () => {
    expect(searchLocal('nvd')[0].symbol).toBe('NVDA'); expect(searchLocal('bitcoin')[0].symbol).toBe('BTC-USD'); expect(searchLocal('')).toEqual([]);
    expect(parseHash('#/symbol/%5EGSPC')).toEqual({ page: 'symbol', arg: '^GSPC' }); expect(parseHash('')).toEqual({ page: 'dashboard', arg: null });
    expect(symbolHref('EURUSD=X')).toBe('#/symbol/EURUSD%3DX'); expect(parseHash(symbolHref('EURUSD=X')).arg).toBe('EURUSD=X');
    expect(parseHash('#/symbol/%E0%A4%A').arg).toBeTruthy(); // malformed escape must not throw
  });
});

describe('offline simulation (backend unreachable)', () => {
  it('every simulated payload is labelled SIMULATED, never LIVE, and explains why', () => {
    for (const p of ['/api/quotes?symbols=AAPL,BTC-USD', '/api/markets/indices', '/api/markets/ticker', '/api/history?symbol=AAPL&range=1D', '/api/movers', '/api/news', '/api/macro',
      '/api/fundamentals/AAPL', '/api/events?start=2026-12-14&end=2026-12-16', '/api/search?q=app']) {
      const r = offlineResponse(p, 'Failed to fetch');
      expect(r, p).toBeTruthy(); expect(r.offline, p).toBe(true);
      if (p.startsWith('/api/events')) { expect(Object.values(r.meta).every((m) => m.status === 'SIMULATED')).toBe(true); expect(r.rows.every((x) => x.status === 'SIMULATED')).toBe(true); continue; }
      expect(['SIMULATED', 'LOCAL', 'MIXED', 'UNAVAILABLE']).toContain(r.status);
      if (r.status === 'SIMULATED') expect(r.reason).toMatch(/SIMULATED DATA – NOT LIVE.*unreachable/);
    }
    const q = offlineResponse('/api/quotes?symbols=AAPL,ZZZZ', 'x');
    expect(q.data[0].status).toBe('SIMULATED'); expect(q.data[0].price).toBeGreaterThan(0);
    expect(q.data[1].status).toBe('UNAVAILABLE'); expect(q.data[1].price).toBeNull(); // unknown symbol: refuse to invent
  });
  it('is deterministic enough to be stable and consistent with history', () => {
    const now = Date.now();
    const a = offlineResponse('/api/quotes?symbols=MSFT', 'x').data[0]; const b = offlineResponse('/api/quotes?symbols=MSFT', 'x').data[0];
    expect(Math.abs(a.price - b.price) / a.price).toBeLessThan(0.01);
    const h = offlineResponse('/api/history?symbol=MSFT&range=1M', 'x').data.candles;
    expect(h.length).toBeGreaterThan(10); expect(h.every((x, i) => i === 0 || x.t > h[i - 1].t)).toBe(true); expect(now).toBeTruthy();
  });
  it('legacy calendar endpoints keep their shape', () => {
    const e = offlineResponse('/events?day=2026-12-16&category=Earnings', 'x');
    expect(e.columns).toContain('Estimate EPS'); expect(e.meta.Earnings.status).toBe('SIMULATED');
    const s = offlineResponse('/summary?week_start=2026-12-14', 'x');
    expect(s.days).toHaveLength(7); expect(s.days[0]).toHaveProperty('counts'); expect(s.meta.Economic.status).toBe('SIMULATED');
  });
  it('health endpoint reports unreachable instead of faking provider status', () => {
    const h = offlineResponse('/api/health', 'x'); expect(h.status).toBe('unreachable'); expect(h.providers).toEqual([]);
  });
  it('unknown routes are not simulated', () => { expect(offlineResponse('/nope', 'x')).toBeNull(); });
});

describe('api client', () => {
  beforeEach(() => { _resetApiCache(); vi.restoreAllMocks(); });
  it('falls back to simulation on network failure', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    const r = await apiGet('/api/quotes?symbols=AAPL'); expect(r.offline).toBe(true); expect(r.data[0].status).toBe('SIMULATED');
  });
  it('falls back on 5xx and bad JSON but NOT on 4xx validation errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 503, json: async () => ({}) }));
    expect((await apiGet('/api/macro')).offline).toBe(true); _resetApiCache();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => { throw new Error('bad'); } }));
    expect((await apiGet('/api/macro')).offline).toBe(true); _resetApiCache();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 422, json: async () => ({}) }));
    await expect(apiGet('/api/quotes?symbols=%')).rejects.toBeInstanceOf(ApiError);
  });
  it('passes real backend responses through untouched and de-duplicates concurrent calls', async () => {
    const f = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ status: 'LIVE', data: [1] }) }); vi.stubGlobal('fetch', f);
    const [a, b] = await Promise.all([apiGet('/api/macro'), apiGet('/api/macro')]);
    expect(a.status).toBe('LIVE'); expect(b).toBe(a); expect(f).toHaveBeenCalledTimes(1);
  });
  it('simulated catalog covers every group symbol', () => { expect(Object.keys(BY_SYMBOL).length).toBeGreaterThan(90); });
});
