import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, within, waitFor, fireEvent, act } from '@testing-library/react';
import { StatusBadge, DataBanner } from '../components/StatusBadge';
import QuoteTable from '../components/QuoteTable';
import ThemeProviderWrapper from '../ThemeProviderWrapper';
import WatchlistProvider from '../hooks/WatchlistProvider';
import { useWatchlists, loadWatchlists } from '../hooks/useWatchlists';
import App from '../App';
import { _resetApiCache } from '../api/client';
import { createChart } from 'lightweight-charts';
import PriceChart from '../components/PriceChart';

const wrap = (ui) => render(<ThemeProviderWrapper><WatchlistProvider>{ui}</WatchlistProvider></ThemeProviderWrapper>);
const q = (o) => ({ symbol: 'AAPL', name: 'Apple', asset_class: 'equity', price: 230, change: 1, change_pct: 0.5, status: 'LIVE', source: 'Finnhub', ...o });

describe('status components', () => {
  it('badge states the status in words, not colour alone', () => {
    for (const s of ['LIVE', 'DELAYED', 'CACHED', 'SIMULATED', 'UNAVAILABLE']) { const { unmount } = wrap(<StatusBadge status={s} />); expect(screen.getByRole('status')).toHaveTextContent(s); unmount(); }
  });
  it('banner is silent for live/delayed and loud for everything else', () => {
    const { rerender } = wrap(<DataBanner env={{ status: 'LIVE' }} />); expect(screen.queryByRole('alert')).toBeNull();
    rerender(<ThemeProviderWrapper><DataBanner env={{ status: 'DELAYED' }} /></ThemeProviderWrapper>); expect(screen.queryByRole('alert')).toBeNull();
    rerender(<ThemeProviderWrapper><DataBanner env={{ status: 'SIMULATED', reason: 'SIMULATED DATA – NOT LIVE. Finnhub: API key not configured' }} /></ThemeProviderWrapper>);
    expect(screen.getByRole('alert')).toHaveTextContent('SIMULATED DATA – NOT LIVE'); expect(screen.getByRole('alert')).toHaveTextContent('API key not configured');
    rerender(<ThemeProviderWrapper><DataBanner env={{ status: 'CACHED', reason: 'Providers failing now' }} /></ThemeProviderWrapper>); expect(screen.getByRole('alert')).toHaveTextContent('NOT CURRENT');
    rerender(<ThemeProviderWrapper><DataBanner env={{ status: 'MIXED', counts: { LIVE: 3, SIMULATED: 1 } }} /></ThemeProviderWrapper>); expect(screen.getByRole('alert')).toHaveTextContent('3 live, 1 simulated');
    rerender(<ThemeProviderWrapper><DataBanner env={{ status: 'SIMULATED', offline: true, reason: 'x' }} /></ThemeProviderWrapper>); expect(screen.getByRole('alert')).toHaveTextContent('Backend unreachable');
  });
});

describe('QuoteTable', () => {
  it('tags non-live values in text and sorts on header click', () => {
    wrap(<QuoteTable quotes={[q({ symbol: 'AAA', change_pct: 1 }), q({ symbol: 'BBB', change_pct: 3, status: 'SIMULATED' }), q({ symbol: 'CCC', price: null, change_pct: null, status: 'UNAVAILABLE' })]} cols={['last', 'pct']} />);
    const row = (s) => screen.getByText(s).closest('tr');
    expect(within(row('BBB')).getByText('SIM')).toBeInTheDocument(); expect(within(row('CCC')).getByText('N/A')).toBeInTheDocument(); expect(within(row('AAA')).queryByText('SIM')).toBeNull();
    expect(within(row('CCC')).getAllByText('—').length).toBeGreaterThan(0);
    fireEvent.click(screen.getByText(/Chg %/)); const order = () => screen.getAllByRole('row').slice(1).map((r) => r.querySelector('.sym').textContent);
    expect(order()).toEqual(['BBB', 'AAA', 'CCC']); // numeric columns sort high→low first; missing values always last
    fireEvent.click(screen.getByText(/Chg %/)); expect(order()).toEqual(['AAA', 'BBB', 'CCC']);
  });
  it('rows navigate to the symbol page', () => {
    wrap(<QuoteTable quotes={[q({ symbol: '^GSPC' })]} cols={['last']} />); fireEvent.click(screen.getByText('^GSPC')); expect(window.location.hash).toBe('#/symbol/%5EGSPC');
  });
});

