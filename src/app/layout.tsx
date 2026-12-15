import type { Metadata } from 'next';
import { Header } from '@/components/header';
import {Footer} from '@/components/footer';
import {AuthSessionProvider} from '@/components/auth-session';
import './globals.css';
import './redesign.css';
import {headers} from 'next/headers';
export const metadata:Metadata={title:{default:'Nerva X — Understand what your code touches',template:'%s · Nerva X'},description:'Trace code changes through real dependencies, review source evidence and verify regression tests.'};
export default async function Layout({children}:{children:React.ReactNode}){
 await headers(); // Per-request rendering is required for nonced hydration scripts.
 return <html lang="en" data-scroll-behavior="smooth"><body><AuthSessionProvider><a className="skip" href="#main">Skip to content</a><Header/><main id="main">{children}</main><Footer/></AuthSessionProvider></body></html>;
}
