import React from 'react';
import { StatusBadge, DataBanner, DataFooter } from './StatusBadge';
import ErrorBoundary from './ErrorBoundary';

export function Skeleton({ rows = 5 }) {
  return <div style={{ padding: 12, display: 'grid', gap: 10 }} aria-busy="true" aria-label="Loading">{Array.from({ length: rows }).map((_, i) => <div key={i} className="skel" style={{ width: `${60 + ((i * 17) % 40)}%` }} />)}</div>;
}

/** Standard terminal panel: title, status badge, honesty banner, body, source/timestamp footer. */
export default function Panel({ title, env, loading, error, onRetry, actions, children, className = '', bodyStyle, footer = true, updatedAt, style }) {
  return (
    <section className={`panel ${className}`} aria-label={title} style={style}>
      <div className="panel-h">
        <h3>{title}</h3>
        {env && <StatusBadge status={env.status} source={env.source} asOf={env.as_of} fetchedAt={env.fetched_at} reason={env.reason} />}
        <span className="sp" />
        {actions}
      </div>
      <DataBanner env={env} />
      <div className="panel-b" style={bodyStyle}>
        {loading && !env ? <Skeleton /> : error && !env ? (
          <div className="empty" role="alert">Couldn’t load this panel. {onRetry && <button className="btn" onClick={onRetry}>Retry</button>}</div>
        ) : <ErrorBoundary>{children}</ErrorBoundary>}
      </div>
      {footer && env && <DataFooter env={env} updatedAt={updatedAt} />}
    </section>
  );
}
