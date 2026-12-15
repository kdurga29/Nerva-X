import {Pricing} from '@/components/pricing';
import Link from 'next/link';
import {pageMetadata} from '@/lib/seo';

export const dynamic = 'force-dynamic';
export const metadata=pageMetadata('AI Code Analysis Credit Plans | Nerva X','Review Nerva X AI code impact analysis credit plans. Cashfree live payments remain disabled; sandbox access is restricted.','/pricing');

export default function PricingPage(){return <main className="container section"><Pricing/><p className="legal-consent pricing-legal-links"><Link href="/terms">Terms</Link> · <Link href="/privacy">Privacy</Link> · <Link href="/refund-cancellation">Refunds & cancellation</Link> · <Link href="/digital-service-delivery">Digital delivery</Link> · <Link href="/cookies">Cookies</Link></p></main>;}
