import React from 'react';
import Dashboard from '@mui/icons-material/Dashboard';
import ShowChart from '@mui/icons-material/ShowChart';
import CalendarMonth from '@mui/icons-material/CalendarMonth';
import Newspaper from '@mui/icons-material/Newspaper';
import Star from '@mui/icons-material/Star';
import MonitorHeart from '@mui/icons-material/MonitorHeart';
import { hrefFor } from '../utils/hashRoute';

const ITEMS = [['dashboard', 'Home', Dashboard], ['markets', 'Markets', ShowChart], ['calendar', 'Calendar', CalendarMonth], ['news', 'News', Newspaper], ['watchlist', 'Watch', Star], ['system', 'Status', MonitorHeart]];

export default function SideNav({ page }) {
  const active = page === 'symbol' ? 'markets' : page;
  return (
    <nav className="nav" aria-label="Main">
      {ITEMS.map(([id, label, icon]) => (
        <a key={id} href={hrefFor(id)} className={active === id ? 'active' : ''} aria-current={active === id ? 'page' : undefined}>{React.createElement(icon, { fontSize: 'small' })}{label}</a>
      ))}
    </nav>
  );
}
