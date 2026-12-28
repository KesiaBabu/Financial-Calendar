import { useCallback, useContext, useEffect, useRef, useState } from 'react';
import { apiGet } from '../api/client';
import { AppContext } from '../AppContext';

/** Fetch + optional polling (paused while the tab is hidden). Keeps the previous data on screen while refreshing. */
export function useApi(path, { interval = 0, enabled = true } = {}) {
  const { refreshTick } = useContext(AppContext);
  const [state, setState] = useState({ data: null, error: null, loading: !!path && enabled, updatedAt: null });
  const alive = useRef(true);
  const reqId = useRef(0);

  const load = useCallback(async (fresh = false) => {
    if (!path || !enabled) return;
    const id = ++reqId.current;
    try {
      const data = await apiGet(path, { fresh });
      if (alive.current && id === reqId.current) setState({ data, error: null, loading: false, updatedAt: Date.now() });
    } catch (e) {
      if (e?.name === 'AbortError') return;
      if (alive.current && id === reqId.current) setState((s) => ({ ...s, error: e, loading: false }));
    }
  }, [path, enabled]);

  useEffect(() => { alive.current = true; setState((s) => ({ ...s, loading: s.data == null })); load(false); return () => { alive.current = false; }; }, [load]);
  useEffect(() => { if (refreshTick) load(true); }, [refreshTick]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!interval || !enabled || !path) return undefined;
    const t = setInterval(() => { if (!document.hidden) load(true); }, interval);
    return () => clearInterval(t);
  }, [interval, enabled, path, load]);

  return { ...state, refresh: () => load(true) };
}
