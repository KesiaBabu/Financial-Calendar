import React, { useState } from 'react';
import Panel from '../components/Panel';
import QuoteTable from '../components/QuoteTable';
import { useApi } from '../hooks/useApi';
import { hrefFor } from '../utils/hashRoute';

const TABS = [['indices', 'Global indices'], ['stocks', 'US stocks'], ['etfs', 'ETFs'], ['forex', 'Forex'], ['crypto', 'Crypto'], ['commodities', 'Commodities']];

export default function Markets({ group }) {
  const g = TABS.some(([k]) => k === group) ? group : 'indices';
  const [q, setQ] = useState('');
  const { data: env, loading, error, refresh, updatedAt } = useApi(`/api/markets/${g}`, { interval: 60000 });
  const t = q.trim().toLowerCase();
  const rows = (env?.data || []).filter((x) => !t || x.symbol.toLowerCase().includes(t) || x.name.toLowerCase().includes(t));
  const cols = g === 'stocks' || g === 'etfs' ? ['last', 'chg', 'pct', 'range', 'spark', 'vol', 'mcap'] : g === 'crypto' ? ['last', 'chg', 'pct', 'spark', 'vol', 'mcap'] : ['last', 'chg', 'pct', 'range', 'spark'];
  return (
    <Panel title="Markets" env={env} loading={loading} error={error} onRetry={refresh} updatedAt={updatedAt}
      actions={<><div className="tabs" role="tablist">{TABS.map(([k, l]) => <a key={k} role="tab" aria-selected={g === k} className={`tab ${g === k ? 'on' : ''}`} href={hrefFor('markets', k)}>{l}</a>)}</div>
        <input className="input" placeholder="Filter…" aria-label="Filter symbols" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 120 }} maxLength={20} /></>}>
      <QuoteTable quotes={rows} cols={cols} empty="No symbols match your filter." />
    </Panel>
  );
}
