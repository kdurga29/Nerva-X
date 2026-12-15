import type {ReactNode} from 'react';
import {BUSINESS_INFO} from '@/lib/business';

export function LegalPage({eyebrow, title, intro, children}: {eyebrow: string; title: ReactNode; intro: string; children: ReactNode}) {
  return <div className="container section legal-page"><header className="page-intro"><p className="product-category">{eyebrow}</p><h1>{title}</h1><p className="lead">{intro}</p></header><div className="legal-layout"><article className="legal-content">{children}</article><aside className="legal-aside"><p className="product-category">Policy owner</p><h2>{BUSINESS_INFO.name}</h2><p><strong>Legal owner:</strong> {BUSINESS_INFO.legalName}</p><p><strong>Operator:</strong> {BUSINESS_INFO.operator}</p><p><strong>Country:</strong> {BUSINESS_INFO.country}</p><p><strong>Support:</strong> <a className="text-link" href={`mailto:${BUSINESS_INFO.supportEmail}`}>{BUSINESS_INFO.supportEmail}</a></p><p><strong>Privacy:</strong> <a className="text-link" href={`mailto:${BUSINESS_INFO.privacyEmail}`}>{BUSINESS_INFO.privacyEmail}</a></p><p><strong>Website:</strong> <a className="text-link" href={BUSINESS_INFO.website}>{BUSINESS_INFO.website}</a></p><p><strong>Business address:</strong> Not provided. This remains an unresolved commercial compliance requirement.</p><p><strong>Registration:</strong> {BUSINESS_INFO.registrationDetails}</p><p>These pages describe the current Nerva X product configuration. They do not add commitments that have not been confirmed by the operator.</p><p className="muted">Last reviewed: December 2026</p></aside></div></div>;
}

export function PolicySection({title, children}: {title: string; children: ReactNode}) {
  return <section className="legal-section"><h2>{title}</h2>{children}</section>;
}
