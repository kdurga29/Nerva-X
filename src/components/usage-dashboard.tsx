'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

type Usage = { plan: string; available_credits: number; daily_consumed_credits: number; monthly_consumed_credits: number; daily_limit: number; monthly_limit: number; daily_reset: string; monthly_reset: string };
type Payment = {id:string;plan:string;credits:number;status:string;is_sandbox?:boolean};
type SandboxBalance = {available_credits:number;total_credited:number};

export function UsageDashboard({compact=false}:{compact?:boolean}={}) {
  const [usage, setUsage] = useState<Usage | null>(null), [payments, setPayments] = useState<Payment[]>([]), [sandbox, setSandbox] = useState<SandboxBalance|null>(null);
  useEffect(() => { void api<Usage>('/usage').then(setUsage).catch(() => setUsage(null)); void api<{payments:Payment[]}>('/payments/history').then(result=>setPayments(result.payments)).catch(()=>setPayments([])); void api<SandboxBalance>('/payments/sandbox-balance').then(setSandbox).catch(()=>setSandbox(null)); }, []);
  if (!usage) return <div className="notice">Usage information is unavailable.</div>;
  const sandboxNotice = sandbox ? <div className="notice"><strong>Sandbox test balance</strong>: {sandbox.available_credits.toLocaleString()} credits. These test credits are isolated and cannot be used for AI requests or paid features.</div> : null;
  if(compact)return <section aria-label="Usage"><strong>Usage</strong><dl className="usage-compact"><dt>Plan</dt><dd>{usage.plan}</dd><dt>Available credits</dt><dd>{usage.available_credits.toLocaleString()}</dd><dt>Daily usage</dt><dd>{usage.daily_consumed_credits.toLocaleString()} / {usage.daily_limit.toLocaleString()}</dd><dt>Monthly usage</dt><dd>{usage.monthly_consumed_credits.toLocaleString()} / {usage.monthly_limit.toLocaleString()}</dd></dl><Link href="/profile#billing" className="text-link">Manage usage</Link></section>;
  return <section aria-label="AI usage"><h3 className="subsection-heading">AI usage</h3>{sandboxNotice}
    <dl className="service-status"><dt>Plan</dt><dd>{usage.plan}</dd><dt>Available credits</dt><dd>{usage.available_credits.toLocaleString()}</dd>
      <dt>Daily consumed</dt><dd>{usage.daily_consumed_credits.toLocaleString()} / {usage.daily_limit.toLocaleString()} · resets {usage.daily_reset}</dd>
      <dt>Monthly consumed</dt><dd>{usage.monthly_consumed_credits.toLocaleString()} / {usage.monthly_limit.toLocaleString()} · resets {usage.monthly_reset}</dd></dl>
    <div className="actions"><Link href="/pricing" className="button outline">View credit plans</Link></div><h4>Payment history</h4>{payments.length?<ul className="payment-history">{payments.slice(0,5).map(payment=><li key={payment.id}><span>{payment.plan} · {payment.credits.toLocaleString()} credits</span><span className="badge">{payment.status}</span></li>)}</ul>:<p className="muted">No payment orders yet.</p>}<div className="notice">Payments are limited to Cashfree Sandbox and credits are added only after verified capture.</div></section>;
}
