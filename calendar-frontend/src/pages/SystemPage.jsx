import React from 'react';
import Panel from '../components/Panel';
import { useApi } from '../hooks/useApi';
import { STATUS } from '../utils/status';
import { fmtDateTime, timeAgo } from '../utils/format';
import { API_BASE } from '../api/client';

export default function SystemPage() {
  const { data: h, loading, error, refresh } = useApi('/api/health', { interval: 15000 });
  return (
    <div className="grid">
      <Panel className="c12" title="Data status legend" footer={false}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(230px,1fr))', gap: 12, padding: 12 }}>
          {Object.values(STATUS).filter((s) => s.label !== 'MIXED').map((s) => <div key={s.label}><span className="badge" style={{ color: s.color }}>{s.label}</span><p style={{ margin: '6px 0 0', color: 'var(--muted)' }}>{s.text}</p></div>)}
        </div>
      </Panel>
      <Panel className="c12" title="Backend & providers" loading={loading} error={error} onRetry={refresh} footer={false} actions={<button className="btn" onClick={refresh}>↻ Refresh</button>}>
        {h?.offline ? (
          <div className="banner" style={{ '--bc': 'var(--st-sim)' }} role="alert"><b>BACKEND UNREACHABLE</b><span>The app cannot reach <code>{API_BASE || '(same origin)'}</code>. Everything on screen is browser-generated SIMULATED data. Start the API (<code>uvicorn main:app --reload</code>) or set <code>VITE_API_URL</code>.</span></div>
        ) : h && <>
          <div className="kv" style={{ marginBottom: 8 }}>
            <div className="k">API version</div><div className="v mono">{h.version}</div>
            <div className="k">Server time</div><div className="v mono">{fmtDateTime(h.server_time)}</div>
            <div className="k">Database</div><div className="v mono">{h.database?.backend}{h.database?.note ? ` — ${h.database.note}` : ''}</div>
            <div className="k">Server cache</div><div className="v mono">{h.cache?.items} items · {h.cache?.hits} hits · {h.cache?.misses} misses · {h.cache?.stale_served} stale served</div>
          </div>
          <table className="tbl">
            <thead><tr><th>Provider</th><th>Used for</th><th>API key</th><th>Free-tier budget (last min)</th><th>Endpoint health</th></tr></thead>
            <tbody>{h.providers.map((p) => (
              <tr key={p.id}>
                <td style={{ fontWeight: 700 }}>{p.name}</td><td style={{ textAlign: 'left', whiteSpace: 'normal', color: 'var(--muted)', maxWidth: 260 }}>{p.used_for}</td>
                <td>{p.needs_key ? (p.key_configured ? <span className="up">configured</span> : <span style={{ color: 'var(--st-cached)' }}>not set{p.id === 'finnhub' ? ' (add FINNHUB_API_KEY)' : ' (optional)'}</span>) : <span className="muted">not required</span>}</td>
                <td className="mono">{p.used_last_min} / {p.budget_per_min}<div className="bar" style={{ marginTop: 3 }}><i style={{ left: 0, width: `${Math.min(100, (p.used_last_min / p.budget_per_min) * 100)}%`, background: 'var(--accent)' }} /></div></td>
                <td style={{ textAlign: 'left', whiteSpace: 'normal', fontSize: 11 }}>
                  {Object.keys(p.endpoints).length === 0 ? <span className="muted">no calls yet</span> : Object.entries(p.endpoints).map(([ep, e]) => (
                    <div key={ep}><b>{ep}</b> <span className="up">{e.successes} ok</span> / <span className={e.failures ? 'down' : 'muted'}>{e.failures} failed</span>
                      {e.paused_until && <span style={{ color: 'var(--st-cached)' }}> · paused until {new Date(e.paused_until).toLocaleTimeString()}</span>}
                      {e.last_error && <span className="muted"> · last error: {e.last_error} ({timeAgo(e.last_error_at)})</span>}</div>))}
                </td>
              </tr>))}</tbody>
          </table>
        </>}
      </Panel>
    </div>
  );
}
