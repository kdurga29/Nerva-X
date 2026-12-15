'use client';
import Script from 'next/script';
import {usePathname,useSearchParams} from 'next/navigation';
import {useEffect,useRef,useState} from 'react';
import {useAuthSession} from './auth-session';

type Consent='accepted'|'rejected'|null;
type Gtag=(command:string,...args:unknown[])=>void;
type Clarity=(command:string,...args:unknown[])=>void;
const STORAGE_KEY='nervax-analytics-consent';
const GA_STORAGE_KEY='nervax-ga-consent';
const CLARITY_STORAGE_KEY='nervax-clarity-consent';
const PUBLIC_PATHS=new Set(['/','/features','/demo','/pricing','/about','/privacy','/terms','/refund-cancellation','/digital-service-delivery','/cookies']);

declare global {interface Window {dataLayer?:unknown[];gtag?:Gtag;clarity?:Clarity;__nervaxClarityDisabled?:boolean;[key:string]:unknown;}}
function validMeasurementId(value:string){return /^G-[A-Z0-9]+$/i.test(value);}
function validClarityId(value:string){return /^[A-Z0-9]+$/i.test(value);}
function stopGoogle(measurementId:string){if(validMeasurementId(measurementId)){window[`ga-disable-${measurementId}`]=true;window.gtag?.('consent','update',{analytics_storage:'denied'});}}
function stopClarity(){window.__nervaxClarityDisabled=true;window.clarity?.('consentv2',{ad_Storage:'denied',analytics_Storage:'denied'});window.clarity?.('consent',false);}
function analyticsRouteAllowed(){const url=new URL(window.location.href);return PUBLIC_PATHS.has(url.pathname)&&!(url.pathname==='/pricing'&&url.searchParams.has('cashfree_order_id'));}
export function trackAnalyticsEvent(name:'sign_up'|'login'|'demo_view'|'pricing_view'|'begin_checkout'|'purchase',parameters:Record<string,unknown>={},dedupeKey:string=name){
 if(typeof window==='undefined'||!analyticsRouteAllowed())return false;
 const measurementId=(process.env.NEXT_PUBLIC_GA_MEASUREMENT_ID||'').trim();if(!validMeasurementId(measurementId)||window[`ga-disable-${measurementId}`]===true||!window.gtag)return false;
 const key=`nervax-ga4-event:${dedupeKey}`;if(sessionStorage.getItem(key)==='1')return false;
 sessionStorage.setItem(key,'1');window.gtag('event',name,parameters);return true;
}

function AnalyticsRuntime({measurementId,pathname}:{measurementId:string;pathname:string}){
 const [loaded,setLoaded]=useState(false);const sent=useRef(new Set<string>());
 useEffect(()=>{if(!loaded||!window.gtag)return;window[`ga-disable-${measurementId}`]=false;window.gtag('consent','update',{analytics_storage:'granted'});window.dispatchEvent(new Event('nervax-ga-ready'));if(sent.current.has(pathname))return;sent.current.add(pathname);window.gtag('event','page_view',{page_title:document.title,page_location:`${window.location.origin}${pathname}`,page_path:pathname});},[loaded,pathname,measurementId]);
 const init=`window.dataLayer=window.dataLayer||[];window.gtag=function(){window.dataLayer.push(arguments)};window.gtag('js',new Date());window.gtag('consent','default',{analytics_storage:'granted',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'});window.gtag('config','${measurementId}',{send_page_view:false,allow_google_signals:false});`;
 return <><Script id="nervax-ga-init" strategy="afterInteractive">{init}</Script><Script id="nervax-ga" src={`https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(measurementId)}`} strategy="afterInteractive" onLoad={()=>setLoaded(true)}/></>;
}
function ClarityRuntime({projectId}:{projectId:string}){
 const [loaded,setLoaded]=useState(false);
 useEffect(()=>{if(!loaded||!window.clarity)return;window.clarity('consentv2',{ad_Storage:'denied',analytics_Storage:'granted'});window.__nervaxClarityDisabled=false;},[loaded]);
 const init="window.clarity=window.clarity||function(){(window.clarity.q=window.clarity.q||[]).push(arguments)};window.clarity('consentv2',{ad_Storage:'denied',analytics_Storage:'denied'});";
 return <><Script id="nervax-clarity-init" strategy="afterInteractive">{init}</Script><Script id="nervax-clarity" src={`https://www.clarity.ms/tag/${encodeURIComponent(projectId)}`} strategy="afterInteractive" onLoad={()=>setLoaded(true)}/></>;
}

