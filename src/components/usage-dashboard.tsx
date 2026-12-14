'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

type Usage = { plan: string; available_credits: number; daily_consumed_credits: number; monthly_consumed_credits: number; daily_reset: string; monthly_reset: string };

export function UsageDashboard() {
  const [usage, setUsage] = useState<Usage | null>(null);
  useEffect(() => { void api<Usage>('/usage').then(setUsage).catch(() => setUsage(null)); }, []);
  if (!usage) return <div className="notice">Usage information is unavailable.</div>;
  return <section aria-label="AI usage"><h3 className="subsection-heading">AI usage</h3>
    <dl className="service-status"><dt>Plan</dt><dd>{usage.plan}</dd><dt>Available credits</dt><dd>{usage.available_credits.toLocaleString()}</dd>
      <dt>Daily consumed</dt><dd>{usage.daily_consumed_credits.toLocaleString()} · resets {usage.daily_reset}</dd>
      <dt>Monthly consumed</dt><dd>{usage.monthly_consumed_credits.toLocaleString()} · resets {usage.monthly_reset}</dd></dl>
    <div className="notice">Credits are operator-configured AI quota units. Payments are not enabled.</div></section>;
}
