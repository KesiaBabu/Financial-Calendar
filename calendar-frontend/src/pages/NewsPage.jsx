import React, { useEffect, useState } from 'react';
import NewsFeed from '../components/panels/NewsFeed';
import { SYMBOL_RE } from '../utils/catalog';

export default function NewsPage() {
  const [text, setText] = useState(''); const [q, setQ] = useState(''); const [sym, setSym] = useState(''); const [symOk, setSymOk] = useState('');
  useEffect(() => { const t = setTimeout(() => setQ(text.trim()), 350); return () => clearTimeout(t); }, [text]);
  useEffect(() => { const s = sym.trim().toUpperCase(); const t = setTimeout(() => setSymOk(SYMBOL_RE.test(s) ? s : ''), 350); return () => clearTimeout(t); }, [sym]);
  return (
    <div>
      <div style={{ display: 'flex', gap: 8, marginBottom: 10, flexWrap: 'wrap' }}>
        <input className="input" placeholder="Search headlines…" aria-label="Search headlines" value={text} onChange={(e) => setText(e.target.value)} style={{ width: 260 }} maxLength={60} />
        <input className="input" placeholder="Company news by symbol (e.g. AAPL)" aria-label="Filter by symbol" value={sym} onChange={(e) => setSym(e.target.value)} style={{ width: 260 }} maxLength={15} />
        {sym && !symOk && <span className="down" role="alert" style={{ alignSelf: 'center' }}>Invalid symbol</span>}
      </div>
      <NewsFeed key={`${symOk}`} title={symOk ? `${symOk} news` : 'Financial news'} symbol={symOk || undefined} query={q || undefined} limit={50} tabs />
    </div>
  );
}
