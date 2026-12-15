import type {Metadata} from 'next';
import {LegalPage, PolicySection} from '@/components/legal-page';
import {BUSINESS_INFO} from '@/lib/business';
export const metadata:Metadata={title:'Contact Nerva X',description:'Contact and account-support information for Nerva X.'};
export default function Contact(){return <LegalPage eyebrow="Nerva X / Contact" title={<>A clear route to <em>support.</em></>} intro="Support channels must be supplied by the Nerva X operator before they can be published.">
 <PolicySection title="Current contact status"><p>No support email, privacy email, phone number or physical address has been configured. Nerva X does not invent contact details. The operator should populate the centralized business configuration before enabling public commerce or relying on this page as a support channel.</p><div className="notice"><strong>Configured support email:</strong> {BUSINESS_INFO.supportEmail || 'Not supplied'}</div></PolicySection>
 <PolicySection title="Account requests"><p>Signed-in users can submit a non-destructive account-deletion request from the <a className="text-link" href="/account-deletion">account deletion page</a>. Project deletion remains available in authenticated workspace settings. Neither action promises an automatic deletion timeline.</p></PolicySection>
 <PolicySection title="What to include"><p>When an operator contact channel is available, include the account email, relevant project or order identifier, a concise description and any request-specific evidence. Do not send passwords, API keys or repository secrets.</p></PolicySection>
 </LegalPage>}
