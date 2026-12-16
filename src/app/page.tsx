import Link from 'next/link';
import {Code2,GitCompareArrows,GitPullRequest,ScanSearch,FlaskConical,Wrench} from 'lucide-react';
import {Hero} from '@/components/hero';
import DemoClient from '@/app/demo/demo-client';
import {pageMetadata} from '@/lib/seo';

export const metadata=pageMetadata('AI Code Impact Analysis | Nerva X','Understand code change impact, dependencies and regression tests before you ship.','/');
const features=[
 {Icon:Code2,title:'Change impact',body:'Identify affected functions and trace dependency paths.',preview:<div className="mini-graph"><span>checkout</span><i>→</i><span>pricing</span><i>→</i><span>invoice</span></div>},
 {Icon:GitCompareArrows,title:'Snapshot comparison',body:'Compare revisions and inspect added, modified and removed source.',preview:<pre>{'- discount?: number\n+ discount: number = 0'}</pre>},
 {Icon:ScanSearch,title:'AI Code Assistant',body:'Ask questions about your repository and inspect source evidence.',preview:<div className="mini-chat"><span>What calls this?</span><small>Evidence · src/cart.py:42</small></div>},
 {Icon:FlaskConical,title:'Regression Lab',body:'Find connected tests and suggested regression scenarios.',preview:<div className="mini-table"><span>test_checkout</span><b>High</b><span>test_invoice</span><b>Review</b></div>},
 {Icon:Wrench,title:'Fix Studio',body:'Review proposed corrections and verification evidence.',preview:<pre>{'- value.strip()\n+ value and value.strip()'}</pre>},
 {Icon:GitPullRequest,title:'GitHub integration',body:'Analyze pull request changes and review results directly in GitHub.',preview:<div className="mini-pr"><GitPullRequest size={15}/> PR #42 · 3 affected functions</div>},
] as const;

export default function Home(){return <><div id="home"><Hero/></div><section id="features" className="home-features feature-grid-section"><div className="section-intro"><h2>Everything you need to understand code changes.</h2><p>Analyze, investigate and verify changes in one workspace.</p></div><div className="feature-grid">{features.map(({Icon,title,body,preview})=><article className="feature-card" key={title}><div className="feature-card-icon"><Icon size={19}/></div><h3>{title}</h3><p>{body}</p><div className="feature-preview" aria-label={`${title} illustrative preview`}>{preview}</div><small>Illustrative product preview</small></article>)}</div></section><DemoClient embedded/><section className="home-cta"><h2>Understand the change before it ships.</h2><p>Bring your repository evidence into one focused review workflow.</p><Link className="button" href="/workspace">Open workspace</Link></section></>}

