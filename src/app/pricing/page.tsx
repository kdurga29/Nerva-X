import {Pricing} from '@/components/pricing';
import Link from 'next/link';

export const dynamic = 'force-dynamic';

export default function PricingPage(){return <main className="container section"><Pricing/><p className="legal-consent pricing-legal-links"><Link href="/terms">Terms</Link> · <Link href="/privacy">Privacy</Link> · <Link href="/refund-cancellation">Refunds & cancellation</Link> · <Link href="/digital-service-delivery">Digital delivery</Link> · <Link href="/cookies">Cookies</Link></p></main>;}
