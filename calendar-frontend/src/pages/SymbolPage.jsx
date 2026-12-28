import React from 'react';
import Panel from '../components/Panel';
import PriceChart from '../components/PriceChart';
import FundamentalsPanel from '../components/panels/FundamentalsPanel';
import NewsFeed from '../components/panels/NewsFeed';
import { StatusBadge } from '../components/StatusBadge';
import { useApi } from '../hooks/useApi';
import { useWatchlists } from '../hooks/useWatchlists';
import { SYMBOL_RE, nameOf } from '../utils/catalog';
import { dir, fmtChange, fmtCompact, fmtNum, fmtPct, fmtPrice, decimalsFor, isNum } from '../utils/format';

export default function SymbolPage({ symbol }) {
  const sym = (symbol || '').toUpperCase();
  const valid = SYMBOL_RE.test(sym);
  const wl = useWatchlists();
  const { data: fund } = useApi(valid ? `/api/fundamentals/${encodeURIComponent(sym)}` : null, { interval: 600000 });
  const { data: env, loading, error, refresh, updatedAt } = useApi(valid ? `/api/quotes?symbols=${encodeURIComponent(sym)}` : null, { interval: 20000 });
  if (!valid) return <div className="empty" role="alert">“{symbol}” is not a valid symbol.</div>;
  const q0 = env?.data?.[0]; const fm = fund?.data?.metrics;
  const q = q0 && { ...q0, w52_low: q0.w52_low ?? fm?.w52_low, w52_high: q0.w52_high ?? fm?.w52_high, volume: q0.volume ?? null };
  const d = decimalsFor(q);
  const stats = q && [['Open', fmtNum(q.open, d)], ['Day high', fmtNum(q.high, d)], ['Day low', fmtNum(q.low, d)], ['Prev. close', fmtNum(q.prev_close, d)], ['Volume', isNum(q.volume) ? fmtCompact(q.volume) : (isNum(fm?.avg_volume_10d) ? `${fmtCompact(fm.avg_volume_10d)} avg` : '—')],
    ['52-wk range', isNum(q.w52_low) ? `${fmtNum(q.w52_low, d)} – ${fmtNum(q.w52_high, d)}` : '—'], ['Market cap', fmtCompact(q.market_cap)], ['Session', `${q.market_state || '—'} ${q.market_hours || ''}`], ['Exchange', q.exchange || q.region || '—']];
  return (
    <div className="grid">
      <div className="panel c12" style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 18, padding: '10px 14px' }}>
        <div><div style={{ fontSize: 20, fontWeight: 800 }}>{sym} <span className="muted" style={{ fontSize: 13, fontWeight: 500 }}>{q?.name && q.name !== sym ? q.name : nameOf(sym)}</span></div>
          <div className="muted" style={{ fontSize: 11 }}>{q?.asset_class?.toUpperCase()} {q?.unit ? `· ${q.unit}` : ''}</div></div>
        {q?.price != null ? <>
          <div className="mono" style={{ fontSize: 30, fontWeight: 800 }} aria-label="Last price">{fmtPrice(q)}</div>
          <div className={`mono ${dir(q.change_pct)}`} style={{ fontSize: 16, fontWeight: 700 }}>{fmtChange(q)} ({fmtPct(q.change_pct)})</div>
        </> : <div className="muted">{loading ? 'Loading…' : 'Price unavailable'}</div>}
        {q && <StatusBadge status={q.status} source={q.source} asOf={q.as_of} fetchedAt={q.fetched_at} reason={q.reason} />}
        <span style={{ flex: 1 }} />
        <button className={`btn ${wl.has(sym) ? 'primary' : ''}`} aria-pressed={wl.has(sym)} onClick={() => wl.toggle(sym)}>{wl.has(sym) ? '★ In watchlist' : '☆ Add to watchlist'}</button>
        <button className="btn" onClick={refresh}>↻ Refresh</button>
      </div>
      {q && ['SIMULATED', 'CACHED', 'UNAVAILABLE'].includes(q.status) && (
        <div className="panel c12"><div className="banner" style={{ '--bc': `var(--st-${q.status === 'SIMULATED' ? 'sim' : q.status === 'CACHED' ? 'cached' : 'na'})` }} role="alert"><b>{q.status === 'SIMULATED' ? 'SIMULATED DATA – NOT LIVE' : q.status === 'CACHED' ? 'CACHED DATA – NOT CURRENT' : 'UNAVAILABLE'}</b><span>{(q.reason || '').replace(/^SIMULATED DATA – NOT LIVE\.\s*/, '')}</span></div></div>
      )}
      <div className="c8"><PriceChart symbol={sym} title={`${sym} price chart`} height={400} key={sym} /></div>
      <Panel className="c4" title="Key statistics" env={env} loading={loading} error={error} onRetry={refresh} updatedAt={updatedAt}>
        {stats && <div className="kv">{stats.map(([k, v]) => <React.Fragment key={k}><div className="k">{k}</div><div className="v mono">{v}</div></React.Fragment>)}</div>}
      </Panel>
      <FundamentalsPanel className="c5" symbol={sym} />
      <NewsFeed className="c7" title={`${sym} news`} symbol={sym} limit={20} bodyHeight={520} />
    </div>
  );
}
