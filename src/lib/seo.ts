import type {Metadata} from 'next';
import {BUSINESS_INFO} from '@/lib/business';

export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL || BUSINESS_INFO.website).replace(/\/+$/, '');
export const SITE_NAME = BUSINESS_INFO.name;

const verification = {
  ...(process.env.GOOGLE_SITE_VERIFICATION?.trim() ? {google: process.env.GOOGLE_SITE_VERIFICATION.trim()} : {}),
  ...(process.env.BING_SITE_VERIFICATION?.trim() ? {other: {'msvalidate.01': process.env.BING_SITE_VERIFICATION.trim()}} : {}),
};

export function pageMetadata(title: string, description: string, path: string, noIndex = false): Metadata {
  const url = `${SITE_URL}${path}`;
  return {
    title: {absolute: title},
    description,
    alternates: {canonical: url},
    openGraph: {title, description, url, siteName: SITE_NAME, type: 'website', locale: 'en_IN', images: [{url: `${SITE_URL}/opengraph-image`, width: 1200, height: 630, alt: `${SITE_NAME} — ${title}`}]},
    twitter: {card: 'summary_large_image', title, description, images: [`${SITE_URL}/opengraph-image`]},
    ...(noIndex ? {robots: {index: false, follow: false, googleBot: {index: false, follow: false}}} : {}),
  };
}

export const siteVerification = Object.keys(verification).length ? verification : undefined;
