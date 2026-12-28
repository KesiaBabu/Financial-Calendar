import React, { useState } from 'react';
import Panel from '../Panel';
import { useApi } from '../../hooks/useApi';
import { safeHref, timeAgo } from '../../utils/format';
import { useNow } from '../../hooks/useNow';

export default function NewsFeed({ title = 'News', category = 'general', symbol, query, limit = 20, tabs = false, className = '', bodyHeight }) {
  const [cat, setCat] = useState(category);
  const now = useNow(30000);
  const qs = new URLSearchParams({ category: cat, limit: String(limit) });
  if (symbol) qs.set('symbol', symbol);
  if (query) qs.set('q', query);
  const { data: env, loading, error, refresh, updatedAt } = useApi(`/api/news?${qs}`, { interval: 300000 });
  const items = env?.data || [];
  return (
    <Panel title={title} env={env} loading={loading} error={error} onRetry={refresh} updatedAt={updatedAt} className={className} bodyStyle={bodyHeight ? { maxHeight: bodyHeight } : undefined}
      actions={tabs && !symbol ? <div className="tabs">{['general', 'forex', 'crypto', 'merger'].map((k) => <button key={k} className={`tab ${cat === k ? 'on' : ''}`} onClick={() => setCat(k)}>{k[0].toUpperCase() + k.slice(1)}</button>)}</div> : null}>
      {!items.length ? <div className="empty">No headlines{query ? ` matching “${query}”` : ''}.</div> : items.map((n) => {
        const href = safeHref(n.url);
        const inner = (<><div className="hd">{n.headline}</div>{n.summary && <div className="muted" style={{ fontSize: 11.5, marginTop: 2, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>{n.summary}</div>}
          <div className="mt"><span>{n.source}</span><span>{timeAgo(n.ts_iso, now)}</span>{n.related && <span className="mono">{n.related.split(',')[0]}</span>}{!href && <span style={{ color: 'var(--st-sim)' }}>no link</span>}</div></>);
        return href ? <a key={n.id} className="news-item" href={href} target="_blank" rel="noopener noreferrer">{inner}</a> : <div key={n.id} className="news-item">{inner}</div>;
      })}
    </Panel>
  );
}
