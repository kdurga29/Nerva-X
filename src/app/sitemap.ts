import type {MetadataRoute} from 'next';
import {SITE_URL} from '@/lib/seo';

const publicPaths = ['', '/features', '/demo', '/pricing', '/about', '/contact', '/privacy', '/terms', '/refund-cancellation', '/digital-service-delivery', '/cookies', '/account-deletion'];

export default function sitemap(): MetadataRoute.Sitemap {
  return publicPaths.map((path, index) => ({
    url: `${SITE_URL}${path}`,
    changeFrequency: index === 0 ? 'weekly' : 'monthly',
    priority: index === 0 ? 1 : path === '/features' || path === '/demo' ? 0.8 : 0.5,
  }));
}
