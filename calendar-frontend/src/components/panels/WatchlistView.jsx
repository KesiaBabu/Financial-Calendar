import React, { useState } from 'react';
import Panel from '../Panel';
import QuoteTable from '../QuoteTable';
import SymbolSearch from '../SymbolSearch';
import { useApi } from '../../hooks/useApi';
import { useWatchlists } from '../../hooks/useWatchlists';

export default function WatchlistView({ full = false, className = '' }) {
  const wl = useWatchlists();
  const [msg, setMsg] = useState('');
  const syms = wl.symbols.join(',');
  const { data: env, loading, error, refresh, updatedAt } = useApi(syms ? `/api/quotes?symbols=${encodeURIComponent(syms)}` : null, { interval: 30000 });
  const order = Object.fromEntries(wl.symbols.map((s, i) => [s, i]));
  const rows = [...(env?.data || [])].filter((q) => order[q.symbol] != null).sort((a, b) => order[a.symbol] - order[b.symbol]);
  const lists = Object.entries(wl.state.lists);
  return (
    <Panel title={full ? 'Watchlists' : 'Watchlist'} env={syms ? env : null} loading={syms ? loading : false} error={error} onRetry={refresh} updatedAt={updatedAt} className={className}
      actions={<SymbolSearch width={full ? 260 : 170} placeholder="Add symbol…" onSelect={(s) => setMsg(wl.add(s) ? '' : 'Invalid symbol')} />}>
      <div style={{ display: 'flex', gap: 6, padding: '6px 10px', alignItems: 'center', flexWrap: 'wrap' }}>
        <select className="input" aria-label="Select watchlist" value={wl.state.active} onChange={(e) => wl.select(e.target.value)}>{lists.map(([id, l]) => <option key={id} value={id}>{l.name} ({l.symbols.length})</option>)}</select>
        {full && <>
          <button className="btn" onClick={() => { const n = window.prompt('Name for the new watchlist'); if (n) wl.create(n); }}>+ New</button>
          <button className="btn" onClick={() => { const n = window.prompt('Rename watchlist', wl.active.name); if (n) wl.rename(n); }}>Rename</button>
          <button className="btn" disabled={lists.length <= 1} onClick={() => { if (window.confirm(`Delete “${wl.active.name}”?`)) wl.del(); }}>Delete</button>
        </>}
        {msg && <span className="down" role="alert">{msg}</span>}
        <span className="muted" style={{ marginLeft: 'auto', fontSize: 10.5 }}>Saved in this browser only</span>
      </div>
      {!wl.symbols.length ? <div className="empty">This watchlist is empty. Search above to add symbols.</div>
        : <QuoteTable quotes={rows} cols={full ? ['last', 'chg', 'pct', 'range', 'spark', 'vol'] : ['last', 'pct', 'spark']} onRemove={wl.remove} dense={!full} />}
    </Panel>
  );
}
