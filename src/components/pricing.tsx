'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Check, CreditCard, ShieldCheck } from 'lucide-react';
import { api } from '@/lib/api';
import { useAuthSession } from './auth-session';
import { Button } from './ui/button';

type Plan = { id: 'starter'|'pro'; label: string; amount_paise: number; credits: number };
type PlansResponse = { enabled: boolean; mode: string; currency: string; plans: Plan[] };
type RazorpaySuccess = { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string };
declare global { interface Window { Razorpay?: new (options: Record<string, unknown>) => { open:()=>void; on:(event:string, handler:(response: {error?:{description?:string}})=>void)=>void }; } }

export function Pricing(){
 const {user,pending}=useAuthSession();
 const [config,setConfig]=useState<PlansResponse|null>(null),[busy,setBusy]=useState(''),[message,setMessage]=useState('');
 useEffect(()=>{void api<PlansResponse>('/payments/plans').then(setConfig).catch(()=>setMessage('Pricing is temporarily unavailable.'));},[]);
 useEffect(()=>{if(document.querySelector('script[data-razorpay]'))return;const script=document.createElement('script');script.src='https://checkout.razorpay.com/v1/checkout.js';script.async=true;script.dataset.razorpay='true';document.head.appendChild(script);},[]);
 async function checkout(plan:Plan){
  if(!user){setMessage('Sign in before purchasing credits.');return;}
  if(!config?.enabled){setMessage('Razorpay Test Mode is disabled by the operator.');return;}
  setBusy(plan.id);setMessage('Creating a secure test order…');
  try{
   const order=await api<{key_id:string;razorpay_order_id:string;amount_paise:number;currency:string}>('/payments/orders',{plan:plan.id,idempotency_key:crypto.randomUUID()});
   if(!window.Razorpay)throw Error('Razorpay Checkout is still loading. Retry shortly.');
   const checkoutWindow=new window.Razorpay({key:order.key_id,amount:order.amount_paise,currency:order.currency,name:'Nerva X',description:`${plan.label} AI credits`,order_id:order.razorpay_order_id,handler:async(response:RazorpaySuccess)=>{setMessage('Verifying payment…');try{await api('/payments/verify',response);setMessage('Payment captured. Credits were added safely.');}catch(error){setMessage((error as Error).message);}},modal:{ondismiss:()=>{void api('/payments/cancel',{razorpay_order_id:order.razorpay_order_id}).catch(()=>{});setMessage('Payment cancelled. No credits were allocated.');}}});
   checkoutWindow.on('payment.failed',response=>setMessage(response.error?.description||'Payment failed. No credits were allocated.'));checkoutWindow.open();
  }catch(error){setMessage((error as Error).message);}finally{setBusy('');}
 }
 const fallback=[{id:'starter' as const,label:'Starter',amount_paise:19900,credits:300},{id:'pro' as const,label:'Pro',amount_paise:49900,credits:1000}];
 return <div className="pricing-page"><div className="page-intro"><span className="eyebrow">AI USAGE</span><h1 className="page-title">Choose the room to <em>ship.</em></h1><p>Free daily credits for exploration, with optional one-time Test Mode credit packs when you need more analysis capacity.</p></div><div className="pricing-grid">{(config?.plans||fallback).map(plan=><article className="pricing-card panel" key={plan.id}><span className="product-category">{plan.id==='pro'?'MOST CAPACITY':'QUICK START'}</span><h2>{plan.label}</h2><p className="pricing-amount">₹{Math.round(plan.amount_paise/100).toLocaleString('en-IN')}</p><p>{plan.credits.toLocaleString()} AI credits</p><ul><li><Check size={15}/> Source-grounded analysis</li><li><Check size={15}/> Credits allocated after capture</li><li><Check size={15}/> No automatic renewal</li></ul><Button disabled={Boolean(busy)||pending} onClick={()=>void checkout(plan)}><CreditCard size={16}/>{busy===plan.id?'Opening checkout…':user?'Buy in Test Mode':'Sign in to buy'}</Button></article>)}</div><div className="notice pricing-note"><ShieldCheck size={18}/><span><strong>Secure by design.</strong> Razorpay credentials stay on the backend. Signatures, capture status, webhook events and credit allocation are verified server-side and idempotently.</span></div>{message&&<p className="workspace-status" role="status">{message}</p>}{!user&&<p className="muted">Already have an account? <Link href="/login" className="text-link">Sign in</Link>.</p>}<p className="muted">Payments are currently limited to Razorpay Test Mode and are not real charges.</p></div>;
}
