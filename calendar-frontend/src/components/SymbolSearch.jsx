import React, { useEffect, useState } from 'react';
import { Autocomplete, TextField } from '@mui/material';
import { apiGet } from '../api/client';
import { SYMBOL_RE, searchLocal } from '../utils/catalog';

export default function SymbolSearch({ onSelect, placeholder = 'Search symbol or company…', width = 260, clearOnSelect = true }) {
  const [text, setText] = useState(''); const [opts, setOpts] = useState([]);
  useEffect(() => {
    const q = text.trim();
    if (q.length < 1) { setOpts([]); return undefined; }
    setOpts(searchLocal(q));
    const t = setTimeout(async () => {
      try { const r = await apiGet(`/api/search?q=${encodeURIComponent(q)}`); if (Array.isArray(r?.data)) setOpts(r.data.slice(0, 12)); } catch { /* keep local results */ }
    }, 250);
    return () => clearTimeout(t);
  }, [text]);
  const choose = (v) => {
    const sym = (typeof v === 'string' ? v : v?.symbol || '').trim().toUpperCase();
    if (!SYMBOL_RE.test(sym)) return;
    onSelect(sym); if (clearOnSelect) { setText(''); setOpts([]); }
  };
  return (
    <Autocomplete freeSolo size="small" sx={{ width, maxWidth: '100%' }} options={opts} filterOptions={(x) => x} inputValue={text} value={null} blurOnSelect clearOnBlur={false}
      onInputChange={(_, v) => setText(v)} onChange={(_, v) => v && choose(v)}
      getOptionLabel={(o) => (typeof o === 'string' ? o : o.symbol)}
      renderOption={(props, o) => { const { key, ...rest } = props; return <li key={key} {...rest}><b style={{ minWidth: 70 }}>{o.symbol}</b><span style={{ opacity: .7, fontSize: 12, overflow: 'hidden', textOverflow: 'ellipsis' }}>{o.name}</span></li>; }}
      renderInput={(params) => <TextField {...params} placeholder={placeholder} inputProps={{ ...params.inputProps, 'aria-label': 'Search symbols', maxLength: 20 }} />} />
  );
}
