import Link from 'next/link';
import {ArrowUpRight,Code2,FlaskConical,Layers3,ShieldCheck} from 'lucide-react';
import {Hero} from '@/components/hero';
import {pageMetadata} from '@/lib/seo';

export const metadata=pageMetadata('AI Code Impact Analysis | Nerva X','Trace code changes through dependencies, source evidence and regression tests with Nerva X.','/');

const capabilities=[
 {Icon:Code2,title:'Analyze changes',body:'Understand what changed and why.'},
 {Icon:Layers3,title:'Trace dependencies',body:'See what’s connected and affected.'},
 {Icon:FlaskConical,title:'Get test insights',body:'Find impacted tests automatically.'},
 {Icon:ShieldCheck,title:'Ship with confidence',body:'Review, validate and move faster.'},
];

export default function Home(){return <>
 <Hero/>
 <section className="section container" aria-labelledby="capabilities-heading">
  <div className="section-heading"><div><p className="section-number">Built for careful code review</p><h2 id="capabilities-heading">One focused view from change to evidence.</h2></div><Link className="text-link" href="/features">View features <ArrowUpRight size={15}/></Link></div>
  <div className="capability-strip">{capabilities.map(({Icon,title,body})=><article key={title}><Icon size={21}/><div><h3>{title}</h3><p>{body}</p></div></article>)}</div>
 </section>
 <section className="section compact-cta" aria-labelledby="cta-heading"><div className="container"><p className="section-number">Start with a repository</p><h2 id="cta-heading">Know what moves before you ship.</h2><p>Import a public GitHub revision or ZIP snapshot. Nerva X parses source as data and keeps your original repository untouched.</p><div className="actions"><Link className="button" href="/register">Get started <ArrowUpRight size={15}/></Link><Link className="text-link" href="/demo">Explore demo <ArrowUpRight size={15}/></Link></div></div></section>
 </>}
