import React, { useContext, useMemo, useState } from 'react';
import EventTable from './EventTable';
import { Box, IconButton, Button, Typography, Stack, Fade, useMediaQuery } from '@mui/material';
import ChevronLeft from '@mui/icons-material/ChevronLeft';
import ChevronRight from '@mui/icons-material/ChevronRight';
import TodayIcon from '@mui/icons-material/Today';
import { DatePicker } from '@mui/x-date-pickers/DatePicker';
import { startOfWeek, addDays, format, addWeeks, subWeeks, endOfWeek } from 'date-fns';
import DayCard from './DayCard';
import { useTheme } from '@mui/material/styles';
import { useApi } from '../hooks/useApi';
import { AppContext } from '../AppContext';
import { calendarTz } from '../utils/format';
import { StatusBadge } from './StatusBadge';

const CATEGORIES = ['Economic', 'Earnings', 'Dividends', 'Revenue'];

export default function WeekCalendar() {
  const [current, setCurrent] = useState(new Date());
  const [category, setCategory] = useState('Economic');
  const [hovered, setHovered] = useState(false); // hover state for the week area (floating arrows)
  const { tz } = useContext(AppContext);

  const theme = useTheme();
  const isSmall = useMediaQuery(theme.breakpoints.down('sm'));

  const selectedISO = format(current, 'yyyy-MM-dd');
  const weekStart = useMemo(() => startOfWeek(current, { weekStartsOn: 1 }), [current]);
  const weekEnd = useMemo(() => endOfWeek(current, { weekStartsOn: 1 }), [current]);
  const days = useMemo(() => Array.from({ length: 7 }).map((_, i) => addDays(weekStart, i)), [weekStart]);

  const { data: summary } = useApi(`/summary?week_start=${format(weekStart, 'yyyy-MM-dd')}&tz=${encodeURIComponent(calendarTz(tz))}`, { interval: 300000 });

  const goPrevWeek = () => setCurrent((d) => subWeeks(d, 1));
  const goNextWeek = () => setCurrent((d) => addWeeks(d, 1));
  const goToday = () => setCurrent(new Date());
  const dateRangeTitle = `${format(weekStart, 'MMM d')} — ${format(weekEnd, 'MMM d, yyyy')}`;
  const arrowSx = { position: 'absolute', top: '50%', transform: 'translateY(-50%)', bgcolor: 'var(--panel2)', border: '1px solid var(--line2)', boxShadow: 3, zIndex: 10, '&:hover': { bgcolor: 'var(--line)' } };

  return (
    <Box sx={{ p: { xs: 0.5, sm: 1 }, position: 'relative' }}>
      <Typography component="h1" variant="h5" sx={{ mb: 2, fontWeight: 700, color: 'text.primary' }}>Financial Trading Calendar</Typography>

      <Stack direction={{ xs: 'column', sm: 'row' }} alignItems={{ xs: 'flex-start', sm: 'center' }} justifyContent="space-between" spacing={2} sx={{ mb: 2, flexWrap: 'wrap' }}>
        <Stack direction="row" alignItems="center" spacing={1.5} flexWrap="wrap">
          <Button variant="outlined" startIcon={<TodayIcon />} onClick={goToday} sx={{ fontWeight: 600 }}>Today</Button>
          <DatePicker
            views={['year', 'month', 'day']}
            value={current}
            onChange={(newVal) => newVal && !Number.isNaN(newVal.getTime()) && setCurrent(newVal)}
            slotProps={{ textField: { size: 'small', sx: { width: 160 } }, actionBar: { actions: ['today'] } }}
          />
          <IconButton onClick={goPrevWeek} aria-label="Previous week"><ChevronLeft /></IconButton>
          <Typography variant="subtitle1" sx={{ fontWeight: 600, minWidth: 190, textAlign: 'center', color: 'text.primary' }}>{dateRangeTitle}</Typography>
          <IconButton onClick={goNextWeek} aria-label="Next week"><ChevronRight /></IconButton>
        </Stack>

        {/* per-category data provenance for the visible week */}
        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
          {CATEGORIES.map((c) => { const m = summary?.meta?.[c]; return m ? <span key={c} className="mkt">{c}<StatusBadge status={m.status} source={m.source} reason={m.reason} /></span> : null; })}
        </Stack>
      </Stack>

      <Box
        sx={{ position: 'relative', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1, mb: 2, '&:hover': { cursor: 'pointer' } }}
        onMouseEnter={() => setHovered(true)}
        onMouseLeave={() => setHovered(false)}
      >
        <Fade in={hovered}>
          <IconButton onClick={goPrevWeek} size="medium" aria-label="Previous week" sx={{ ...arrowSx, left: -18 }}><ChevronLeft /></IconButton>
        </Fade>

        <Box sx={{ display: 'flex', justifyContent: 'space-between', width: '100%', gap: 1, overflowX: isSmall ? 'auto' : 'visible' }}>
          {days.map((day) => {
            const iso = format(day, 'yyyy-MM-dd');
            const d = summary?.days?.find((x) => x.iso === iso);
            return <DayCard key={iso} date={day} counts={d?.counts || {}} statuses={d?.status || {}} selected={iso === selectedISO} onClick={() => setCurrent(day)} />;
          })}
        </Box>

        <Fade in={hovered}>
          <IconButton onClick={goNextWeek} size="medium" aria-label="Next week" sx={{ ...arrowSx, right: -18 }}><ChevronRight /></IconButton>
        </Fade>
      </Box>

      <Stack direction="row" spacing={1.5} sx={{ mt: 2, flexWrap: 'wrap', justifyContent: isSmall ? 'center' : 'flex-start' }} useFlexGap>
        {CATEGORIES.map((c) => {
          const isSelected = category === c;
          return (
            <Button
              key={c}
              variant={isSelected ? 'contained' : 'outlined'}
              color="inherit"
              aria-pressed={isSelected}
              onClick={() => setCategory(isSelected ? null : c)}
              sx={{ minWidth: 100, borderRadius: 3, textTransform: 'none', fontWeight: 600, transition: 'all 0.2s ease',
                backgroundColor: isSelected ? 'var(--line)' : 'transparent', '&:hover': { boxShadow: 'none', transform: 'translateY(-1px)', backgroundColor: 'var(--panel2)' } }}
            >
              {c}
            </Button>
          );
        })}
      </Stack>

      <EventTable selectedDate={selectedISO} category={category} />
    </Box>
  );
}
