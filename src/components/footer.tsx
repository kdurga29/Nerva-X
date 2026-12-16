 'use client';
import Link from 'next/link';
import {usePathname} from 'next/navigation';
import {PulseMark} from './brand';
import {CookiePreferencesButton} from './analytics-consent';

const legal = [
  ['/privacy', 'Privacy'], ['/terms', 'Terms'], ['/refund-cancellation', 'Refunds & cancellation'],
  ['/digital-service-delivery', 'Digital delivery'], ['/cookies', 'Cookies'], ['/account-deletion', 'Account deletion'],
] as const;

export function Footer() {
  const pathname=usePathname();
  if(pathname!=='/')return null;
  return <footer className="site-footer">
    <div className="site-footer-brand"><Link href="/" className="brand"><PulseMark className="brand-mark"/> <span>Nerva X</span></Link><p>Understand what your code touches.</p></div>
    <nav aria-label="Footer navigation" className="site-footer-nav">
      <div><strong>Product</strong><Link href="/#features">Features</Link><Link href="/#demo">Demo</Link><Link href="/pricing">Upgrade</Link></div>
      <div><strong>Company</strong><Link href="/about">About</Link><Link href="/contact">Contact</Link></div>
      <div><strong>Legal</strong>{legal.map(([href, label]) => <Link href={href} key={href}>{label}</Link>)}<CookiePreferencesButton/></div>
    </nav>
    <div className="site-footer-bottom"><span>© {new Date().getFullYear()} Nerva X. All rights reserved.</span><span>Built for careful code review.</span></div>
  </footer>;
}
