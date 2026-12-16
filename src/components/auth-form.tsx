'use client';
import Link from 'next/link';
import {ReactNode} from 'react';
import {ShieldCheck} from 'lucide-react';
import {signIn} from 'next-auth/react';
import {PulseMark} from './brand';

type Provider = 'google' | 'github';
type Props = {register?: boolean};
function GoogleIcon(){return <svg className="auth-provider-icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M21.35 12.27c0-.74-.07-1.45-.22-2.13H12v4.03h5.24a4.48 4.48 0 0 1-1.94 2.94v2.45h3.15c1.84-1.69 2.9-4.18 2.9-7.29Z"/><path fill="currentColor" d="M12 21.75c2.63 0 4.84-.87 6.45-2.36l-3.15-2.45c-.87.58-1.98.92-3.3.92-2.54 0-4.7-1.72-5.47-4.03H3.27v2.53A9.74 9.74 0 0 0 12 21.75Z"/><path fill="currentColor" d="M6.53 13.83A5.85 5.85 0 0 1 6.22 12c0-.64.11-1.26.31-1.83V7.64H3.27A9.75 9.75 0 0 0 2.25 12c0 1.57.38 3.06 1.02 4.36l3.26-2.53Z"/><path fill="currentColor" d="M12 6.14c1.43 0 2.71.49 3.72 1.46l2.79-2.79C16.84 3.25 14.63 2.25 12 2.25a9.74 9.74 0 0 0-8.73 5.39l3.26 2.53C7.3 7.86 9.46 6.14 12 6.14Z"/></svg>}
function GithubIcon(){return <svg className="auth-provider-icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 .75a11.25 11.25 0 0 0-3.56 21.92c.56.1.77-.24.77-.54v-2.1c-3.14.68-3.8-1.33-3.8-1.33-.51-1.3-1.25-1.65-1.25-1.65-1.02-.7.08-.69.08-.69 1.13.08 1.72 1.16 1.72 1.16 1 .1.94 1.98 2.93 1.4.1-.73.4-1.23.72-1.52-2.51-.29-5.15-1.26-5.15-5.6 0-1.24.44-2.25 1.16-3.04-.12-.28-.5-1.44.11-3 0 0 .95-.3 3.1 1.16a10.8 10.8 0 0 1 5.64 0c2.15-1.46 3.1-1.16 3.1-1.16.61 1.56.23 2.72.11 3 .72.79 1.16 1.8 1.16 3.04 0 4.35-2.65 5.3-5.17 5.59.41.35.77 1.04.77 2.1v3.11c0 .3.2.65.78.54A11.25 11.25 0 0 0 12 .75Z"/></svg>}
export function AuthForm({register=false}:Props){
 const labels:Record<Provider,string>={google:'Google',github:'GitHub'};
 const icons:Record<Provider,ReactNode>={google:<GoogleIcon/>,github:<GithubIcon/>};
 return <div className="auth-shell container"><section className="auth-context"><p className="product-category">Nerva X workspace</p><h1>Review code changes<br/><em>with source evidence.</em></h1><p>Keep repositories, change analyses and review history together in one focused workspace.</p><div className="auth-diagram" aria-hidden="true"><span>Source</span><span>Impact</span><span>Evidence</span></div><p className="auth-security"><ShieldCheck size={17}/> Original repositories remain untouched.</p></section>
 <section className="auth-form"><div className="auth-form-heading"><div className="auth-form-mark"><PulseMark className="brand-mark"/></div><h2>{register?'Create your account':'Sign in to Nerva X'}</h2><p>{register?'Create a workspace for your repositories and analyses.':'Continue to your projects and saved analyses.'}</p></div>
 <div className="auth-provider-grid" aria-label="Social sign-in providers">{(['google','github'] as Provider[]).map(provider=><button key={provider} type="button" className="auth-provider-button" onClick={()=>{sessionStorage.setItem('nervax-auth-intent',register?'sign_up':'login');sessionStorage.setItem('nervax-auth-method',provider);void signIn(provider,{callbackUrl:'/workspace'});}}><span>{icons[provider]}<span>{labels[provider]}</span></span></button>)}</div>
 <p className="auth-switch">{register?'Already have an account?':'New to Nerva X?'} <Link className="text-link" href={register?'/login':'/register'}>{register?'Sign in':'Create an account'}</Link></p><p className="legal-consent">By continuing, you acknowledge the <Link href="/terms">Terms</Link> and <Link href="/privacy">Privacy Policy</Link>. See the <Link href="/cookies">Cookie Policy</Link>.</p></section></div>;
}
