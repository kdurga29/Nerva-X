'use client';

import Link from 'next/link';
import {useEffect,useState} from 'react';
import {Check,CreditCard,ShieldCheck} from 'lucide-react';
import {load} from '@cashfreepayments/cashfree-js';
import {api} from '@/lib/api';
import {useAuthSession} from './auth-session';
import {Button} from './ui/button';
import {trackAnalyticsEvent} from './analytics-consent';

type Plan={id:'starter'|'pro';label:string;amount_paise:number;credits:number};
type PlansResponse={enabled:boolean;mode:string;currency:string;plans:Plan[]};
type AccessResponse={enabled:boolean;mode:string;environment:string;allowed:boolean};
function timeout<T>(promise:Promise<T>,message:string,milliseconds=30000){return Promise.race([promise,new Promise<T>((_,reject)=>setTimeout(()=>reject(new Error(message)),milliseconds))]);}

export function Pricing(){
 const {user,pending}=useAuthSession();
 const [config,setConfig]=useState<PlansResponse|null>(null),[access,setAccess]=useState<AccessResponse|null>(null),[busy,setBusy]=useState(''),[message,setMessage]=useState('');
 useEffect(()=>{void api<PlansResponse>('/payments/plans').then(setConfig).catch(()=>setMessage('Pricing is temporarily unavailable.'));},[]);
 useEffect(()=>{if(user)void api<AccessResponse>('/payments/access').then(setAccess).catch(()=>setAccess(null));else setAccess(null);},[user]);
 async function checkout(plan:Plan){
  if(!user){setMessage('Sign in before purchasing credits.');return;}
  if(!config?.enabled){setMessage('Cashfree Sandbox payments are disabled by the operator.');return;}
  if(!access?.allowed){setMessage('Cashfree Sandbox access is restricted to approved test accounts.');return;}
  setBusy(plan.id);setMessage('Creating a secure sandbox order…');
  try{
   const order=await api<{cashfree_order_id:string;payment_session_id:string}>('/payments/orders',{plan:plan.id,idempotency_key:crypto.randomUUID()});
   trackAnalyticsEvent('begin_checkout');
   const cashfree=await timeout(load({mode:'sandbox'}),'Cashfree Checkout could not load. Retry shortly.');
   if(!cashfree)throw Error('Cashfree Checkout is still loading. Retry shortly.');
   const result=await timeout(cashfree.checkout({paymentSessionId:order.payment_session_id,redirectTarget:'_modal'}),'Cashfree Checkout timed out. No credits were allocated.');
   if(result?.error){await api('/payments/cancel',{cashfree_order_id:order.cashfree_order_id}).catch(()=>{});setMessage('Payment was not completed. No credits were allocated.');return;}
   setMessage('Verifying payment…');
   const verified=await api<{status:string;allocated:boolean;is_sandbox?:boolean;amount_paise?:number;currency?:string}>('/payments/verify',{cashfree_order_id:order.cashfree_order_id});
   if(verified.status==='captured'&&!verified.is_sandbox)trackAnalyticsEvent('purchase',{currency:verified.currency||'INR',value:(verified.amount_paise||0)/100},`purchase:${order.cashfree_order_id}`);
   setMessage(verified.status==='captured'?'Payment captured. Credits were added safely.':`Payment status: ${verified.status}. No credits were allocated.`);
  }catch(error){setMessage((error as Error).message);}finally{setBusy('');}
 }
 const fallback=[{id:'starter' as const,label:'Starter',amount_paise:19900,credits:300},{id:'pro' as const,label:'Pro',amount_paise:49900,credits:1000}];
 const plans=config?.plans||fallback;
 return <div className="pricing-page"><div className="page-intro"><span className="eyebrow">NERVA X PLANS</span><h1 className="page-title">Upgrade your plan</h1><p>Choose the credit capacity you need for your next analysis.</p></div>
  <div className="pricing-grid"><article className="pricing-card panel"><h2>Free</h2><p className="pricing-amount">₹0</p><p className="pricing-credits">5 AI credits per day</p><ul><li><Check size={18}/> Source-grounded analysis</li><li><Check size={18}/> Static dependency evidence</li><li><Check size={18}/> No payment required</li></ul><Button asChild variant="outline"><Link href={user?'/workspace':'/register'}>{user?'View workspace':'Get started'}</Link></Button></article>{plans.map(plan=><article className="pricing-card panel" key={plan.id}><h2>{plan.label}</h2><p className="pricing-amount">₹{Math.round(plan.amount_paise/100).toLocaleString('en-IN')}</p><p className="pricing-credits">{plan.credits.toLocaleString()} AI credits</p><ul><li><Check size={18}/> Source-grounded analysis</li><li><Check size={18}/> Credits allocated after capture</li><li><Check size={18}/> No automatic renewal</li></ul><Button disabled={Boolean(busy)||pending} onClick={()=>void checkout(plan)}><CreditCard size={18}/>{busy===plan.id?'Opening checkout…':user?`Upgrade to ${plan.label}`:'Sign in to buy'}</Button></article>)}</div>
  <div className="pricing-disclosure"><ShieldCheck size={18}/><span>Test mode — no real charge. Cashfree Sandbox is available only to approved test accounts.</span></div>{message&&<div className="pricing-message" role="status"><span>{message}</span><button type="button" aria-label="Dismiss payment message" onClick={()=>setMessage('')}>×</button></div>}{!user&&<p className="muted">Already have an account? <Link href="/login" className="text-link">Sign in</Link>.</p>}
 </div>;
}
