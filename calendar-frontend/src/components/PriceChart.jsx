import React, { useContext, useEffect, useMemo, useRef, useState } from 'react';
import { createChart, CandlestickSeries, LineSeries, AreaSeries, HistogramSeries, CrosshairMode } from 'lightweight-charts';
import Panel from './Panel';
import { useApi } from '../hooks/useApi';
import { useColorMode } from '../colorMode';
import { AppContext } from '../AppContext';
import { sma, ema, toSeries } from '../utils/indicators';
import { fmtNum, fmtCompact } from '../utils/format';

const RANGES = ['1D', '5D', '1M', '3M', '6M', 'YTD', '1Y', '5Y', 'MAX'];
const THEME = {
  dark: { bg: '#111722', text: '#8392a8', grid: '#1b2433', up: '#19c37d', down: '#f0454f', accent: '#ffb020', cross: '#55627a' },
  light: { bg: '#ffffff', text: '#5d6b82', grid: '#e7ebf2', up: '#0a8f57', down: '#d1232f', accent: '#b86e00', cross: '#8a96aa' },
};

export default function PriceChart({ symbol, title, height = 420, defaultRange = '1M', actions }) {
  const [range, setRange] = useState(defaultRange);
  const [type, setType] = useState('candles');
  const [ind, setInd] = useState({ vol: true, sma20: false, sma50: false, ema20: false });
  const [legend, setLegend] = useState(null);
  const { mode } = useColorMode();
  const { tz } = useContext(AppContext);
  const [box, setBox] = useState(null); const [chart, setChart] = useState(null); const seriesRef = useRef([]); const mainRef = useRef(null); const keyRef = useRef('');
  const c = THEME[mode] || THEME.dark;
  const intraday = range === '1D' || range === '5D';

  const { data: env, loading, error, refresh, updatedAt } = useApi(`/api/history?symbol=${encodeURIComponent(symbol)}&range=${range}`, { interval: intraday ? 60000 : 300000 });
  const bars = useMemo(() => toSeries(env?.data?.candles), [env]);

  // Create the chart when its container really exists. (The Panel shows a skeleton while loading, so the
  // container mounts later than the component itself - hence a callback ref + state instead of useRef.)
  useEffect(() => {
    if (!box) return undefined;
    const ch = createChart(box, { autoSize: true, crosshair: { mode: CrosshairMode.Normal }, rightPriceScale: { borderVisible: false }, timeScale: { borderVisible: false, rightOffset: 4 } });
    ch.subscribeCrosshairMove((p) => {
      const d = mainRef.current && p.time ? p.seriesData.get(mainRef.current) : null;
      setLegend(d ? { o: d.open, h: d.high, l: d.low, c: d.close ?? d.value, t: p.time } : null);
    });
    setChart(ch);
    return () => { ch.remove(); setChart(null); seriesRef.current = []; mainRef.current = null; };
  }, [box]);

  // theme + time formatting
  useEffect(() => {
    chart?.applyOptions({
      layout: { background: { color: c.bg }, textColor: c.text, fontFamily: 'ui-monospace, Menlo, Consolas, monospace', fontSize: 11 },
      grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
      crosshair: { vertLine: { color: c.cross }, horzLine: { color: c.cross } },
      timeScale: { timeVisible: intraday, secondsVisible: false, tickMarkFormatter: intraday ? (t) => new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', ...(tz === 'UTC' ? { timeZone: 'UTC' } : {}) }) : undefined },
      localization: { timeFormatter: (t) => new Date(t * 1000).toLocaleString([], { dateStyle: 'medium', ...(intraday ? { timeStyle: 'short' } : {}), ...(tz === 'UTC' ? { timeZone: 'UTC' } : {}) }) },
    });
  }, [chart, c, intraday, tz]);

  // (re)build series whenever data / chart type / indicators change; keep the user's zoom on background refreshes
  useEffect(() => {
    if (!chart) return;
    const key = `${symbol}|${range}|${type}`;
    const keep = keyRef.current === key ? chart.timeScale().getVisibleLogicalRange() : null;
    seriesRef.current.forEach((s) => { try { chart.removeSeries(s); } catch { /* already removed */ } });
    seriesRef.current = []; mainRef.current = null;
    if (!bars.length) return;
    let main;
    if (type === 'candles') { main = chart.addSeries(CandlestickSeries, { upColor: c.up, downColor: c.down, wickUpColor: c.up, wickDownColor: c.down, borderVisible: false }); main.setData(bars); }
    else if (type === 'line') { main = chart.addSeries(LineSeries, { color: c.accent, lineWidth: 2 }); main.setData(bars.map((b) => ({ time: b.time, value: b.close }))); }
    else { main = chart.addSeries(AreaSeries, { lineColor: c.accent, topColor: `${c.accent}55`, bottomColor: `${c.accent}05`, lineWidth: 2 }); main.setData(bars.map((b) => ({ time: b.time, value: b.close }))); }
    seriesRef.current.push(main); mainRef.current = main;
    if (ind.vol && env?.data?.has_volume) {
      const v = chart.addSeries(HistogramSeries, { priceFormat: { type: 'volume' }, priceScaleId: 'vol', lastValueVisible: false, priceLineVisible: false });
      chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
      v.setData(bars.map((b) => ({ time: b.time, value: b.volume, color: `${b.close >= b.open ? c.up : c.down}66` }))); seriesRef.current.push(v);
    }
    [['sma20', () => sma(bars, 20), '#4c8dff'], ['sma50', () => sma(bars, 50), '#b58cff'], ['ema20', () => ema(bars, 20), '#ff8fd0']].forEach(([k, fn, col]) => {
      if (!ind[k]) return; const s = chart.addSeries(LineSeries, { color: col, lineWidth: 1, lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false }); s.setData(fn()); seriesRef.current.push(s);
    });
    if (keep) chart.timeScale().setVisibleLogicalRange(keep); else chart.timeScale().fitContent();
    keyRef.current = key;
  }, [chart, bars, type, ind, c, symbol, range, env]);

  const last = bars[bars.length - 1]; const first = bars[0];
  const shown = legend || (last && { o: last.open, h: last.high, l: last.low, c: last.close });
  const chg = shown && first ? ((shown.c - first.open) / first.open) * 100 : null;
  const st = env?.status;

  const toggle = (k) => setInd((s) => ({ ...s, [k]: !s[k] }));
  const controls = (
    <>
      <div className="tabs" role="group" aria-label="Chart type">{[['candles', 'Candles'], ['line', 'Line'], ['area', 'Area']].map(([k, l]) => <button key={k} className={`tab ${type === k ? 'on' : ''}`} onClick={() => setType(k)}>{l}</button>)}</div>
      <div className="tabs" role="group" aria-label="Indicators">{[['vol', 'Vol'], ['sma20', 'SMA20'], ['sma50', 'SMA50'], ['ema20', 'EMA20']].map(([k, l]) => <button key={k} className={`tab ${ind[k] ? 'on' : ''}`} onClick={() => toggle(k)} aria-pressed={ind[k]}>{l}</button>)}</div>
      {actions}
    </>
  );

  return (
    <Panel title={title || `${symbol} chart`} env={env} loading={loading} error={error} onRetry={refresh} updatedAt={updatedAt} actions={controls} bodyStyle={{ display: 'flex', flexDirection: 'column', overflow: 'hidden' }} className="chartpanel" style={{ flex: 1 }}>
      <div style={{ display: 'flex', gap: 4, padding: '6px 10px', flexWrap: 'wrap', alignItems: 'center' }}>
        <div className="tabs" role="group" aria-label="Range">{RANGES.map((r) => <button key={r} className={`tab ${range === r ? 'on' : ''}`} onClick={() => setRange(r)} aria-pressed={range === r}>{r}</button>)}</div>
        {shown && <span className="mono muted" style={{ fontSize: 11.5, marginLeft: 8 }} aria-live="off">
          O <b style={{ color: 'var(--text)' }}>{fmtNum(shown.o, shown.c < 10 ? 4 : 2)}</b> H <b style={{ color: 'var(--text)' }}>{fmtNum(shown.h, shown.c < 10 ? 4 : 2)}</b> L <b style={{ color: 'var(--text)' }}>{fmtNum(shown.l, shown.c < 10 ? 4 : 2)}</b> C <b style={{ color: 'var(--text)' }}>{fmtNum(shown.c, shown.c < 10 ? 4 : 2)}</b>
          {chg != null && !legend && <span className={chg >= 0 ? 'up' : 'down'}> {chg >= 0 ? '+' : ''}{chg.toFixed(2)}% over range</span>}
          {last && !legend && last.volume > 0 && <> · Vol {fmtCompact(last.volume)}</>}
        </span>}
      </div>
      <div className="chartbox" style={{ minHeight: Math.max(240, height) }}>
        <div ref={setBox} style={{ position: 'absolute', inset: 0 }} data-testid="chart-canvas" />
        {(st === 'SIMULATED' || st === 'CACHED') && <div className="watermark" aria-hidden="true">{st === 'SIMULATED' ? <>SIMULATED<br />NOT LIVE</> : <>CACHED<br />NOT CURRENT</>}</div>}
        {env && !bars.length && <div className="empty" style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center' }}>No chart data available for {symbol}.</div>}
      </div>
    </Panel>
  );
}
