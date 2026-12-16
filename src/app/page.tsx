import Link from 'next/link';
import {Code2,FlaskConical,Layers3} from 'lucide-react';
import {Hero} from '@/components/hero';
import {pageMetadata} from '@/lib/seo';

export const metadata=pageMetadata('AI Code Impact Analysis | Nerva X','Understand code change impact, dependencies and regression tests before you ship.','/');
const features=[['Change impact', 'Trace affected functions and dependencies.', Code2],['Regression analysis','Discover connected tests and suggested verification scenarios.',FlaskConical],['AI Code Assistant','Ask source-grounded questions about your repository.',Layers3]] as const;
export default function Home(){return <><Hero/><section className="home-features" aria-labelledby="home-features-heading"><h2 id="home-features-heading">Everything you need to review a code change.</h2><div>{features.map(([title,body,Icon])=><article key={title}><Icon size={20}/><h3>{title}</h3><p>{body}</p></article>)}</div></section><section className="home-disclaimer"><p>Illustrative product preview. Imported repositories are parsed as data and are never executed on the application host.</p><Link href="/features">Explore features</Link></section></>}
