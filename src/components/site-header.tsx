'use client';

import Link from 'next/link';
import {useEffect,useRef,useState} from 'react';
import {ArrowUpRight,Check,ChevronDown,LogOut,Menu,Monitor,Moon,Settings,Sun,UserRound,X} from 'lucide-react';
import {signOut as authSignOut} from 'next-auth/react';
import {usePathname,useRouter} from 'next/navigation';
import {Button} from './ui/button';
import {PulseMark} from './brand';
import {useAuthSession} from './auth-session';
import {usePreferences,type Theme} from '@/lib/store';

const marketingNavigation=[['/','Home'],['/features','Features'],['/demo','Demo'],['/pricing','Pricing']] as const;
const appNavigation=[['/workspace','Workspace'],['/pricing','Credits']] as const;

export function SiteHeader(){
 const {theme,setTheme}=usePreferences();
 const {user:account,pending,clear}=useAuthSession();
 const path=usePathname(),router=useRouter();
 const [menuOpen,setMenuOpen]=useState(false),[profileOpen,setProfileOpen]=useState(false),[appearanceOpen,setAppearanceOpen]=useState(false);
 const menuRef=useRef<HTMLDivElement>(null),appearanceRef=useRef<HTMLDivElement>(null);
 const authenticated=Boolean(account)&&!pending;
 const appRoute=path.startsWith('/workspace')||path==='/profile';
 const authRoute=path==='/login'||path==='/register';
 const email=account?.email?.endsWith('@accounts.codepulse.invalid')?'':account?.email;
 const initials=(account?.name||account?.username||'User').trim().split(/\s+/).filter(Boolean).slice(0,2).map(value=>value[0]).join('').toUpperCase()||'U';
 useEffect(()=>{const stored=localStorage.getItem('nervax-theme');if(stored==='dark'||stored==='light'||stored==='system')setTheme(stored);},[setTheme]);
 useEffect(()=>{const onPointer=(event:MouseEvent)=>{if(menuRef.current&&!menuRef.current.contains(event.target as Node))setProfileOpen(false);if(appearanceRef.current&&!appearanceRef.current.contains(event.target as Node))setAppearanceOpen(false);};const onKey=(event:KeyboardEvent)=>{if(event.key==='Escape'){setProfileOpen(false);setAppearanceOpen(false);}};document.addEventListener('mousedown',onPointer);document.addEventListener('keydown',onKey);return()=>{document.removeEventListener('mousedown',onPointer);document.removeEventListener('keydown',onKey);};},[]);
 useEffect(()=>{if(theme!=='system')return;const media=window.matchMedia('(prefers-color-scheme: dark)'),change=()=>document.documentElement.dataset.theme=media.matches?'dark':'light';media.addEventListener?.('change',change);return()=>media.removeEventListener?.('change',change);},[theme]);
 function signOut(){setProfileOpen(false);clear();void authSignOut({callbackUrl:'/'});}
 const chooseTheme=(value:Theme)=>{setTheme(value);setAppearanceOpen(false);};
 return <header className={`header ${appRoute?'app-header':''}`}>
  <Link href="/" className="brand" aria-label="Nerva X home"><PulseMark className="brand-mark"/><span>Nerva X</span></Link>
  {!authRoute&&<nav id="main-navigation" className={`header-nav ${menuOpen?'is-open':''}`} aria-label={appRoute?'Application navigation':'Main navigation'}>{(authenticated&&appRoute?appNavigation:marketingNavigation).map(([href,label])=><Link key={href} href={href} aria-current={path===href?'page':undefined}>{label}</Link>)}</nav>}
  <div className="header-actions">
   <div className="appearance-control" ref={appearanceRef}><button className="appearance-trigger" type="button" aria-label="Choose appearance" aria-expanded={appearanceOpen} onClick={()=>setAppearanceOpen(!appearanceOpen)}>{theme==='dark'?<Moon size={18}/>:theme==='light'?<Sun size={18}/>:<Monitor size={18}/>}</button>{appearanceOpen&&<div className="appearance-menu" role="menu" aria-label="Appearance"><strong>Appearance</strong><button role="menuitem" onClick={()=>chooseTheme('light')}><Sun size={16}/>Light{theme==='light'&&<Check size={15}/>}</button><button role="menuitem" onClick={()=>chooseTheme('dark')}><Moon size={16}/>Dark{theme==='dark'&&<Check size={15}/>}</button><button role="menuitem" onClick={()=>chooseTheme('system')}><Monitor size={16}/>System{theme==='system'&&<Check size={15}/>}</button></div>}</div>
   {authenticated&&!authRoute?<><div className="profile-menu" ref={menuRef}><button className="avatar-trigger" type="button" aria-label="Open profile menu" aria-expanded={profileOpen} onClick={()=>setProfileOpen(!profileOpen)}><span className="avatar-fallback">{initials}</span></button>{profileOpen&&<div className="profile-dropdown" role="menu" aria-label="Profile menu"><div className="profile-summary"><span className="avatar-fallback small">{initials}</span><span>{account?.name||account?.username||email||'User'}</span></div><button role="menuitem" onClick={()=>{setProfileOpen(false);router.push('/workspace')}}><ArrowUpRight size={16}/>Workspace</button><button role="menuitem" onClick={()=>{setProfileOpen(false);router.push('/profile')}}><Settings size={16}/>Settings</button><button role="menuitem" onClick={()=>setAppearanceOpen(true)}><Sun size={16}/>Appearance <ChevronDown size={15}/></button><div className="profile-divider"/><button role="menuitem" onClick={signOut}><LogOut size={16}/>Sign out</button></div>}</div><Button asChild size="sm"><Link href="/workspace">Open workspace</Link></Button></>:!authRoute&&<><Link className="header-signin" href="/login">Sign in</Link><Button asChild size="sm"><Link href="/register">Get started</Link></Button></>}
   {!authRoute&&<button className="menu-toggle" type="button" aria-label={menuOpen?'Close navigation':'Open navigation'} aria-controls="main-navigation" aria-expanded={menuOpen} onClick={()=>setMenuOpen(!menuOpen)}>{menuOpen?<X size={20}/>:<Menu size={20}/>}</button>}
  </div>
 </header>;
}
