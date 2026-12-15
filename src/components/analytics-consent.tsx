'use client';
import Script from 'next/script';
import {usePathname,useSearchParams} from 'next/navigation';
import {useEffect,useRef,useState} from 'react';

type Consent='accepted'|'rejected'|null;
type Gtag=(command:string,...args:unknown[])=>void;
const STORAGE_KEY='nervax-analytics-consent';
const PUBLIC_PATHS=new Set(['/','/features','/demo','/pricing','/about','/contact','/privacy','/terms','/refund-cancellation','/digital-service-delivery','/cookies','/account-deletion']);

declare global {interface Window {dataLayer?:unknown[];gtag?:Gtag;[key:string]:unknown;}}

function validMeasurementId(value:string){return /^G-[A-Z0-9]+$/i.test(value);}

function AnalyticsRuntime({measurementId,pathname}:{measurementId:string;pathname:string}){
 const [loaded,setLoaded]=useState(false);const sent=useRef(new Set<string>());
 useEffect(()=>{
  if(!loaded||sent.current.has(pathname)||!window.gtag)return;
  sent.current.add(pathname);
  window.gtag('event','page_view',{page_title:document.title,page_location:`${window.location.origin}${pathname}`,page_path:pathname});
 },[loaded,pathname]);
 const init=`window.dataLayer=window.dataLayer||[];window.gtag=function(){window.dataLayer.push(arguments)};window.gtag('js',new Date());window.gtag('consent','default',{analytics_storage:'granted',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'});window.gtag('config','${measurementId}',{send_page_view:false,allow_google_signals:false});`;
 return <><Script id="nervax-ga-init" strategy="afterInteractive">{init}</Script><Script id="nervax-ga" src={`https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(measurementId)}`} strategy="afterInteractive" onLoad={()=>setLoaded(true)}/></>;
}

export function AnalyticsConsent(){
 const pathname=usePathname();const searchParams=useSearchParams();const [consent,setConsent]=useState<Consent>(null);const [ready,setReady]=useState(false);
 const measurementId=(process.env.NEXT_PUBLIC_GA_MEASUREMENT_ID||'').trim();
 const paymentCallback=pathname==='/pricing'&&searchParams.has('cashfree_order_id');
 const eligible=validMeasurementId(measurementId)&&PUBLIC_PATHS.has(pathname)&&!paymentCallback;
 useEffect(()=>{if(!eligible){setReady(false);return;}const stored=localStorage.getItem(STORAGE_KEY);setConsent(stored==='accepted'||stored==='rejected'?stored:null);setReady(true);},[eligible]);
 if(!eligible||!ready)return null;
 function choose(value:Exclude<Consent,null>){if(value==='accepted')window[`ga-disable-${measurementId}`]=false;localStorage.setItem(STORAGE_KEY,value);setConsent(value);}
 function revoke(){localStorage.removeItem(STORAGE_KEY);window[`ga-disable-${measurementId}`]=true;window.gtag?.('consent','update',{analytics_storage:'denied'});setConsent(null);}
 if(consent==='accepted')return <><AnalyticsRuntime measurementId={measurementId} pathname={pathname}/><div className="analytics-control" role="status">Analytics enabled <button type="button" onClick={revoke}>Revoke</button></div></>;
 if(consent==='rejected')return <button className="analytics-control analytics-control-button" type="button" onClick={()=>setConsent(null)}>Analytics disabled · Change</button>;
 return <aside className="analytics-consent" aria-label="Analytics consent"><div><strong>Help improve Nerva X?</strong><p>Optional Google Analytics measures public page visits and navigation only. It does not receive source code, repository details, prompts, emails or sensitive URLs. See the <a href="/privacy">Privacy Policy</a>.</p></div><div className="analytics-consent-actions"><button type="button" onClick={()=>choose('rejected')}>Reject</button><button className="button" type="button" onClick={()=>choose('accepted')}>Accept analytics</button></div></aside>;
}
