'use client';
import {useState} from 'react';
import {api,type Analysis} from '@/lib/api';
import {Results} from '@/components/results';
import {Button} from '@/components/ui/button';
import {trackAnalyticsEvent} from '@/components/analytics-consent';

type Verification={root_cause:string;patch:string;results:{name:string;before:string;after:string;fixed:string}[]};

export default function DemoClient({embedded=false}:{embedded?:boolean}){
 const [result,setResult]=useState<Analysis|null>(null),[verification,setVerification]=useState<Verification|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function run(verify=false){setBusy(true);setError('');try{if(verify)setVerification(await api<Verification>('/demo/verify',{}));else {setResult(await api<Analysis>('/demo'));sessionStorage.setItem('nervax-demo-view-pending','1');trackAnalyticsEvent('demo_view');}}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 return <div id={embedded?'demo':undefined} className={`container section demo-section ${embedded?'demo-embedded':''}`}><p className="product-category">Interactive demo</p><h1 className="page-title">{embedded?'See Nerva X in action.':<>Trace a subtotal change.<br/><em>See the connected tests.</em></>}</h1><p className="lead">{embedded?'Explore how a small code change can affect connected functions and tests.':'This checkout example changes addition to subtraction. Review its fixture analysis separately from any imported repository.'}</p>
 <div className="demo-steps" aria-label="Demo progress"><span data-current={!result}>Inspect change</span><span aria-hidden="true">→</span><span data-current={!!result&&!verification}>Analyze impact</span><span aria-hidden="true">→</span><span data-current={!!verification}>Review tests</span></div>
 <div className="demo-banner"><div><span className="badge">Built-in checkout example</span><h2>The source change</h2><p>The subtotal function should add two amounts. The changed version subtracts the second amount. Analyze it to trace the actual fixture dependencies.</p></div><pre><span className="diff-minus">− return x + y</span>{'\n'}<span className="diff-plus">+ return x - y</span></pre></div>
 <Button onClick={()=>run()} disabled={busy}>{busy?'Running example…':result?'Analyze example again':'Analyze example'}</Button><p role="alert" className="error-text">{error}</p>{result&&<><Results analysis={result}/><article className="panel lab"><h2>Verification Results</h2><p>Execute the trusted fixture before the change, after the change and after its known correction.</p><Button onClick={()=>run(true)} disabled={busy}>Run fixture verification</Button>{verification&&<div aria-live="polite"><h3>Measured fixture outcomes</h3><p>{verification.root_cause}</p><pre>{verification.patch}</pre><div className="table-scroll"><table><thead><tr><th>Test</th><th>Original</th><th>Changed</th><th>Corrected</th></tr></thead><tbody>{verification.results.map(t=><tr key={t.name}><td>{t.name}</td>{(['before','after','fixed'] as const).map(k=><td className={t[k]==='passed'?'pass':'fail'} key={k}>{t[k]}</td>)}</tr>)}</tbody></table></div><p className="muted">This is a known fixture correction, not an AI-generated fix for imported code.</p></div>}</article></>}</div>;
}
