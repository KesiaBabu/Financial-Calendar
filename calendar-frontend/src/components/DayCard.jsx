// src/DayCard.jsx
import React from 'react';
import { Paper, Typography, Stack, Box, Divider, useTheme } from '@mui/material';
import { format } from 'date-fns';

const SHORT = { SIMULATED: 'SIM', CACHED: 'CACHE', UNAVAILABLE: 'N/A' };

export default function DayCard({ date, counts = {}, statuses = {}, selected = false, onClick = () => {} }) {
  const theme = useTheme();
  const dayName = format(date, 'EEE');
  const dayNum = format(date, 'd');
  const isToday = format(date, 'yyyy-MM-dd') === format(new Date(), 'yyyy-MM-dd');
  const categories = ['Economic', 'Earnings', 'Dividends', 'Revenue'];
  const isDark = theme.palette.mode === 'dark';
  // worst status on the day decides the marker shown in the header
  const worst = ['UNAVAILABLE', 'SIMULATED', 'CACHED'].find((s) => Object.values(statuses).includes(s));

  return (
    <Paper
      onClick={onClick}
      elevation={0}
      role="button"
      tabIndex={0}
      aria-pressed={selected}
      aria-label={`${format(date, 'EEEE d MMMM')}${worst ? ` (${worst.toLowerCase()} data)` : ''}`}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onClick(); } }}
      sx={{
        flex: '1 1 calc(14.2% - 8px)', minWidth: 0, p: 1.25, borderRadius: 2,
        border: `1px solid ${selected ? theme.palette.primary.main : 'var(--line)'}`, cursor: 'pointer',
        backgroundColor: selected ? 'var(--panel2)' : 'var(--panel)',
        transition: 'background-color 0.2s ease, border-color 0.2s ease, transform .15s',
        '&:hover': { backgroundColor: 'var(--panel2)', transform: 'translateY(-1px)' },
      }}
    >
      <Stack spacing={1}>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 0.5 }}>
          <Typography variant="subtitle2" sx={{ fontWeight: 700, color: isToday ? 'primary.main' : 'text.primary', whiteSpace: 'nowrap' }}>
            {dayName} {dayNum}
          </Typography>
          {isToday && (
            <Box sx={{ fontSize: '0.6rem', bgcolor: 'primary.main', color: 'primary.contrastText', px: 0.7, borderRadius: 1, textTransform: 'uppercase', fontWeight: 700 }}>Today</Box>
          )}
        </Box>
        <Divider sx={{ opacity: isDark ? 0.2 : 0.5 }} />
        <Box>
          {categories.map((label) => (
            <Box key={label} sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', py: 0.25 }}>
              <Typography variant="caption" sx={{ color: counts[label] ? 'text.primary' : 'text.disabled', fontWeight: 500 }}>{label}</Typography>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
                {SHORT[statuses[label]] && (
                  <Box component="span" title={`${label}: ${statuses[label].toLowerCase()} data`} sx={{ fontSize: '0.55rem', fontWeight: 800, letterSpacing: '.04em', color: `var(--st-${statuses[label] === 'CACHED' ? 'cached' : statuses[label] === 'SIMULATED' ? 'sim' : 'na'})` }}>{SHORT[statuses[label]]}</Box>
                )}
                <Typography variant="caption" className="mono" sx={{ fontWeight: 700, color: counts[label] ? 'text.primary' : 'text.disabled' }}>{counts[label] || 0}</Typography>
              </Box>
            </Box>
          ))}
        </Box>
      </Stack>
    </Paper>
  );
}
