import {BUSINESS_INFO} from '@/lib/business';
import {SITE_URL} from '@/lib/seo';

export function StructuredData() {
  const organizationId = `${SITE_URL}#organization`;
  const jsonLd = {
    '@context': 'https://schema.org',
    '@graph': [
      {'@type': 'Organization', '@id': organizationId, name: BUSINESS_INFO.name, url: SITE_URL, email: BUSINESS_INFO.supportEmail, founder: {'@type': 'Person', name: BUSINESS_INFO.legalName}},
      {'@type': 'WebSite', '@id': `${SITE_URL}#website`, name: BUSINESS_INFO.name, url: SITE_URL, inLanguage: 'en-IN', publisher: {'@id': organizationId}},
      {'@type': 'SoftwareApplication', name: BUSINESS_INFO.name, url: SITE_URL, applicationCategory: 'DeveloperApplication', operatingSystem: 'Web', description: 'AI code impact analysis, dependency visualization, breaking change detection and regression test recommendations.', publisher: {'@id': organizationId}},
    ],
  };
  return <script type="application/ld+json" dangerouslySetInnerHTML={{__html: JSON.stringify(jsonLd).replace(/</g, '\\u003c')}}/>;
}
