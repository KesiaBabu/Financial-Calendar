import React, { useContext, useState } from 'react';
import { IconButton, Popover, Tooltip } from '@mui/material';
import Brightness4 from '@mui/icons-material/Brightness4';
import Brightness7 from '@mui/icons-material/Brightness7';
import Refresh from '@mui/icons-material/Refresh';
import InfoOutlined from '@mui/icons-material/InfoOutlined';
import SymbolSearch from './SymbolSearch';
import { AppContext } from '../AppContext';
import { useApi } from '../hooks/useApi';
import { useColorMode } from '../colorMode';
import { useNow } from '../hooks/useNow';
import { STATUS } from '../utils/status';
import { symbolHref, hrefFor } from '../utils/hashRoute';

const KEY_MARKETS = ['US', 'UK', 'DE', 'JP', 'HK', 'IN'];

function MarketClocks() {
  const { data } = useApi('/api/market-status', { interval: 60000 });
  const list = (data?.markets || []).filter((m) => KEY_MARKETS.includes(m.region));
  return (
    <div className="pill-row" aria-label="Market sessions" title={data?.basis}>
      {list.map((m) => <span key={m.region} className="mkt"><span className="sdot" style={{ background: m.state === 'OPEN' ? 'var(--up)' : m.state === 'PRE' || m.state === 'POST' ? 'var(--accent)' : 'var(--faint)' }} />{m.region} <b style={{ color: m.state === 'OPEN' ? 'var(--up)' : 'var(--muted)' }}>{m.state}</b></span>)}
    </div>
  );
}

function Legend() {
  const [el, setEl] = useState(null);
  return (
    <>
      <Tooltip title="Data status legend"><IconButton size="small" color="inherit" aria-label="Data status legend" onClick={(e) => setEl(e.currentTarget)}><InfoOutlined fontSize="small" /></IconButton></Tooltip>
      <Popover open={!!el} anchorEl={el} onClose={() => setEl(null)} anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }} transformOrigin={{ vertical: 'top', horizontal: 'right' }}>
        <div style={{ padding: 14, maxWidth: 360, display: 'grid', gap: 9, fontSize: 12.5 }}>
          <b>How to read data labels</b>
          {Object.values(STATUS).filter((s) => s.label !== 'MIXED').map((s) => (
            <div key={s.label}><span className="badge" style={{ color: s.color }}>{s.label}</span><div style={{ marginTop: 3, opacity: .85 }}>{s.text}</div></div>
          ))}
          <div style={{ opacity: .7 }}>Hover any badge for its source, timestamps and the reason it is not live.</div>
        </div>
      </Popover>
    </>
  );
}

export default function TopBar() {
  const { tz, setTz, bump } = useContext(AppContext);
  const { mode, toggleColorMode } = useColorMode();
  const now = useNow(1000);
  const { data: health } = useApi('/api/health', { interval: 60000 });
  const d = new Date(now);
  const fh = health?.providers?.find((p) => p.id === 'finnhub');
  return (
    <header className="topbar">
      <a className="brand" href={hrefFor('dashboard')} aria-label="Dashboard"><span className="logo">FM</span><span>MARKET INTELLIGENCE<small>Global financial terminal · free data sources</small></span></a>
      <SymbolSearch onSelect={(s) => { window.location.hash = symbolHref(s); }} />
      <MarketClocks />
      <span style={{ flex: 1 }} />
      {health?.offline && <a href={hrefFor('system')} className="badge" style={{ color: 'var(--st-sim)' }}>API OFFLINE · SIMULATED</a>}
      {!health?.offline && fh && fh.key_configured === false && <a href={hrefFor('system')} className="badge" style={{ color: 'var(--st-cached)' }} title="Set FINNHUB_API_KEY in the backend .env for live US stock data">NO FINNHUB KEY</a>}
      <span className="mono muted" style={{ fontSize: 11.5 }} aria-label="Clock">
        {d.toLocaleTimeString([], { hour12: false, ...(tz === 'UTC' ? { timeZone: 'UTC' } : {}) })} {tz === 'UTC' ? 'UTC' : d.toLocaleTimeString([], { timeZoneName: 'short' }).split(' ').pop()}
      </span>
      <div className="tabs" role="group" aria-label="Time zone">
        {['local', 'UTC'].map((z) => <button key={z} className={`tab ${tz === z ? 'on' : ''}`} onClick={() => setTz(z)} aria-pressed={tz === z}>{z === 'local' ? 'Local' : 'UTC'}</button>)}
      </div>
      <Legend />
      <Tooltip title="Refresh all data now"><IconButton size="small" color="inherit" aria-label="Refresh all data" onClick={bump}><Refresh fontSize="small" /></IconButton></Tooltip>
      <Tooltip title={mode === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}><IconButton size="small" color="inherit" aria-label="Toggle theme" onClick={toggleColorMode}>{mode === 'dark' ? <Brightness7 fontSize="small" /> : <Brightness4 fontSize="small" />}</IconButton></Tooltip>
    </header>
  );
}
