import React, { Suspense, lazy, useCallback, useEffect, useMemo, useState } from 'react';
import { LocalizationProvider } from '@mui/x-date-pickers/LocalizationProvider';
import { AdapterDateFns } from '@mui/x-date-pickers/AdapterDateFns';
import { AppContext } from './AppContext';
import WatchlistProvider from './hooks/WatchlistProvider';
import TopBar from './components/TopBar';
import TickerTape from './components/TickerTape';
import SideNav from './components/SideNav';
import ErrorBoundary from './components/ErrorBoundary';
import Dashboard from './pages/Dashboard';
const Markets = lazy(() => import('./pages/Markets'));
const SymbolPage = lazy(() => import('./pages/SymbolPage'));
const CalendarPage = lazy(() => import('./pages/CalendarPage'));
const NewsPage = lazy(() => import('./pages/NewsPage'));
const WatchlistPage = lazy(() => import('./pages/WatchlistPage'));
const SystemPage = lazy(() => import('./pages/SystemPage'));
import { parseHash } from './utils/hashRoute';

function usePersisted(key, initial) {
  const [v, setV] = useState(() => { try { return localStorage.getItem(key) || initial; } catch { return initial; } });
  const set = useCallback((x) => { setV(x); try { localStorage.setItem(key, x); } catch { /* storage unavailable */ } }, [key]);
  return [v, set];
}

export default function App() {
  const [route, setRoute] = useState(parseHash);
  const [tz, setTz] = usePersisted('fmi.tz', 'local');
  const [refreshTick, setTick] = useState(0);
  useEffect(() => { const on = () => { setRoute(parseHash()); document.querySelector('.main')?.scrollTo?.(0, 0); }; window.addEventListener('hashchange', on); return () => window.removeEventListener('hashchange', on); }, []);
  const ctx = useMemo(() => ({ tz, setTz, refreshTick, bump: () => setTick((t) => t + 1) }), [tz, setTz, refreshTick]);

  let page;
  switch (route.page) {
    case 'markets': page = <Markets group={route.arg} />; break;
    case 'symbol': page = <SymbolPage symbol={route.arg} />; break;
    case 'calendar': page = <CalendarPage />; break;
    case 'news': page = <NewsPage />; break;
    case 'watchlist': page = <WatchlistPage />; break;
    case 'system': page = <SystemPage />; break;
    default: page = <Dashboard />;
  }
  return (
    <LocalizationProvider dateAdapter={AdapterDateFns}>
      <AppContext.Provider value={ctx}>
        <WatchlistProvider>
          <div className="shell">
            <TopBar />
            <TickerTape />
            <SideNav page={route.page} />
            <main className="main" id="main"><ErrorBoundary key={`${route.page}/${route.arg}`}><Suspense fallback={<div className="empty">Loading…</div>}>{page}</Suspense></ErrorBoundary></main>
          </div>
        </WatchlistProvider>
      </AppContext.Provider>
    </LocalizationProvider>
  );
}
