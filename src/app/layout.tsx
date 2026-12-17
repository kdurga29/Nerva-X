import type { Metadata } from 'next';
import { SiteHeader } from '@/components/site-header';
import {Footer} from '@/components/footer';
import {AuthSessionProvider} from '@/components/auth-session';
import './globals.css';
import './redesign.css';
import {headers} from 'next/headers';
import {StructuredData} from '@/components/structured-data';
import {AnalyticsConsent} from '@/components/analytics-consent';
import {ThemeSync} from '@/components/theme-sync';
import {ViewTransitionRouter} from '@/components/view-transition-router';
import {SITE_NAME,SITE_URL,siteVerification} from '@/lib/seo';
export const metadata:Metadata={metadataBase:new URL(SITE_URL),title:{default:'Nerva X — AI Code Impact Analysis',template:'%s · Nerva X'},description:'AI code impact analysis with dependency visualization, breaking change detection and regression test recommendations.',alternates:{canonical:'/'},openGraph:{title:'Nerva X — AI Code Impact Analysis',description:'Trace code changes through dependencies, source evidence and regression tests.',url:SITE_URL,siteName:SITE_NAME,type:'website',locale:'en_IN',images:[{url:'/opengraph-image',width:1200,height:630,alt:'Nerva X — AI code impact analysis with source evidence'}]},twitter:{card:'summary_large_image',title:'Nerva X — AI Code Impact Analysis',description:'Trace code changes through dependencies, source evidence and regression tests.',images:['/opengraph-image']},verification:siteVerification};
export default async function Layout({children}:{children:React.ReactNode}){
 const nonce=(await headers()).get('x-nonce')||undefined;
 const themeScript="(()=>{try{const t=localStorage.getItem('nervax-theme')||'system';const d=t==='dark'||(t==='system'&&matchMedia('(prefers-color-scheme: dark)').matches)?'dark':'light';document.documentElement.dataset.theme=d;document.documentElement.dataset.themePreference=t}catch{}})();";
 return <html lang="en" data-scroll-behavior="smooth" suppressHydrationWarning><head><script nonce={nonce} dangerouslySetInnerHTML={{__html:themeScript}}/></head><body data-clarity-mask="True"><AuthSessionProvider><ThemeSync/><ViewTransitionRouter/><a className="skip" href="#main">Skip to content</a><SiteHeader/><main id="main"><StructuredData/>{children}</main><AnalyticsConsent/><Footer/></AuthSessionProvider></body></html>;
}