describe('watchlists', () => {
  function Probe() { const w = useWatchlists(); return (<div><span data-testid="s">{w.symbols.join(',')}</span><button onClick={() => w.add('tsla')}>add</button><button onClick={() => w.add('bad;sym')}>bad</button><button onClick={() => w.remove('AAPL')}>rm</button></div>); }
  it('adds (normalised), rejects junk, removes, persists, and shares state across components', () => {
    wrap(<><Probe /><Probe /></>); const [a, b] = screen.getAllByTestId('s'); expect(a.textContent).toContain('AAPL');
    fireEvent.click(screen.getAllByText('add')[0]); expect(b.textContent).toContain('TSLA'); // second consumer sees it
    fireEvent.click(screen.getAllByText('bad')[0]); expect(a.textContent).not.toContain('BAD'); fireEvent.click(screen.getAllByText('rm')[0]); expect(a.textContent).not.toContain('AAPL');
    expect(JSON.parse(localStorage.getItem('fmi.watchlists.v1')).lists.main.symbols).toContain('TSLA');
  });
  it('sanitises corrupt / malicious storage', () => {
    localStorage.setItem('fmi.watchlists.v1', JSON.stringify({ active: 'x', lists: { x: { name: '<img src=x onerror=alert(1)>', symbols: ['AAPL', '<script>', 5, 'a'.repeat(40)] } } }));
    expect(loadWatchlists().lists.x.symbols).toEqual(['AAPL']); localStorage.setItem('fmi.watchlists.v1', '{not json'); expect(Object.keys(loadWatchlists().lists)).toEqual(['main']);
  });
});

// ---------------------------------------------------------------------------------------------------------------- whole app
function mountApp(hash = '') { window.location.hash = hash; return render(<ThemeProviderWrapper><App /></ThemeProviderWrapper>); }

