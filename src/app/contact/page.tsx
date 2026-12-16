import {LegalPage, PolicySection} from '@/components/legal-page';
import {BUSINESS_INFO} from '@/lib/business';
import {pageMetadata} from '@/lib/seo';
export const metadata=pageMetadata('Contact Nerva X','Contact Nerva X support and privacy channels for code impact analysis accounts and data requests.','/contact');
export default function Contact(){return <LegalPage eyebrow="Nerva X / Contact" title="Contact Nerva X" intro="Need help with your account, repository analysis or billing? We're here to help.">
 <div className="contact-cards"><article className="panel"><h2>Support</h2><p>For product questions, technical issues and account assistance.</p><a className="button" href={`mailto:${BUSINESS_INFO.supportEmail}`}>Email support</a></article><article className="panel"><h2>Privacy inquiries</h2><p>For privacy, personal data and account deletion requests.</p><a className="button outline" href={`mailto:${BUSINESS_INFO.privacyEmail}`}>Contact privacy support</a><a className="text-link" href="/account-deletion">Request account deletion</a></article></div>
 <PolicySection title="Important disclosure"><p>Nerva X is operated by an individual in India. No registered company, GST number or business address has been supplied; these remain commercial compliance requirements before live payments are enabled.</p></PolicySection>
 </LegalPage>}
