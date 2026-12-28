export function sma(candles, n) {
  const out = []; let sum = 0;
  candles.forEach((c, i) => {
    sum += c.close;
    if (i >= n) sum -= candles[i - n].close;
    if (i >= n - 1) out.push({ time: c.time, value: sum / n });
  });
  return out;
}
export function ema(candles, n) {
  const k = 2 / (n + 1); const out = []; let prev;
  candles.forEach((c, i) => {
    prev = i === 0 ? c.close : c.close * k + prev * (1 - k);
    if (i >= n - 1) out.push({ time: c.time, value: prev });
  });
  return out;
}
// Convert API candles -> lightweight-charts format; strictly ascending unique times are required by the library.
export function toSeries(raw = []) {
  const seen = new Set(); const out = [];
  for (const c of [...raw].sort((a, b) => a.t - b.t)) {
    if (seen.has(c.t) || ![c.o, c.h, c.l, c.c].every(Number.isFinite)) continue;
    seen.add(c.t);
    out.push({ time: c.t, open: c.o, high: c.h, low: c.l, close: c.c, volume: c.v || 0 });
  }
  return out;
}
