import '@testing-library/jest-dom/vitest';
import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';

afterEach(() => { cleanup(); localStorage.clear(); window.location.hash = ''; });

window.matchMedia = window.matchMedia || ((q) => ({ matches: false, media: q, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {}, dispatchEvent() { return false; } }));
window.ResizeObserver = window.ResizeObserver || class { observe() {} unobserve() {} disconnect() {} };
Element.prototype.scrollTo = Element.prototype.scrollTo || (() => {});

// jsdom has no canvas: replace the charting library with a recorder so we can assert what the app feeds it.
vi.mock('lightweight-charts', () => {
  const series = () => ({ setData: vi.fn(), applyOptions: vi.fn() });
  const chart = () => ({
    addSeries: vi.fn(() => series()), removeSeries: vi.fn(), applyOptions: vi.fn(), remove: vi.fn(), subscribeCrosshairMove: vi.fn(),
    priceScale: () => ({ applyOptions: vi.fn() }), timeScale: () => ({ fitContent: vi.fn(), getVisibleLogicalRange: () => null, setVisibleLogicalRange: vi.fn() }),
  });
  return { createChart: vi.fn(chart), CandlestickSeries: 'candles', LineSeries: 'line', AreaSeries: 'area', HistogramSeries: 'hist', CrosshairMode: { Normal: 0 } };
});
