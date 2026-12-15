import type {Metadata} from 'next';
import {LegalPage, PolicySection} from '@/components/legal-page';
import {BUSINESS_INFO} from '@/lib/business';
export const metadata:Metadata={title:'About Nerva X',description:'About the Nerva X code impact review workspace.'};
export default function About(){return <LegalPage eyebrow="Nerva X / About" title={<>See the change before it <em>ships.</em></>} intro="Nerva X connects source snapshots, static dependency analysis, regression evidence and carefully bounded AI assistance in one workspace.">
 <PolicySection title="What Nerva X does"><p>Nerva X helps developers understand which functions, callers, dependencies and tests may be affected by a source change. It preserves source evidence and distinguishes static findings, suggestions and executed verification.</p><p>Google and GitHub sign-in, public GitHub imports, ZIP snapshots, PostgreSQL persistence, Redis-backed jobs and optional Groq or local Ollama assistance are supported according to the enabled deployment configuration.</p></PolicySection>
 <PolicySection title="Operator information"><p>The product is <strong>{BUSINESS_INFO.name}</strong>, operated by <strong>{BUSINESS_INFO.legalName}</strong> as an {BUSINESS_INFO.operator} in {BUSINESS_INFO.country}. Contact channels are published on the <a className="text-link" href="/contact">Contact</a> page.</p><p>{BUSINESS_INFO.registrationDetails} A business address has not been provided and remains an unresolved commercial compliance requirement.</p></PolicySection>
 </LegalPage>}
