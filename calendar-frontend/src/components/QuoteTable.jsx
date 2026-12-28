import React, { useEffect, useMemo, useRef, useState } from 'react';
import { fmtNum, fmtPct, fmtPrice, fmtChange, fmtCompact, dir, isNum } from '../utils/format';
import { symbolHref } from '../utils/hashRoute';
import { StatusDot, ValueTag } from './StatusBadge';
import Sparkline from './Sparkline';

function PriceCell({ q }) {
  const prev = useRef(q.price); const [flash, setFlash] = useState('');
  useEffect(() => {
    if (isNum(prev.current) && isNum(q.price) && q.price !== prev.current) {
      setFlash(q.price > prev.current ? 'flash-up' : 'flash-down');
      const t = setTimeout(() => setFlash(''), 900); prev.current = q.price; return () => clearTimeout(t);
    }
    prev.current = q.price; return undefined;
  }, [q.price]);
  return <td className={`num ${flash}`} style={{ fontWeight: 600 }}>{fmtPrice(q)}<ValueTag status={q.status} /></td>;
}

function RangeBar({ q }) {
  if (![q.low, q.high, q.price].every(isNum) || q.high <= q.low) return <span className="muted">—</span>;
  const pos = Math.min(100, Math.max(0, ((q.price - q.low) / (q.high - q.low)) * 100));
  return <span className="rangebar" title={`Day range ${fmtNum(q.low)} – ${fmtNum(q.high)}`}><i style={{ left: `${pos}%` }} /></span>;
}

const COLS = {
  last: { h: 'Last', get: (q) => q.price },
  chg: { h: 'Chg', get: (q) => q.change },
  pct: { h: 'Chg %', get: (q) => q.change_pct },
  range: { h: 'Day range', get: (q) => (isNum(q.high) && q.high > q.low ? (q.price - q.low) / (q.high - q.low) : null) },
  spark: { h: 'Trend', get: () => null },
  vol: { h: 'Volume', get: (q) => q.volume },
  mcap: { h: 'Mkt cap', get: (q) => q.market_cap },
};

export default function QuoteTable({ quotes = [], cols = ['last', 'chg', 'pct', 'range', 'spark'], onRemove, dense = false, showName = true, empty = 'No symbols' }) {
  const [sort, setSort] = useState(null);
  const rows = useMemo(() => {
    if (!sort) return quotes;
    const f = sort.key === 'sym' ? (q) => q.symbol : COLS[sort.key].get;
    return [...quotes].sort((a, b) => { const x = f(a); const y = f(b); if (x == null) return 1; if (y == null) return -1; return (x > y ? 1 : x < y ? -1 : 0) * (sort.asc ? 1 : -1); });
  }, [quotes, sort]);
  if (!quotes.length) return <div className="empty">{empty}</div>;
  const th = (key, label) => (
    <th key={key} onClick={() => setSort((s) => (s?.key === key ? { key, asc: !s.asc } : { key, asc: key === 'sym' }))} aria-sort={sort?.key === key ? (sort.asc ? 'ascending' : 'descending') : 'none'}>
      {label}{sort?.key === key ? (sort.asc ? ' ▲' : ' ▼') : ''}
    </th>
  );
  return (
    <table className="tbl" style={dense ? { fontSize: 12 } : undefined}>
      <thead><tr>{th('sym', 'Symbol')}{cols.map((c) => th(c, COLS[c].h))}<th style={{ cursor: 'default' }} aria-label="status" />{onRemove && <th style={{ cursor: 'default' }} aria-label="remove" />}</tr></thead>
      <tbody>
        {rows.map((q) => {
          const d = dir(q.change_pct);
          return (
            <tr key={q.symbol} className="row" tabIndex={0} onClick={() => { window.location.hash = symbolHref(q.symbol); }}
              onKeyDown={(e) => { if (e.key === 'Enter') window.location.hash = symbolHref(q.symbol); }}>
              <td><div className="sym">{q.symbol}</div>{showName && <div className="nm">{q.name}</div>}</td>
              {cols.map((c) => {
                if (c === 'last') return <PriceCell key={c} q={q} />;
                if (c === 'chg') return <td key={c} className={`num ${d}`}>{fmtChange(q)}</td>;
                if (c === 'pct') return <td key={c} className={`num ${d}`}>{fmtPct(q.change_pct)}</td>;
                if (c === 'range') return <td key={c}><RangeBar q={q} /></td>;
                if (c === 'spark') return <td key={c}>{q.spark?.length > 1 ? <Sparkline values={q.spark} up={isNum(q.change_pct) ? q.change_pct >= 0 : undefined} /> : <RangeBar q={q} />}</td>;
                if (c === 'vol') return <td key={c} className="num muted">{fmtCompact(q.volume)}</td>;
                return <td key={c} className="num muted">{fmtCompact(q.market_cap)}</td>;
              })}
              <td style={{ width: 16 }}><StatusDot status={q.status} reason={q.reason} source={q.source} /></td>
              {onRemove && <td style={{ width: 24 }}><button className="btn" aria-label={`Remove ${q.symbol}`} onClick={(e) => { e.stopPropagation(); onRemove(q.symbol); }}>×</button></td>}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
