'use client';
import Link from 'next/link';
import {ArrowUpRight,Bot,Code2,GitBranch,Layers3,MessageCircle,Plus,Settings,TestTube2} from 'lucide-react';
import {Button} from './ui/button';
import {useAuthSession} from './auth-session';

export function Hero(){
 const {user:account,pending}=useAuthSession();
 const workspaceHref=Boolean(account)&&!pending?'/workspace':'/login';
 return <section className="hero">
  <div className="hero-intro container"><div className="hero-copy">
   <p className="product-category">AI code impact analysis</p>
   <h1>Understand every<br/>code change.</h1>
   <p className="hero-description">Analyze dependencies, uncover affected tests and understand your code before you ship.</p>
   <Button asChild><Link href={workspaceHref}>Get started <ArrowUpRight size={17}/></Link></Button>
   <Link className="hero-demo-link" href="/demo">Explore demo <ArrowUpRight size={15}/></Link>
   <p className="hero-footnote">Your original repository is never modified.</p>
  </div><figure className="hero-visual product-preview" aria-label="Nerva X AI assistant preview">
   <aside className="preview-sidebar"><strong><span className="preview-mark">N</span>Nerva X</strong><button><Plus size={14}/> New analysis</button><span><MessageCircle size={14}/> AI Assistant</span><span><Layers3 size={14}/> Projects</span><span><GitBranch size={14}/> Recent activity</span><div/><span><Settings size={14}/> Settings</span><span><Layers3 size={14}/> Get credits</span></aside>
   <div className="preview-assistant"><div className="preview-assistant-top"><strong><Bot size={17}/> AI Assistant</strong><span>Change impact⌄</span></div><div className="preview-question">What is the impact of this code change?</div><div className="preview-answer"><span className="preview-mark">N</span><div><p>I analyzed the change and found the following impact:</p><section><strong>Change summary</strong><small>Modified 2 files, added 1 function and updated dependency usage.</small></section><section><strong>Dependency impact</strong><small>› Directly affected (3)</small><small>› Indirectly affected (7)</small><small>› Related tests (4)</small></section></div></div><div className="preview-composer">Ask about the change, dependencies or tests… <b>→</b></div></div>
   <figcaption><span>Source-grounded analysis</span><span>No execution on imported code</span></figcaption>
  </figure></div>
  <div className="hero-capabilities container"><span><Code2 size={18}/> Code aware</span><span><Layers3 size={18}/> Dependency analysis</span><span><TestTube2 size={18}/> Test impact</span></div>
 </section>;
}
