import React from 'react';
import { WatchlistContext, useWatchlistState } from './useWatchlists';

export default function WatchlistProvider({ children }) {
  const value = useWatchlistState();
  return <WatchlistContext.Provider value={value}>{children}</WatchlistContext.Provider>;
}
