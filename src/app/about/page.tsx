import type {Metadata} from 'next';
import {LegalPage, PolicySection} from '@/components/legal-page';
import {BUSINESS_INFO} from '@/lib/business';
export const metadata:Metadata={title:'About Nerva X',description:'About the Nerva X code impact review workspace.'};
export default function About(){return <LegalPage eyebrow="Nerva X / About" title={<>See the change before it <em>ships.</em></>} intro="Nerva X connects source snapshots, static dependency analysis, regression evidence and carefully bounded AI assistance in one workspace.">
 <PolicySection title="What Nerva X does"><p>Nerva X helps developers understand which functions, callers, dependencies and tests may be affected by a source change. It preserves source evidence and distinguishes static findings, suggestions and executed verification.</p><p>Google and GitHub sign-in, public GitHub imports, ZIP snapshots, PostgreSQL persistence, Redis-backed jobs and optional Groq or local Ollama assistance are supported according to the enabled deployment configuration.</p></PolicySection>
 <PolicySection title="Operator information"><p>The product name is <strong>{BUSINESS_INFO.name}</strong>. Legal business name, registration and tax details, physical address and owner contact channels have not been supplied, so Nerva X does not publish invented values.</p></PolicySection>
 </LegalPage>}
