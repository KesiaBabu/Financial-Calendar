import React, { useContext, useState } from 'react';
import Panel from '../Panel';
import { useApi } from '../../hooks/useApi';
import { AppContext } from '../../AppContext';
import { calendarTz, toISODate } from '../../utils/format';
import { StatusDot } from '../StatusBadge';
import { symbolHref } from '../../utils/hashRoute';

function useToday(categories) {
  const { tz } = useContext(AppContext);
  const z = calendarTz(tz); const today = toISODate(new Date());
  return useApi(`/api/events?start=${today}&end=${today}&categories=${categories}&tz=${encodeURIComponent(z)}`, { interval: 300000 });
}

export function EconomicPanel({ className = '' }) {
  const { data: env, loading, error, refresh, updatedAt } = useToday('Economic');
  const [imp, setImp] = useState({ High: true, Medium: true, Low: false });
  const rows = (env?.rows || []).filter((r) => imp[r.impact] || (r.impact === 'Holiday'));
  const meta = env?.meta?.Economic;
  const penv = env && { status: meta?.status, source: meta?.source, reason: meta?.reason, as_of: rows[0]?.as_of, fetched_at: env.fetched_at, offline: env.offline };
  return (
    <Panel title="Economic calendar · today" env={penv} loading={loading} error={error} onRetry={refresh} updatedAt={updatedAt} className={className}
      actions={<div className="tabs">{['High', 'Medium', 'Low'].map((k) => <button key={k} className={`tab ${imp[k] ? 'on' : ''}`} aria-pressed={imp[k]} onClick={() => setImp((s) => ({ ...s, [k]: !s[k] }))}>{k[0]}</button>)}</div>}>
      {!rows.length ? <div className="empty">No events for the selected impact levels today.</div> : (
        <table className="tbl" style={{ fontSize: 12 }}><tbody>
          {rows.map((r, i) => (
            <tr key={`${r.event}-${i}`}><td className="mono muted">{r.time}</td><td style={{ textAlign: 'left' }}><span title={r.country}>{r.flag}</span> <b>{r.currency}</b></td>
              <td style={{ textAlign: 'left', whiteSpace: 'normal' }}>{r.event}</td><td><span className={`chip imp-${r.impact}`}>{r.impact}</span></td>
              <td className="num muted" title="Forecast">{r.forecast || '—'}</td><td style={{ width: 16 }}><StatusDot status={r.status} reason={r.reason} source={r.source} /></td></tr>
          ))}
        </tbody></table>
      )}
    </Panel>
  );
}

export function EarningsPanel({ className = '' }) {
  const { data: env, loading, error, refresh, updatedAt } = useToday('Earnings');
  const rows = (env?.rows || []).slice(0, 40);
  const meta = env?.meta?.Earnings;
  const penv = env && { status: meta?.status, source: meta?.source, reason: meta?.reason, fetched_at: env.fetched_at, offline: env.offline };
  return (
    <Panel title="Earnings · today" env={penv} loading={loading} error={error} onRetry={refresh} updatedAt={updatedAt} className={className}>
      {!rows.length ? <div className="empty">No earnings reports scheduled today.</div> : (
        <table className="tbl" style={{ fontSize: 12 }}>
          <thead><tr><th>Symbol</th><th>When</th><th>EPS est</th><th>EPS act</th><th>Surprise</th><th aria-label="status" /></tr></thead>
          <tbody>{rows.map((r, i) => (
            <tr key={`${r.symbol}-${i}`} className="row" onClick={() => { window.location.hash = symbolHref(r.symbol); }}>
              <td><div className="sym">{r.symbol}</div><div className="nm">{r.event}</div></td><td className="muted">{r.time}</td>
              <td className="num" style={{ color: 'var(--accent)' }}>{r.estimate_eps || '—'}</td><td className="num">{r.actual_eps || '—'}</td>
              <td className={`num ${String(r.surprise || '').startsWith('-') ? 'down' : r.surprise ? 'up' : ''}`}>{r.surprise || '—'}</td>
              <td style={{ width: 16 }}><StatusDot status={r.status} reason={r.reason} source={r.source} /></td></tr>))}</tbody>
        </table>
      )}
    </Panel>
  );
}
