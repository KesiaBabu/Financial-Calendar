// src/EventTable.jsx
import React, { useContext, useMemo, useState } from 'react';
import { Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Paper, Typography, Box, Stack, CircularProgress, useTheme } from '@mui/material';
import { useApi } from '../hooks/useApi';
import { AppContext } from '../AppContext';
import { calendarTz } from '../utils/format';
import { DataBanner, DataFooter, StatusBadge } from './StatusBadge';
import { symbolHref } from '../utils/hashRoute';

const IMPACTS = ['High', 'Medium', 'Low'];

export default function EventTable({ selectedDate, category }) {
  const theme = useTheme();
  const { tz } = useContext(AppContext);
  const [impact, setImpact] = useState({ High: true, Medium: true, Low: true });
  const [ccy, setCcy] = useState('');
  const [text, setText] = useState('');

  const path = selectedDate && category ? `/events?day=${encodeURIComponent(selectedDate)}&category=${encodeURIComponent(category)}&tz=${encodeURIComponent(calendarTz(tz))}` : null;
  const { data, loading, error, refresh, updatedAt } = useApi(path, { interval: 300000 });
  const columns = useMemo(() => data?.columns || [], [data]);
  const all = useMemo(() => data?.data || [], [data]);
  const meta = data?.meta?.[category];
  const env = data && meta ? { status: meta.status, source: meta.source, reason: meta.reason, fetched_at: data.fetched_at || new Date().toISOString(), offline: data.offline } : null;

  const currencies = useMemo(() => [...new Set(all.map((r) => r.country).filter(Boolean))].sort(), [all]);
  const events = useMemo(() => all.filter((r) => {
    if (category === 'Economic' && r.impact && IMPACTS.includes(r.impact) && !impact[r.impact]) return false;
    if (ccy && r.country !== ccy) return false;
    if (text) { const t = text.toLowerCase(); return Object.values(r).some((v) => typeof v === 'string' && v.toLowerCase().includes(t)); }
    return true;
  }), [all, impact, ccy, text, category]);

  if (!selectedDate || !category) {
    return <Typography variant="body2" sx={{ mt: 3, textAlign: 'center', color: 'text.secondary', fontStyle: 'italic' }}>Select a category to view events</Typography>;
  }
  if (loading) return <Box sx={{ mt: 4, display: 'flex', justifyContent: 'center' }}><CircularProgress /></Box>;
  if (error && !data) {
    return <div className="empty" role="alert">Couldn’t load {category} events. <button className="btn" onClick={refresh}>Retry</button></div>;
  }

  // header → backend key  ("Estimate EPS" → estimate_eps)
  const getValue = (row, header) => {
    const key = header.toLowerCase().replace(/\s+/g, '_').replace(/[^\w_]/g, '');
    return row[key] || '-';
  };
  const renderCell = (header, value, row) => {
    if (header === 'Flag' || header === 'Country') {
      return (
        <Stack direction="row" spacing={1} alignItems="center">
          <span style={{ fontSize: '1.3rem' }}>{row.flag || '🏳️'}</span>
          <Typography variant="body2" sx={{ fontWeight: 500 }}>{row.country || ''}</Typography>
        </Stack>
      );
    }
    if (header === 'Impact') return value === '-' ? value : <span className={`chip imp-${row.impact}`}>{row.impact}</span>;
    if ((header === 'Symbol' || header === 'Company') && row.symbol && category !== 'Economic') {
      return <a href={symbolHref(row.symbol)} style={{ color: 'var(--blue)', fontWeight: header === 'Symbol' ? 700 : 500 }}>{value}</a>;
    }
    return value;
  };
  const colorFor = (header, row) => {
    const h = header.toLowerCase();
    if (h.includes('actual') && category === 'Earnings') return theme.palette.success.main;
    if (h.includes('estimate')) return theme.palette.warning.main;
    if (h.includes('surprise')) { const s = String(row.surprise || ''); return s.startsWith('-') ? theme.palette.error.main : s ? theme.palette.success.main : 'inherit'; }
    return 'inherit';
  };

  return (
    <Box sx={{ mt: 2 }}>
      <Stack direction="row" alignItems="center" spacing={1.5} flexWrap="wrap" sx={{ mb: 1.5 }}>
        <Typography variant="h6" sx={{ fontWeight: 700, color: 'primary.main', borderBottom: `2px solid ${theme.palette.primary.main}`, display: 'inline-block', pb: 0.3 }}>
          {category} Data — {selectedDate}
        </Typography>
        {env && <StatusBadge status={env.status} source={env.source} reason={env.reason} fetchedAt={env.fetched_at} />}
        <span style={{ flex: 1 }} />
        {category === 'Economic' && <div className="tabs" role="group" aria-label="Impact filter">{IMPACTS.map((k) => <button key={k} className={`tab ${impact[k] ? 'on' : ''}`} aria-pressed={impact[k]} onClick={() => setImpact((s) => ({ ...s, [k]: !s[k] }))}>{k}</button>)}</div>}
        {currencies.length > 1 && <select className="input" aria-label="Filter by country" value={ccy} onChange={(e) => setCcy(e.target.value)}><option value="">All countries</option>{currencies.map((c) => <option key={c}>{c}</option>)}</select>}
        <input className="input" placeholder="Filter…" aria-label="Filter events" value={text} onChange={(e) => setText(e.target.value)} style={{ width: 130 }} maxLength={40} />
      </Stack>

      <Paper sx={{ borderRadius: 2, overflow: 'hidden', border: '1px solid var(--line)', bgcolor: 'var(--panel)' }} elevation={0}>
        <DataBanner env={env} />
        {!events.length ? (
          <Typography variant="body2" sx={{ p: 3, textAlign: 'center', color: 'text.secondary', fontStyle: 'italic' }}>
            {all.length ? 'No events match the current filters.' : `No ${category} data available for ${selectedDate}`}
          </Typography>
        ) : (
          <TableContainer sx={{ maxHeight: 560 }}>
            <Table stickyHeader size="small" sx={{ minWidth: 800 }}>
              <TableHead>
                <TableRow>
                  {columns.map((header) => (
                    <TableCell key={header} sx={{ fontWeight: 700, whiteSpace: 'nowrap', fontSize: '0.78rem', textTransform: 'uppercase', letterSpacing: '.05em', bgcolor: 'var(--panel2)', borderBottom: '1px solid var(--line)' }}>{header}</TableCell>
                  ))}
                  <TableCell sx={{ fontWeight: 700, fontSize: '0.78rem', bgcolor: 'var(--panel2)', borderBottom: '1px solid var(--line)' }}>STATUS</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {events.map((row, idx) => (
                  <TableRow key={idx} hover sx={{ '&:hover': { backgroundColor: 'var(--panel2)' } }}>
                    {columns.map((header) => (
                      <TableCell key={header} className={['Time', 'Actual', 'Forecast', 'Prior', 'Estimate EPS', 'Actual EPS', 'Surprise'].includes(header) ? 'mono' : ''} sx={{ fontWeight: 500, whiteSpace: 'nowrap', borderBottom: '1px solid var(--line)', color: colorFor(header, row) }}>
                        {renderCell(header, getValue(row, header), row)}
                      </TableCell>
                    ))}
                    <TableCell sx={{ borderBottom: '1px solid var(--line)' }}><StatusBadge status={row.status} source={row.source} asOf={row.as_of} reason={row.reason} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        )}
        {env && <DataFooter env={env} updatedAt={updatedAt} />}
      </Paper>
    </Box>
  );
}
