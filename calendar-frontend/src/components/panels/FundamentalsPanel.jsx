import React from 'react';
import Panel from '../Panel';
import { StatusBadge } from '../StatusBadge';
import { useApi } from '../../hooks/useApi';
import { fmtNum, fmtCompact, fmtMoney, safeHref } from '../../utils/format';

const KV = ({ rows }) => <div className="kv">{rows.map(([k, v]) => <React.Fragment key={k}><div className="k">{k}</div><div className="v mono">{v ?? '—'}</div></React.Fragment>)}</div>;
const n2 = (x) => (x == null ? '—' : fmtNum(x, 2));
const pc = (x) => (x == null ? '—' : `${fmtNum(x, 2)}%`);

function Section({ title, sec, children }) {
  return (
    <div style={{ borderBottom: '1px solid var(--line)', paddingBottom: 6 }}>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', padding: '8px 10px 2px' }}><b style={{ fontSize: 11, letterSpacing: '.06em', textTransform: 'uppercase', color: 'var(--muted)' }}>{title}</b>
        {sec && <StatusBadge status={sec.status} source={sec.source} asOf={sec.as_of} reason={sec.reason} />}</div>
      {sec?.status === 'SIMULATED' && <div style={{ padding: '0 10px', fontSize: 10.5, color: 'var(--st-sim)', fontWeight: 700 }}>SIMULATED DATA – NOT LIVE</div>}
      {children}
    </div>
  );
}

export default function FundamentalsPanel({ symbol, className = '' }) {
  const { data: env, loading, error, refresh, updatedAt } = useApi(`/api/fundamentals/${encodeURIComponent(symbol)}`, { interval: 600000 });
  const d = env?.data;
  if (d && !d.applicable) return <Panel title="Company fundamentals" env={env} className={className}><div className="empty">Fundamentals apply to stocks and ETFs only.</div></Panel>;
  const s = d?.sections || {}; const m = d?.metrics; const p = d?.profile; const rec = d?.recommendations?.[0];
  const tot = rec ? rec.strong_buy + rec.buy + rec.hold + rec.sell + rec.strong_sell : 0;
  const seg = rec && tot ? [['strong_buy', 'var(--up)'], ['buy', 'color-mix(in srgb, var(--up) 60%, var(--panel))'], ['hold', 'var(--faint)'], ['sell', 'color-mix(in srgb, var(--down) 60%, var(--panel))'], ['strong_sell', 'var(--down)']] : [];
  const site = safeHref(p?.website);
  return (
    <Panel title="Company fundamentals" env={env} loading={loading} error={error} onRetry={refresh} updatedAt={updatedAt} className={className}>
      {d && <>
        <Section title="Profile" sec={s.profile}>{p ? <KV rows={[['Name', p.name], ['Industry', p.industry], ['Exchange', p.exchange], ['Country', p.country], ['Market cap', fmtMoney(p.market_cap)], ['Shares out.', fmtCompact(p.shares_outstanding)], ['Website', site ? <a href={site} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--blue)' }}>{site.replace(/^https?:\/\//, '')}</a> : '—']]} /> : <div className="empty">Unavailable</div>}</Section>
        <Section title="Valuation & quality" sec={s.metrics}>{m ? <KV rows={[['P/E (TTM)', n2(m.pe)], ['EPS (TTM)', n2(m.eps)], ['Beta', n2(m.beta)], ['Dividend yield', pc(m.dividend_yield)], ['52-week high', n2(m.w52_high)], ['52-week low', n2(m.w52_low)], ['Avg volume (10d)', fmtCompact(m.avg_volume_10d)], ['P/S', n2(m.ps)], ['P/B', n2(m.pb)], ['ROE', pc(m.roe)], ['Net margin', pc(m.net_margin)], ['Revenue growth (YoY)', pc(m.revenue_growth)], ['Debt / equity', n2(m.debt_to_equity)]]} /> : <div className="empty">Unavailable</div>}</Section>
        <Section title="Analyst recommendations" sec={s.recommendations}>{rec && tot ? <div style={{ padding: '6px 10px' }}>
          <div className="stack" role="img" aria-label="Analyst recommendation distribution">{seg.map(([k, col]) => rec[k] > 0 && <div key={k} title={`${k.replace('_', ' ')}: ${rec[k]}`} style={{ width: `${(rec[k] / tot) * 100}%`, background: col }} />)}</div>
          <div className="mono muted" style={{ fontSize: 10.5, marginTop: 4, display: 'flex', justifyContent: 'space-between' }}><span>Strong buy {rec.strong_buy}</span><span>Buy {rec.buy}</span><span>Hold {rec.hold}</span><span>Sell {rec.sell}</span><span>Strong sell {rec.strong_sell}</span></div></div> : <div className="empty">Unavailable</div>}</Section>
        <Section title="Earnings history" sec={s.earnings}>{d.earnings?.length ? <table className="tbl" style={{ fontSize: 12 }}><thead><tr><th>Period</th><th>Estimate</th><th>Actual</th><th>Surprise</th></tr></thead><tbody>
          {d.earnings.slice(0, 6).map((e) => { const sp = e.surprise_pct ?? (e.estimate ? ((e.actual - e.estimate) / Math.abs(e.estimate)) * 100 : null);
            return <tr key={e.period}><td>{e.period}</td><td className="num" style={{ color: 'var(--accent)' }}>{n2(e.estimate)}</td><td className="num">{n2(e.actual)}</td><td className={`num ${sp >= 0 ? 'up' : 'down'}`}>{sp == null ? '—' : `${sp >= 0 ? '+' : ''}${sp.toFixed(1)}%`}</td></tr>; })}</tbody></table> : <div className="empty">Unavailable</div>}</Section>
      </>}
    </Panel>
  );
}
