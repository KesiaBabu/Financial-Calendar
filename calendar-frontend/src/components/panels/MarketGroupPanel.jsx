import React from 'react';
import Panel from '../Panel';
import QuoteTable from '../QuoteTable';
import { useApi } from '../../hooks/useApi';

export default function MarketGroupPanel({ title, group, cols = ['last', 'pct', 'spark'], limit, className = '', actions }) {
  const { data: env, loading, error, refresh, updatedAt } = useApi(`/api/markets/${group}`, { interval: 60000 });
  const rows = (env?.data || []).slice(0, limit || 999);
  return (
    <Panel title={title} env={env} loading={loading} error={error} onRetry={refresh} updatedAt={updatedAt} className={className} actions={actions}>
      <QuoteTable quotes={rows} cols={cols} dense />
    </Panel>
  );
}
