'use client';

import Link from 'next/link';
import {useEffect, useState} from 'react';
import {ArrowUpRight, ChevronDown, LogOut, Menu, Moon, Sun, UserRound, X} from 'lucide-react';
import {signOut as authSignOut} from 'next-auth/react';
import {usePathname, useRouter} from 'next/navigation';
import {Button} from './ui/button';
import {PulseMark} from './brand';
import {useAuthSession} from './auth-session';
import {usePreferences} from '@/lib/store';

const publicNavigation = [['/features', 'Features'], ['/demo', 'Demo'], ['/pricing', 'Pricing']] as const;

export function SiteHeader() {
  const {theme, setTheme} = usePreferences();
  const {user: account, pending, clear} = useAuthSession();
  const [menuOpen, setMenuOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const path = usePathname();
  const router = useRouter();
  const authenticated = Boolean(account) && !pending;

  useEffect(() => {
    const stored = localStorage.getItem('nervax-theme');
    setTheme(stored === 'dark' || stored === 'light' || stored === 'system' ? stored : 'light');
  }, [setTheme]);
  useEffect(() => { setMenuOpen(false); setProfileOpen(false); }, [path]);

  const email = account?.email?.endsWith('@accounts.codepulse.invalid') ? '' : account?.email;
  const avatar = account?.profile_picture || account?.picture;
  const initials = (account?.name || account?.username || 'User').split(/\s+/).filter(Boolean).slice(0, 2).map((value) => value[0]).join('').toUpperCase() || 'U';
  function signOut() { clear(); void authSignOut({callbackUrl: '/'}); }

  return <header className={`header ${authenticated ? 'app-header' : ''}`}>
    <Link href="/" className="brand" aria-label="Nerva X home"><PulseMark className="brand-mark"/><span>Nerva X</span></Link>
    {!authenticated && <nav id="main-navigation" className={menuOpen ? 'is-open' : ''} aria-label="Main navigation">
      <Link href="/" aria-current={path === '/' ? 'page' : undefined}>Home</Link>
      {publicNavigation.map(([href, label]) => <Link key={href} href={href} aria-current={path === href ? 'page' : undefined}>{label}</Link>)}
      <Link href="/login" className="nav-login" aria-current={path === '/login' ? 'page' : undefined}>Log in</Link>
    </nav>}
    <div className="header-actions">
      <Button variant="ghost" size="sm" aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`} onClick={() => setTheme(theme === 'dark' ? 'system' : 'dark')}>{theme === 'dark' ? <Sun size={17}/> : <Moon size={17}/>}<span className="theme-label">{theme}</span></Button>
      {authenticated ? <div className="profile-menu"><button className="profile-trigger" type="button" aria-label="Open profile menu" aria-expanded={profileOpen} onClick={() => setProfileOpen(!profileOpen)}>{avatar ? <img className="profile-avatar" src={avatar} alt=""/> : <span className="profile-avatar" aria-hidden="true">{initials}</span>}<ChevronDown size={15}/></button>{profileOpen && <div className="profile-dropdown" role="dialog" aria-label="Profile menu"><div className="profile-summary">{avatar ? <img className="profile-avatar large" src={avatar} alt=""/> : <span className="profile-avatar large">{initials}</span>}<span>{account?.username || email || 'User'}</span></div><button onClick={() => router.push('/workspace')}><ArrowUpRight size={16}/>Workspace</button><button onClick={() => router.push('/profile')}><UserRound size={16}/>My Profile</button><button onClick={signOut}><LogOut size={16}/>Sign Out</button></div>}</div> : <Button asChild size="sm"><Link href="/register">Get started <ArrowUpRight size={14}/></Link></Button>}
      {!authenticated && <button className="menu-toggle" type="button" aria-label={menuOpen ? 'Close navigation' : 'Open navigation'} aria-controls="main-navigation" aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? <X size={21}/> : <Menu size={21}/>}</button>}
    </div>
  </header>;
}
