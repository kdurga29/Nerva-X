'use client';
import {GitBranch,GitPullRequest,TestTube2} from 'lucide-react';
import Link from 'next/link';
import {ArrowUpRight} from 'lucide-react';
import {Button} from './ui/button';
import {useAuthSession} from './auth-session';
export function Hero(){
 const {user:account,pending}=useAuthSession();
 const workspaceHref=Boolean(account)&&!pending?'/workspace':'/login';
 return <section className="hero">
  <div className="hero-intro container"><div className="hero-copy">
   <p className="product-category"><span className="live-dot"/> Repository impact analysis</p>
    <h1>Understand every<br/><span>code change.</span></h1>
   <p className="hero-description">Follow resolved dependencies, find connected tests and inspect the source behind each result before you decide what to ship.</p>
   <Button asChild><Link href={workspaceHref}>Open workspace <ArrowUpRight size={17}/></Link></Button>
   <Link className="hero-demo-link" href="/demo">Explore the demo <ArrowUpRight size={15}/></Link>
   <p className="hero-footnote">Your original repository is never modified.</p>
  </div><figure className="hero-visual dependency-preview" aria-label="Dependency analysis preview">
   <div className="preview-header"><span>Change impact</span><span>source → callers → tests</span></div>
   <div className="preview-flow"><div className="preview-node active"><GitBranch size={16}/><code>checkout()</code><small>shop.py:10</small></div><span className="preview-line" aria-hidden="true"/><div className="preview-node"><GitPullRequest size={16}/><code>invoice()</code><small>1 affected caller</small></div><span className="preview-line" aria-hidden="true"/><div className="preview-node"><TestTube2 size={16}/><code>test_checkout()</code><small>connected test</small></div></div>
   <figcaption><span>Static evidence preview</span><span>Source-grounded · no execution</span></figcaption>
  </figure></div>
 </section>;
}
