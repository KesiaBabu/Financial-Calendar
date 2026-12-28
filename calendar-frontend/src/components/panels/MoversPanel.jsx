import React, { useState } from 'react';
import Panel from '../Panel';
import QuoteTable from '../QuoteTable';
import { useApi } from '../../hooks/useApi';
import { fmtPct } from '../../utils/format';
import { symbolHref } from '../../utils/hashRoute';

export function Heatmap({ items = [] }) {
  if (!items.length) return <div className="empty">No data</div>;
  const sorted = [...items].sort((a, b) => (a.sector || '').localeCompare(b.sector || '') || b.weight - a.weight);
  return (
    <div className="heat" role="list" aria-label="Heatmap of daily change">
      {sorted.map((i) => {
        const p = i.change_pct ?? 0; const a = Math.min(100, 18 + (Math.abs(p) / 3) * 70);
        return (
          <a key={i.symbol} role="listitem" href={symbolHref(i.symbol)} className="tile" title={`${i.name} · ${i.sector || ''} · ${fmtPct(i.change_pct)}`}
            style={{ background: `color-mix(in srgb, var(${p >= 0 ? '--up' : '--down'}) ${a}%, var(--panel2))`, color: 'var(--text)' }}>
            <b className="mono">{i.symbol}</b><div className="mono" style={{ fontSize: 11 }}>{fmtPct(p)}</div><div style={{ fontSize: 9, opacity: .7 }}>{i.sector || ''}</div>
          </a>
        );
      })}
    </div>
  );
}

export default function MoversPanel({ className = '' }) {
  const [tab, setTab] = useState('gainers');
  const { data: env, loading, error, refresh, updatedAt } = useApi('/api/movers?limit=8', { interval: 120000 });
  const d = env?.data;
  const tabs = [['gainers', 'Gainers'], ['losers', 'Losers'], ['active', 'Active'], ['heat', 'Heatmap']];
  return (
    <Panel title="Market movers" env={env} loading={loading} error={error} onRetry={refresh} updatedAt={updatedAt} className={className}
      actions={<div className="tabs" role="tablist">{tabs.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={`tab ${tab === k ? 'on' : ''}`} onClick={() => setTab(k)}>{l}</button>)}</div>}>
      {d && (tab === 'heat' ? <Heatmap items={d.heatmap} /> :
        tab === 'active' && !d.active_available ? <div className="empty">Volume isn’t provided by the active data source (Finnhub’s free quote endpoint has no volume), so “most active” can’t be ranked right now.</div> :
        <QuoteTable quotes={d[tab] || []} cols={['last', 'pct', ...(tab === 'active' ? ['vol'] : [])]} dense />)}
      {d && <div className="muted" style={{ padding: '4px 10px', fontSize: 10.5 }}>{d.universe}</div>}
    </Panel>
  );
}
