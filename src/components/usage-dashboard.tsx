'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

type Usage = { plan: string; available_credits: number; daily_consumed_credits: number; monthly_consumed_credits: number; daily_limit: number; monthly_limit: number; daily_reset: string; monthly_reset: string };
type Payment = {id:string;plan:string;credits:number;status:string};

export function UsageDashboard() {
  const [usage, setUsage] = useState<Usage | null>(null), [payments, setPayments] = useState<Payment[]>([]);
  useEffect(() => { void api<Usage>('/usage').then(setUsage).catch(() => setUsage(null)); void api<{payments:Payment[]}>('/payments/history').then(result=>setPayments(result.payments)).catch(()=>setPayments([])); }, []);
  if (!usage) return <div className="notice">Usage information is unavailable.</div>;
  return <section aria-label="AI usage"><h3 className="subsection-heading">AI usage</h3>
    <dl className="service-status"><dt>Plan</dt><dd>{usage.plan}</dd><dt>Available credits</dt><dd>{usage.available_credits.toLocaleString()}</dd>
      <dt>Daily consumed</dt><dd>{usage.daily_consumed_credits.toLocaleString()} / {usage.daily_limit.toLocaleString()} · resets {usage.daily_reset}</dd>
      <dt>Monthly consumed</dt><dd>{usage.monthly_consumed_credits.toLocaleString()} / {usage.monthly_limit.toLocaleString()} · resets {usage.monthly_reset}</dd></dl>
    <div className="actions"><Link href="/pricing" className="button outline">View credit plans</Link></div><h4>Payment history</h4>{payments.length?<ul className="payment-history">{payments.slice(0,5).map(payment=><li key={payment.id}><span>{payment.plan} · {payment.credits.toLocaleString()} credits</span><span className="badge">{payment.status}</span></li>)}</ul>:<p className="muted">No payment orders yet.</p>}<div className="notice">Payments are limited to Razorpay Test Mode and credits are added only after verified capture.</div></section>;
}
