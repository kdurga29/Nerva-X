'use client';

import Link from 'next/link';
import {useEffect,useRef,useState} from 'react';
import {X} from 'lucide-react';
import {useAuthSession} from './auth-session';
import {api} from '@/lib/api';

export function AccountDeletionRequest(){
 const {user,pending}=useAuthSession();const [open,setOpen]=useState(false),[confirmation,setConfirmation]=useState(''),[reason,setReason]=useState(''),[message,setMessage]=useState(''),[busy,setBusy]=useState(false),[holding,setHolding]=useState(false);const holdTimer=useRef<ReturnType<typeof setTimeout>|null>(null),confirmationRef=useRef<HTMLInputElement>(null);useEffect(()=>{if(open)requestAnimationFrame(()=>confirmationRef.current?.focus());},[open]);
 async function submit(){if(confirmation!=='DELETE')return;setBusy(true);setMessage('');try{await api('/auth/deletion-request',{confirmation,reason:reason.trim()||undefined});setMessage('Your request was recorded for operator review. No records were deleted automatically.');setConfirmation('');setReason('');}catch(error){setMessage((error as Error).message);}finally{setBusy(false);}}
 if(pending)return <span className="muted">Checking your session…</span>;
 if(!user)return <Link className="text-link" href="/login">Sign in to request deletion</Link>;
 function startHold(){if(busy||confirmation!=='DELETE')return;setHolding(true);holdTimer.current=setTimeout(()=>{setHolding(false);void submit();},900);}
 function cancelHold(){if(holdTimer.current)clearTimeout(holdTimer.current);holdTimer.current=null;setHolding(false);}
 return <><button type="button" className="button deletion-trigger" onClick={()=>{setMessage('');setOpen(true);}}>Request account deletion</button>{open&&<div className="deletion-dialog-backdrop"><dialog className="deletion-dialog" open aria-labelledby="deletion-title"><button type="button" className="dialog-close" aria-label="Close deletion dialog" onClick={()=>setOpen(false)}><X size={18}/></button><p className="eyebrow">DESTRUCTIVE ACTION</p><h2 id="deletion-title">Request account deletion</h2><p>This submits an authenticated request for operator review. It does not immediately delete your account, projects, snapshots, analyses, credits or payment records.</p><label>Type DELETE to confirm<input ref={confirmationRef} value={confirmation} onChange={event=>setConfirmation(event.target.value)} autoComplete="off"/></label><label>Optional context<textarea value={reason} onChange={event=>setReason(event.target.value)} maxLength={2000} placeholder="Add context for the review request."/></label><div className="dialog-actions"><button type="button" className="button outline" onClick={()=>setOpen(false)}>Cancel</button><button type="button" className="button destructive-button" disabled={busy||confirmation!=='DELETE'} onPointerDown={startHold} onPointerUp={cancelHold} onPointerLeave={cancelHold} onKeyDown={event=>{if(event.key==='Enter'&&confirmation==='DELETE'){event.preventDefault();void submit();}}}>{busy?'Submitting…':holding?'Keep holding…':'Hold to submit'}</button></div><p className="muted deletion-confirmation-hint">Hold for 0.9 seconds, or type DELETE and press Enter for keyboard confirmation.</p>{message&&<p className="workspace-status" role="status">{message}</p>}</dialog></div>}</>;
}
