import {LegalPage, PolicySection} from '@/components/legal-page';
import {AccountDeletionRequest} from '@/components/account-deletion-request';
import {pageMetadata} from '@/lib/seo';
export const metadata=pageMetadata('Account Deletion Request | Nerva X','Learn how to submit an authenticated Nerva X account-deletion request.','/account-deletion');
export default function AccountDeletion(){return <LegalPage eyebrow="Nerva X / Account deletion" title={<>Request deletion with <em>care.</em></>} intro="Nerva X does not delete an account merely because a public page was opened. Requests require an authenticated session and operator review.">
 <PolicySection title="What this workflow does"><p>The signed-in account is identified by the active authenticated session, not by an arbitrary email entered into a form. You must type <code>DELETE</code> to submit the request. Nerva X records the request for review and does not automatically delete users, projects, snapshots, analyses, credits or payment records.</p></PolicySection>
 <PolicySection title="Before submitting"><p>Download any reports you need and review project ownership. Project deletion is a separate authenticated action in workspace settings. The operator will determine the appropriate handling of account, security, financial and backup records; no fixed timeline is promised.</p></PolicySection>
 <AccountDeletionRequest/>
 </LegalPage>}
