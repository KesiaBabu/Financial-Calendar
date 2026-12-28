import React from 'react';

export default function Sparkline({ values, width = 80, height = 22, up }) {
  const v = (values || []).filter(Number.isFinite);
  if (v.length < 2) return <span className="muted" style={{ display: 'inline-block', width }}>—</span>;
  const min = Math.min(...v); const max = Math.max(...v); const span = max - min || 1;
  const pts = v.map((y, i) => `${((i / (v.length - 1)) * (width - 2) + 1).toFixed(1)},${(height - 2 - ((y - min) / span) * (height - 4)).toFixed(1)}`).join(' ');
  const rising = up ?? v[v.length - 1] >= v[0];
  return <svg width={width} height={height} aria-hidden="true" style={{ verticalAlign: 'middle' }}><polyline points={pts} fill="none" strokeWidth="1.4" strokeLinejoin="round" style={{ stroke: rising ? 'var(--up)' : 'var(--down)' }} /></svg>;
}
