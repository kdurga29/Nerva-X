'use client';

import Link from 'next/link';
import {useState} from 'react';
import {useAuthSession} from './auth-session';
import {api} from '@/lib/api';

export function AccountDeletionRequest() {
  const {user, pending} = useAuthSession();
  const [confirmation, setConfirmation] = useState('');
  const [reason, setReason] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit() {
    if (confirmation !== 'DELETE') return;
    setBusy(true); setMessage('');
    try {
      await api('/auth/deletion-request', {confirmation, reason: reason.trim() || undefined});
      setMessage('Your request was recorded for operator review. No account or project records were deleted automatically.');
      setConfirmation(''); setReason('');
    } catch (error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  }
  if (pending) return <div className="notice">Checking your session…</div>;
  if (!user) return <div className="notice">Sign in before submitting an account-deletion request. <Link className="text-link" href="/login">Sign in to Nerva X</Link>.</div>;
  return <div className="deletion-request panel"><p className="product-category">Authenticated request</p><h2>Request account deletion</h2><p>This creates a review request for the signed-in account. It does not immediately delete users, projects, snapshots, analyses, credits or payment records.</p><label>Type DELETE to confirm<input value={confirmation} onChange={event => setConfirmation(event.target.value)} autoComplete="off"/></label><label>Optional context<textarea value={reason} onChange={event => setReason(event.target.value)} maxLength={2000} placeholder="Tell the operator anything needed to review the request."/></label><button className="button" disabled={busy || confirmation !== 'DELETE'} onClick={() => void submit()}>{busy ? 'Submitting…' : 'Submit deletion request'}</button>{message && <p className="workspace-status" role="status">{message}</p>}</div>;
}
