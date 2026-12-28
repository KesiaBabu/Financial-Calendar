import React from 'react';
import { useApi } from '../hooks/useApi';
import { fmtPct, fmtPrice, dir } from '../utils/format';
import { symbolHref } from '../utils/hashRoute';
import { StatusDot } from './StatusBadge';
import { statusOf } from '../utils/status';

export default function TickerTape() {
  const { data: env, error } = useApi('/api/markets/ticker', { interval: 60000 });
  const items = env?.data || [];
  const warn = env && ['SIMULATED', 'CACHED', 'MIXED', 'UNAVAILABLE'].includes(env.status);
  return (
    <div className="tape" role="marquee" aria-label="Market ticker">
      {warn && <div style={{ position: 'absolute', left: 0, top: 0, bottom: 0, zIndex: 2, display: 'flex', alignItems: 'center', padding: '0 10px', background: 'var(--panel)', borderRight: '1px solid var(--line)', color: statusOf(env.status).color, fontWeight: 800, fontSize: 10, letterSpacing: '.06em' }}>
        {env.status === 'SIMULATED' ? 'SIMULATED – NOT LIVE' : `${env.status} DATA`}
      </div>}
      {!items.length ? <div className="muted" style={{ padding: '7px 14px' }}>{error ? 'Ticker unavailable' : 'Loading ticker…'}</div> : (
        <div className="tape-track" style={warn ? { paddingLeft: 170 } : undefined}>
          {[0, 1].map((k) => items.map((q) => (
            <a key={`${k}-${q.symbol}`} className="tape-item" href={symbolHref(q.symbol)} aria-hidden={k === 1} tabIndex={k === 1 ? -1 : 0}>
              <StatusDot status={q.status} reason={q.reason} source={q.source} />
              <b className="mono">{q.symbol.replace('=X', '').replace('=F', '')}</b>
              <span className="mono">{fmtPrice(q)}</span>
              <span className={`mono ${dir(q.change_pct)}`}>{fmtPct(q.change_pct)}</span>
            </a>
          )))}
        </div>
      )}
    </div>
  );
}
