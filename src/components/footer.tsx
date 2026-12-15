import Link from 'next/link';
import {PulseMark} from './brand';

const legal = [
  ['/privacy', 'Privacy'], ['/terms', 'Terms'], ['/refund-cancellation', 'Refunds & cancellation'],
  ['/digital-service-delivery', 'Digital delivery'], ['/cookies', 'Cookies'], ['/account-deletion', 'Account deletion'],
] as const;

export function Footer() {
  return <footer className="site-footer">
    <div className="site-footer-brand"><Link href="/" className="brand"><PulseMark className="brand-mark"/> <span>Nerva X</span></Link><p>Understand what your code touches.</p></div>
    <nav aria-label="Footer navigation" className="site-footer-nav">
      <div><strong>Product</strong><Link href="/features">Features</Link><Link href="/demo">Demo</Link><Link href="/pricing">Pricing</Link></div>
      <div><strong>Company</strong><Link href="/about">About</Link><Link href="/contact">Contact</Link></div>
      <div><strong>Legal</strong>{legal.map(([href, label]) => <Link href={href} key={href}>{label}</Link>)}</div>
    </nav>
    <div className="site-footer-bottom"><span>© {new Date().getFullYear()} Nerva X</span><span>Owner business details are pending confirmation.</span></div>
  </footer>;
}