describe('whole app with the backend DOWN', () => {
  beforeEach(() => { _resetApiCache(); vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch'))); });
  it('dashboard stays usable, shows data and labels all of it SIMULATED – NOT LIVE', async () => {
    mountApp('#/dashboard');
    await waitFor(() => expect(screen.getAllByText('SIMULATED').length).toBeGreaterThan(8), { timeout: 8000 });
    expect(screen.getAllByText(/SIMULATED DATA – NOT LIVE/).length).toBeGreaterThan(3);
    expect(screen.queryByText('LIVE')).toBeNull(); // nothing may claim LIVE
    expect(screen.getByText('API OFFLINE · SIMULATED')).toBeInTheDocument();
    expect(await screen.findByText('Global indices')).toBeInTheDocument(); expect(screen.getAllByText('S&P 500').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Market movers').length).toBeGreaterThan(0); expect(screen.getAllByText('Watchlist').length).toBeGreaterThan(0);
  }, 15000);
  it.each(['#/markets/crypto', '#/markets/forex', '#/symbol/AAPL', '#/symbol/%5EGSPC', '#/symbol/ZZZZ', '#/news', '#/watchlist', '#/system', '#/calendar', '#/nonsense'])('route %s renders without crashing', async (h) => {
    mountApp(h);
    await waitFor(() => expect(document.querySelector('.main')).toBeTruthy());
    await act(async () => { await new Promise((r) => setTimeout(r, 300)); });
    expect(screen.queryByText(/panel failed to render/)).toBeNull();
  }, 15000);
  it('calendar page: week cards, categories, filters all work offline', async () => {
    mountApp('#/calendar');
    expect(await screen.findByText('Financial Trading Calendar')).toBeInTheDocument();
    expect(await screen.findByText(/Economic Data —/, {}, { timeout: 8000 })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Earnings' })); expect(await screen.findByText(/Earnings Data —/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Earnings' })); expect(screen.getByText('Select a category to view events')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Dividends' })); expect(await screen.findByText(/Dividends Data —/)).toBeInTheDocument();
  }, 15000);
  it('system page admits the backend is unreachable instead of faking provider health', async () => {
    mountApp('#/system'); expect(await screen.findByText('BACKEND UNREACHABLE', {}, { timeout: 8000 })).toBeInTheDocument();
  }, 15000);
  it('theme toggle switches data-theme and persists', async () => {
    mountApp('#/dashboard'); expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
    fireEvent.click(screen.getByLabelText('Toggle theme')); expect(document.documentElement.getAttribute('data-theme')).toBe('light'); expect(localStorage.getItem('themeMode')).toBe('light');
  });
});

describe('whole app with a healthy backend', () => {
  const now = new Date().toISOString();
  const quote = (symbol, o = {}) => ({ symbol, name: symbol, asset_class: 'equity', price: 100, change: 1, change_pct: 1, status: 'LIVE', source: 'Finnhub', as_of: now, fetched_at: now, reason: null, decimals: 2, ...o });
  beforeEach(() => {
    _resetApiCache();
    vi.stubGlobal('fetch', vi.fn(async (url) => {
      const u = new URL(url, 'http://x'); const json = (b) => ({ ok: true, status: 200, json: async () => b });
      if (u.pathname === '/api/quotes') return json({ status: 'LIVE', source: 'Finnhub', fetched_at: now, as_of: now, reason: null, data: u.searchParams.get('symbols').split(',').map((s) => quote(s)) });
      if (u.pathname.startsWith('/api/markets/')) return json({ status: 'LIVE', source: 'Finnhub', fetched_at: now, as_of: now, reason: null, data: ['^GSPC', 'EURUSD=X'].map((s) => quote(s)) });
      if (u.pathname === '/api/health') return json({ status: 'ok', version: '2.0.0', providers: [{ id: 'finnhub', name: 'Finnhub', needs_key: true, key_configured: true, used_for: 'x', budget_per_min: 50, used_last_min: 1, endpoints: {} }], database: { backend: 'sqlite' }, cache: {} });
      return { ok: false, status: 503, json: async () => ({}) };
    }));
  });
  it('shows LIVE where the backend says LIVE, with no false SIMULATED banner or offline chip', async () => {
    mountApp('#/markets/indices');
    await waitFor(() => expect(screen.getAllByText('LIVE').length).toBeGreaterThan(0), { timeout: 8000 });
    expect(screen.queryByText(/SIMULATED DATA – NOT LIVE/)).toBeNull(); expect(screen.queryByText('API OFFLINE · SIMULATED')).toBeNull();
    expect((await screen.findAllByText('^GSPC')).length).toBeGreaterThan(0);
  }, 15000);
});

describe('PriceChart regression: chart is created even though the Panel shows a skeleton first', () => {
  beforeEach(() => { _resetApiCache(); vi.mocked(createChart).mockClear(); });
  it('creates the chart and pushes candles after the data arrives (offline-simulated data here)', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    wrap(<PriceChart symbol="AAPL" />);
    await waitFor(() => expect(createChart).toHaveBeenCalledTimes(1), { timeout: 5000 });
    const chart = vi.mocked(createChart).mock.results[0].value;
    await waitFor(() => expect(chart.addSeries).toHaveBeenCalled(), { timeout: 5000 });
    const first = chart.addSeries.mock.results[0].value;
    await waitFor(() => expect(first.setData).toHaveBeenCalled());
    expect(first.setData.mock.calls[0][0].length).toBeGreaterThan(10);
    expect(screen.getByText(/SIMULATED/, { selector: '.watermark' })).toBeInTheDocument();
  });
  it('rebuilds series (not the chart) when switching chart type, and removes the chart on unmount', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('x')));
    const { unmount } = wrap(<PriceChart symbol="MSFT" />);
    await waitFor(() => expect(createChart).toHaveBeenCalled(), { timeout: 5000 });
    const chart = vi.mocked(createChart).mock.results[0].value;
    await waitFor(() => expect(chart.addSeries).toHaveBeenCalled());
    const n = chart.addSeries.mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Line' }));
    await waitFor(() => expect(chart.addSeries.mock.calls.length).toBeGreaterThan(n));
    expect(createChart).toHaveBeenCalledTimes(1);
    unmount(); expect(chart.remove).toHaveBeenCalled();
  });
});
