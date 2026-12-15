import {LegalPage, PolicySection} from '@/components/legal-page';
import {BUSINESS_INFO} from '@/lib/business';
import {pageMetadata} from '@/lib/seo';
export const metadata=pageMetadata('Contact Nerva X','Contact Nerva X support and privacy channels for code impact analysis accounts and data requests.','/contact');
export default function Contact(){return <LegalPage eyebrow="Nerva X / Contact" title={<>A clear route to <em>support.</em></>} intro="Nerva X support and privacy contact channels are provided below. The business address remains intentionally undisclosed until supplied by the owner.">
 <PolicySection title="Current contact status"><p>Support: <a className="text-link" href={`mailto:${BUSINESS_INFO.supportEmail}`}>{BUSINESS_INFO.supportEmail}</a>. Privacy: <a className="text-link" href={`mailto:${BUSINESS_INFO.privacyEmail}`}>{BUSINESS_INFO.privacyEmail}</a>.</p><div className="notice"><strong>Unresolved commercial compliance requirement:</strong> A business address has not been provided and is not displayed.</div></PolicySection>
 <PolicySection title="Account requests"><p>Signed-in users can submit a non-destructive account-deletion request from the <a className="text-link" href="/account-deletion">account deletion page</a>. Project deletion remains available in authenticated workspace settings. Neither action promises an automatic deletion timeline.</p></PolicySection>
 <PolicySection title="What to include"><p>When an operator contact channel is available, include the account email, relevant project or order identifier, a concise description and any request-specific evidence. Do not send passwords, API keys or repository secrets.</p></PolicySection>
 </LegalPage>}
