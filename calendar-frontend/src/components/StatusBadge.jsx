import React from 'react';
import { useNow } from '../hooks/useNow';
import { Tooltip } from '@mui/material';
import { STATUS, statusOf } from '../utils/status';
import { fmtClock, timeAgo } from '../utils/format';

function Detail({ status, source, asOf, fetchedAt, reason }) {
  return (
    <div style={{ maxWidth: 320, fontSize: 12, lineHeight: 1.45 }}>
      <b>{statusOf(status).label}</b> — {statusOf(status).text}
      {source && <div style={{ marginTop: 4 }}>Source: {source}</div>}
      {asOf && <div>Data time: {new Date(asOf).toLocaleString()}</div>}
      {fetchedAt && <div>Fetched: {new Date(fetchedAt).toLocaleString()}</div>}
      {reason && <div style={{ marginTop: 4, opacity: 0.9 }}>{reason}</div>}
    </div>
  );
}

export function StatusBadge({ status, source, asOf, fetchedAt, reason, className = '' }) {
  if (!status) return null;
  const s = statusOf(status);
  return (
    <Tooltip arrow title={<Detail {...{ status, source, asOf, fetchedAt, reason }} />}>
      <span className={`badge ${status === 'LIVE' ? 'pulse' : ''} ${className}`} style={{ color: s.color }} role="status" aria-label={`Data status: ${s.label}`}>{s.label}</span>
    </Tooltip>
  );
}

export function StatusDot({ status, reason, source }) {
  const s = statusOf(status);
  return <Tooltip arrow title={<Detail {...{ status, reason, source }} />}><span className="sdot" style={{ background: s.color }} role="img" aria-label={s.label} /></Tooltip>;
}

// Short text tag shown next to values whose status is not LIVE/DELAYED (so meaning never relies on colour alone).
const TAG = { SIMULATED: 'SIM', CACHED: 'CACHE', UNAVAILABLE: 'N/A', MIXED: 'MIX' };
export function ValueTag({ status }) {
  if (!TAG[status]) return null;
  return <span style={{ color: statusOf(status).color, fontSize: 8.5, fontWeight: 800, marginLeft: 4, letterSpacing: '.05em' }}>{TAG[status]}</span>;
}

const strip = (r) => (r || '').replace(/^SIMULATED DATA – NOT LIVE\.\s*/, '');

export function DataBanner({ env }) {
  if (!env) return null;
  const { status, reason, offline, counts } = env;
  const show = ['SIMULATED', 'CACHED', 'UNAVAILABLE', 'MIXED'].includes(status);
  if (!show) return null;
  const color = statusOf(status).color;
  const head = { SIMULATED: 'SIMULATED DATA – NOT LIVE', CACHED: 'CACHED DATA – NOT CURRENT', UNAVAILABLE: 'DATA UNAVAILABLE', MIXED: 'MIXED DATA STATUS' }[status];
  const detail = status === 'MIXED' && counts ? `${Object.entries(counts).map(([k, v]) => `${v} ${k.toLowerCase()}`).join(', ')}. ${strip(reason)}` : strip(reason);
  return (
    <div className="banner" style={{ '--bc': color }} role="alert">
      <b>{head}</b>
      <span>{offline && !/unreachable/i.test(detail) && <b style={{ color: 'inherit' }}>Backend unreachable. </b>}{detail || STATUS[status].text}</span>
    </div>
  );
}

export function DataFooter({ env, updatedAt }) {
  const now = useNow();
  if (!env) return null;
  const asOf = env.as_of;
  return (
    <div className="panel-f mono">
      {env.source && <span>Source: {env.source}</span>}
      {asOf && <span>Data time {fmtClock(asOf)}</span>}
      <span title={env.fetched_at}>Fetched {fmtClock(env.fetched_at)} ({timeAgo(env.fetched_at, now)})</span>
      {updatedAt && <span style={{ marginLeft: 'auto' }}>↻ {fmtClock(new Date(updatedAt).toISOString())}</span>}
    </div>
  );
}