export function AnalyticsConsent(){
 const pathname=usePathname();const searchParams=useSearchParams();const {user}=useAuthSession();const [consent,setConsent]=useState<Consent>(null);const [gaConsent,setGaConsent]=useState<Consent>(null);const [clarityConsent,setClarityConsent]=useState<Consent>(null);const [preferencesOpen,setPreferencesOpen]=useState(false);const [ready,setReady]=useState(false);const [runtimeTick,setRuntimeTick]=useState(0);
 const measurementId=(process.env.NEXT_PUBLIC_GA_MEASUREMENT_ID||'').trim();const clarityProjectId=(process.env.NEXT_PUBLIC_CLARITY_PROJECT_ID||'').trim();
 const publicRoute=PUBLIC_PATHS.has(pathname)&&!(pathname==='/pricing'&&searchParams.has('cashfree_order_id'));const gaConfigured=validMeasurementId(measurementId);const clarityConfigured=validClarityId(clarityProjectId);
 useEffect(()=>{const open=()=>setPreferencesOpen(true);window.addEventListener('nervax-open-analytics-preferences',open);return()=>window.removeEventListener('nervax-open-analytics-preferences',open);},[]);
 useEffect(()=>{const readyEvent=()=>setRuntimeTick(value=>value+1);window.addEventListener('nervax-ga-ready',readyEvent);return()=>window.removeEventListener('nervax-ga-ready',readyEvent);},[]);
 useEffect(()=>{if(!publicRoute){setReady(false);setPreferencesOpen(false);stopGoogle(measurementId);stopClarity();return;}const legacy=localStorage.getItem(STORAGE_KEY);const validLegacy=legacy==='accepted'||legacy==='rejected';const storedGa=localStorage.getItem(GA_STORAGE_KEY);const storedClarity=localStorage.getItem(CLARITY_STORAGE_KEY);setConsent(validLegacy?legacy as Consent:null);setGaConsent(storedGa==='accepted'||storedGa==='rejected'?storedGa as Consent:gaConfigured&&validLegacy?legacy as Consent:null);setClarityConsent(storedClarity==='accepted'||storedClarity==='rejected'?storedClarity as Consent:null);setReady(true);},[publicRoute,gaConfigured,measurementId]);
 useEffect(()=>{
  if(gaConsent!=='accepted')return;
  if(pathname==='/pricing')trackAnalyticsEvent('pricing_view');
  if(sessionStorage.getItem('nervax-demo-view-pending')==='1'&&trackAnalyticsEvent('demo_view'))sessionStorage.removeItem('nervax-demo-view-pending');
  if(!user)return;
  const intent=sessionStorage.getItem('nervax-auth-intent');const method=sessionStorage.getItem('nervax-auth-method');
  if((intent==='login'||intent==='sign_up')&&trackAnalyticsEvent(intent,{method:method==='google'||method==='github'?method:'oauth'},`auth:${intent}`)){sessionStorage.removeItem('nervax-auth-intent');sessionStorage.removeItem('nervax-auth-method');}
 },[gaConsent,pathname,user,runtimeTick]);
 if(!publicRoute||!ready)return null;
 const needsChoice=!consent||(gaConfigured&&!gaConsent)||(clarityConfigured&&!clarityConsent);
 function choose(value:Exclude<Consent,null>){localStorage.setItem(STORAGE_KEY,value);setConsent(value);if(gaConfigured){localStorage.setItem(GA_STORAGE_KEY,value);setGaConsent(value);if(value==='accepted')window[`ga-disable-${measurementId}`]=false;}if(clarityConfigured){localStorage.setItem(CLARITY_STORAGE_KEY,value);setClarityConsent(value);}setPreferencesOpen(false);}
 function revoke(){localStorage.removeItem(STORAGE_KEY);localStorage.removeItem(GA_STORAGE_KEY);localStorage.removeItem(CLARITY_STORAGE_KEY);stopGoogle(measurementId);stopClarity();setConsent(null);setGaConsent(null);setClarityConsent(null);setPreferencesOpen(false);}
 const runtimes=<>{gaConfigured&&gaConsent==='accepted'&&<AnalyticsRuntime measurementId={measurementId} pathname={pathname}/>} {clarityConfigured&&clarityConsent==='accepted'&&<ClarityRuntime projectId={clarityProjectId}/>}</>;
 if(!preferencesOpen&&!needsChoice)return <>{runtimes}<div className="analytics-control" role="status">Analytics preferences <button type="button" onClick={()=>setPreferencesOpen(true)}>Change</button><button type="button" onClick={revoke}>Revoke</button></div></>;
 const accepted=consent==='accepted';
 return <>{runtimes}<aside className="analytics-consent" aria-label="Analytics consent"><div><strong>{accepted?'Update analytics preferences':'Help improve Nerva X?'}</strong><p>Optional analytics from Google Analytics and Microsoft Clarity measure public page visits and navigation only. Strict masking is enabled; source code, repository details, prompts, emails, credentials and sensitive URLs are excluded. See the <a href="/privacy">Privacy Policy</a>.</p></div><div className="analytics-consent-actions"><button type="button" onClick={()=>choose('rejected')}>{accepted?'Reject all':'Reject'}</button><button className="button" type="button" onClick={()=>choose('accepted')}>{accepted?'Keep analytics':'Accept analytics'}</button>{accepted&&<button type="button" onClick={revoke}>Revoke</button>}</div></aside></>;
}
export function CookiePreferencesButton(){return <button className="footer-preferences" type="button" onClick={()=>window.dispatchEvent(new Event('nervax-open-analytics-preferences'))}>Cookie preferences</button>;}
