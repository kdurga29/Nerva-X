import {LegalPage, PolicySection} from '@/components/legal-page';
import {pageMetadata} from '@/lib/seo';
export const metadata=pageMetadata('Cookie Policy | Nerva X','Cookie, authentication-session and local-storage disclosures for Nerva X.','/cookies');
export default function Cookies(){return <LegalPage eyebrow="Nerva X / Cookies" title={<>Small browser signals, <em>limited purpose.</em></>} intro="Nerva X uses browser storage needed for authentication, security and presentation preferences.">
 <PolicySection title="Authentication cookies"><p>Auth.js and the backend use session and security cookies to maintain a signed-in session and protect state-changing requests. Production cookies are configured for secure delivery and restrictive same-site behavior. These cookies are necessary for authenticated workspace features.</p></PolicySection>
 <PolicySection title="Preference storage"><p>The theme preference may be stored in browser local storage so light or dark mode persists between visits. It is not used to identify you for advertising.</p></PolicySection>
 <PolicySection title="Analytics"><p>No third-party analytics or advertising script is intentionally configured in the Nerva X frontend source reviewed for this release. Hosting, CDN or browser-level measurements may still be governed by those providers’ own policies.</p></PolicySection>
 <PolicySection title="Your controls"><p>You can clear browser cookies and local storage through your browser controls. Clearing authentication cookies signs you out and may make protected workspace features unavailable until you sign in again.</p></PolicySection>
 </LegalPage>}
