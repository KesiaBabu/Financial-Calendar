import React, { useState } from 'react';
import PriceChart from '../components/PriceChart';
import MarketGroupPanel from '../components/panels/MarketGroupPanel';
import MoversPanel from '../components/panels/MoversPanel';
import NewsFeed from '../components/panels/NewsFeed';
import { EconomicPanel, EarningsPanel } from '../components/panels/EventsMini';
import WatchlistView from '../components/panels/WatchlistView';
import { nameOf } from '../utils/catalog';
import { symbolHref } from '../utils/hashRoute';

const QUICK = ['^GSPC', '^IXIC', '^FTSE', '^N225', 'BTC-USD', 'EURUSD=X', 'GC=F', 'AAPL'];

export default function Dashboard() {
  const [sym, setSym] = useState('^GSPC');
  return (
    <div className="grid">
      <div className="c8" style={{ display: 'flex', flexDirection: 'column', gap: 6, minHeight: 470, minWidth: 0 }}>
        <PriceChart symbol={sym} title={`${nameOf(sym)} · ${sym}`} height={340} actions={<a className="btn" href={symbolHref(sym)}>Open ↗</a>}
          key={sym} />
        <div className="tabs" role="group" aria-label="Quick chart symbols">
          {QUICK.map((s) => <button key={s} className={`tab ${sym === s ? 'on' : ''}`} onClick={() => setSym(s)}>{s.replace('=X', '').replace('=F', '')}</button>)}
        </div>
      </div>
      <WatchlistView className="c4" />
      <MarketGroupPanel className="c4" title="Global indices" group="indices" cols={['last', 'pct', 'spark']} />
      <MoversPanel className="c4" />
      <NewsFeed className="c4" title="Market news" limit={15} tabs />
      <EconomicPanel className="c4" />
      <EarningsPanel className="c4" />
      <MarketGroupPanel className="c4" title="Cryptocurrencies" group="crypto" limit={8} />
      <MarketGroupPanel className="c4" title="Forex" group="forex" limit={8} />
      <MarketGroupPanel className="c4" title="Commodities" group="commodities" limit={8} />
    </div>
  );
}
