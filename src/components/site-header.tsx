'use client';

import Link from 'next/link';
import {useEffect,useRef,useState} from 'react';
import {ArrowUpRight,HelpCircle,LogOut,Menu,Moon,Settings,Sun,X} from 'lucide-react';
import {signOut as authSignOut} from 'next-auth/react';
import {usePathname,useRouter} from 'next/navigation';
import {Button} from './ui/button';
import {PulseMark} from './brand';
import {useAuthSession} from './auth-session';
import {usePreferences} from '@/lib/store';

const marketingNavigation=[['/#home','Home'],['/#features','Features'],['/#demo','Demo'],['/pricing','Upgrade']] as const;
const appNavigation=[['/workspace','Workspace'],['/pricing','Upgrade']] as const;

export function SiteHeader(){
 const {theme,setTheme}=usePreferences();
 const {user:account,pending,clear}=useAuthSession();
 const path=usePathname(),router=useRouter();
 const [menuOpen,setMenuOpen]=useState(false),[profileOpen,setProfileOpen]=useState(false);
 const menuRef=useRef<HTMLDivElement>(null);
 const authenticated=Boolean(account)&&!pending;
 const appRoute=path.startsWith('/workspace')||path==='/profile';
 const authRoute=path==='/login'||path==='/register';
 const email=account?.email?.endsWith('@accounts.codepulse.invalid')?'':account?.email;
 const initials=(account?.name||account?.username||'User').trim().split(/\s+/).filter(Boolean).slice(0,2).map(value=>value[0]).join('').toUpperCase()||'U';
 useEffect(()=>{const stored=localStorage.getItem('nervax-theme');if(stored==='dark'||stored==='light'||stored==='system')setTheme(stored);},[setTheme]);
 useEffect(()=>{const onPointer=(event:MouseEvent)=>{if(menuRef.current&&!menuRef.current.contains(event.target as Node))setProfileOpen(false);};const onKey=(event:KeyboardEvent)=>{if(event.key==='Escape')setProfileOpen(false);};document.addEventListener('mousedown',onPointer);document.addEventListener('keydown',onKey);return()=>{document.removeEventListener('mousedown',onPointer);document.removeEventListener('keydown',onKey);};},[]);
 function signOut(){setProfileOpen(false);clear();void authSignOut({callbackUrl:'/'});}
 const toggleTheme=()=>setTheme(theme==='dark'?'light':'dark');
 if(appRoute)return null;
 const navigation=authenticated&&appRoute?appNavigation:marketingNavigation;
 return <header className="header">
  <Link href="/" className="brand" aria-label="Nerva X home"><PulseMark className="brand-mark"/><span>Nerva X</span></Link>
  {!authRoute&&<nav id="main-navigation" className={`header-nav ${menuOpen?'is-open':''}`} aria-label="Main navigation">{navigation.map(([href,label])=><Link key={href} href={href} aria-current={path===href?'page':undefined}>{label}</Link>)}</nav>}
  <div className="header-actions">
   <button className="appearance-trigger" type="button" aria-label={theme==='dark'?'Switch to light mode':'Switch to dark mode'} onClick={toggleTheme}>{theme==='dark'?<Sun size={18}/>:<Moon size={18}/>}</button>
   {authenticated&&!authRoute?<><div className="profile-menu" ref={menuRef}><button className="avatar-trigger" type="button" aria-label="Open profile menu" aria-expanded={profileOpen} onClick={()=>setProfileOpen(!profileOpen)}><span className="avatar-fallback">{initials}</span></button>{profileOpen&&<div className="profile-dropdown" role="menu" aria-label="Profile menu"><div className="profile-summary"><span className="avatar-fallback small">{initials}</span><span><strong>{account?.name||account?.username||email||'User'}</strong><small>Account and usage</small></span></div><button role="menuitem" onClick={()=>{setProfileOpen(false);router.push('/pricing')}}><ArrowUpRight size={18}/>Upgrade</button><button role="menuitem" onClick={()=>{setProfileOpen(false);router.push('/profile')}}><Settings size={18}/>Profile and settings</button><button role="menuitem" onClick={()=>{setProfileOpen(false);router.push('/contact')}}><HelpCircle size={18}/>Help</button><button role="menuitem" onClick={()=>{setProfileOpen(false);toggleTheme()}}>{theme==='dark'?<Sun size={18}/>:<Moon size={18}/>}Switch theme</button><div className="profile-divider"/><button role="menuitem" onClick={signOut}><LogOut size={18}/>Sign out</button></div>}</div><Button asChild size="sm"><Link href="/workspace">Open workspace</Link></Button></>:!authRoute&&<><Link className="header-signin" href="/login">Sign in</Link><Button asChild size="sm"><Link href="/register">Get started</Link></Button></>}
   {!authRoute&&<button className="menu-toggle" type="button" aria-label={menuOpen?'Close navigation':'Open navigation'} aria-controls="main-navigation" aria-expanded={menuOpen} onClick={()=>setMenuOpen(!menuOpen)}>{menuOpen?<X size={20}/>:<Menu size={20}/>}</button>}
  </div>
 </header>;
}
