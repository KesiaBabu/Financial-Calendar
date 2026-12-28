// Single source of truth for the data-status vocabulary shown everywhere in the UI.
export const STATUS = {
  LIVE: { label: 'LIVE', color: 'var(--st-live)', text: 'Real-time data fetched just now from a provider with a fresh trade timestamp.' },
  DELAYED: { label: 'DELAYED', color: 'var(--st-delayed)', text: 'Fetched just now, but the feed is delayed (≈15 min), end-of-day, or the market is closed.' },
  CACHED: { label: 'CACHED', color: 'var(--st-cached)', text: 'Providers are failing right now. This is the last good copy held by our server. It is NOT current.' },
  SIMULATED: { label: 'SIMULATED', color: 'var(--st-sim)', text: 'SIMULATED DATA – NOT LIVE. Generated locally because live data could not be obtained.' },
  UNAVAILABLE: { label: 'UNAVAILABLE', color: 'var(--st-na)', text: 'No data could be obtained and we refuse to invent a value.' },
  MIXED: { label: 'MIXED', color: 'var(--st-mixed)', text: 'This view combines items with different data statuses. Check each row.' },
};
export const NON_LIVE = ['SIMULATED', 'CACHED', 'UNAVAILABLE', 'MIXED'];
export const statusOf = (s) => STATUS[s] || STATUS.UNAVAILABLE;
