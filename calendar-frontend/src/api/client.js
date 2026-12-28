import { offlineResponse } from './offlineSim';

export const API_BASE = (import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? 'http://localhost:8000' : '')).replace(/\/$/, '');

export class ApiError extends Error { constructor(status, msg) { super(msg); this.status = status; } }

const inflight = new Map(); // de-duplicate identical concurrent GETs (several panels often need the same data)
const recent = new Map();

async function rawGet(path, signal) {
  let res;
  try { res = await fetch(`${API_BASE}${path}`, { signal, headers: { Accept: 'application/json' } }); } catch (e) {
    if (e?.name === 'AbortError') throw e;
    const sim = offlineResponse(path, e?.message || 'network error');
    if (sim) return sim;
    throw e;
  }
  if (res.status >= 400 && res.status < 500 && res.status !== 429) throw new ApiError(res.status, `Request rejected (${res.status})`);
  if (!res.ok) {
    const sim = offlineResponse(path, `HTTP ${res.status}`);
    if (sim) return sim;
    throw new ApiError(res.status, `Server error (${res.status})`);
  }
  try { return await res.json(); } catch {
    const sim = offlineResponse(path, 'invalid response');
    if (sim) return sim;
    throw new ApiError(502, 'Invalid response');
  }
}

export function apiGet(path, { signal, fresh = false } = {}) {
  const now = Date.now();
  const hit = recent.get(path);
  if (!fresh && hit && now - hit.t < 1500) return Promise.resolve(hit.v);
  if (!fresh && inflight.has(path)) return inflight.get(path);
  const p = rawGet(path, signal).then((v) => { recent.set(path, { t: Date.now(), v }); return v; }).finally(() => inflight.delete(path));
  inflight.set(path, p);
  return p;
}
export const _resetApiCache = () => { inflight.clear(); recent.clear(); };
