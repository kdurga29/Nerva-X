'use client';
import {useEffect,useState} from 'react';
import {api,type Snapshot} from '@/lib/api';
import {Button} from './ui/button';

type Investigation={answer:string;answer_mode:string;error?:string;citations:string[];generation?:{provider:string;generated_tokens:number};trace:{action:string;kind:string;detail:unknown}[];evidence:{file:string;line:number;text:string}[];retrieval:{mode:string;total_chunks?:number;semantic_candidates?:number;semantic_scope?:string};agent_status:string;scope:string};
type Task={id:string;state:string;progress:number;message:string;elapsed_seconds:number;error?:string;result:Investigation|null;events:{stage:string;message:string;elapsed_seconds:number}[]};
const active=(task:Task|null)=>!!task&&['queued','running'].includes(task.state);

export function SourceAssistant({root,snapshot,modelConfigured,provider}:{root:string;snapshot:Snapshot|null;modelConfigured:boolean;provider:string}){
 const [symbol,setSymbol]=useState(''),[question,setQuestion]=useState(''),[agentic,setAgentic]=useState(false),[starting,setStarting]=useState(false);
 const [task,setTask]=useState<Task|null>(null),[error,setError]=useState(''),[timeout,setTimeoutSeconds]=useState('180');
 const busy=starting||active(task),result=task?.result;
 const [elapsed,setElapsed]=useState(0);
 useEffect(()=>{
  if(!task?.id||!active(task))return;
  const started=Date.now()-(task.elapsed_seconds||0)*1000;
  const timer=setInterval(()=>setElapsed(Math.round((Date.now()-started)/1000)),1000);
  return()=>clearInterval(timer);
 },[task?.id,task?.state]);
 useEffect(()=>{
  if(!task?.id||!active(task))return;
  const id=task.id,controller=new AbortController(),started=Date.now();let timer:ReturnType<typeof setTimeout>,done=false;
  // Bound the SSE path as well as the polling fallback if a connection goes silent.
  const watchdog=setTimeout(()=>{if(done||controller.signal.aborted)return;done=true;stream.close();setError('Investigation exceeded its time limit. Cancellation requested; try a narrower question.');setTask(t=>t?{...t,state:'failed'}:t);void api(`${root}/investigations/${id}/cancel`,{},undefined,{timeoutMs:15000}).catch(()=>{});},(Number(timeout)+20)*1000);
  const stream=new EventSource(`/api/backend${root}/investigations/${id}/events`);
  stream.onmessage=event=>{try{const update=JSON.parse(event.data) as Task;setTask(update);if(!active(update)){done=true;stream.close();}}catch{stream.close();void poll();}};
  stream.onerror=()=>{stream.close();if(!done&&!controller.signal.aborted)void poll();};
  async function poll(){
   try{
    const update=await api<Task>(`${root}/investigations/${id}`,undefined,undefined,{signal:controller.signal,timeoutMs:15000});
    if(controller.signal.aborted)return;
    setTask(update);
    if(!active(update)){done=true;return;}
    if(Date.now()-started>200000){await api(`${root}/investigations/${id}/cancel`,{});throw Error('Investigation exceeded its time limit and was cancelled. Try a narrower question.');}
    timer=setTimeout(()=>void poll(),1000);
   }catch(e){if(controller.signal.aborted)return;done=true;setError((e as Error).message);setTask(t=>t?{...t,state:'failed'}:t);void api(`${root}/investigations/${id}/cancel`,{}).catch(()=>{});}
  }
  return ()=>{controller.abort();stream.close();clearTimeout(timer);clearTimeout(watchdog);if(!done)void api(`${root}/investigations/${id}/cancel`,{},undefined,{timeoutMs:15000}).catch(()=>{});};
 // The task id owns this polling lifecycle; status updates must not restart it.
 // eslint-disable-next-line react-hooks/exhaustive-deps
 },[root,task?.id]);
 async function investigate(){setStarting(true);setElapsed(0);setError('');setTask(null);try{setTask(await api<Task>(`${root}/investigations`,{snapshot_id:snapshot?.id,symbol:symbol||null,question,agentic,timeout_seconds:Number(timeout)},undefined,{timeoutMs:30000}));}catch(e){setError((e as Error).message);}finally{setStarting(false);}}
 async function cancel(){if(!task)return;try{setTask(await api<Task>(`${root}/investigations/${task.id}/cancel`,{}));}catch(e){setError((e as Error).message);}}
 return <article className="panel source-assistant" aria-busy={busy}>
  <h2>AI Code Assistant</h2>
  <p>Ask about the entire repository or focus on one function. The model selects exact source passages; their text and line numbers are validated against your snapshot. Excerpts may only partially answer your question and do not prove runtime behavior.</p>
  <div className="assistant-prompts" aria-label="Example prompts">{['What does this function affect?','Explain this repository.','Find potential breaking changes.','Which tests should I run?','Review this code change.'].map(prompt=><button type="button" key={prompt} onClick={()=>setQuestion(prompt)}>{prompt}</button>)}</div>
  <label>Function to investigate (optional)<select value={symbol} disabled={busy||!snapshot?.symbols?.length} onChange={e=>setSymbol(e.target.value)}><option value="">Entire repository</option>{snapshot?.symbols?.map(s=><option key={s} value={s}>{s}</option>)}</select>{!snapshot&&<small className="muted">Import a snapshot first to choose a function.</small>}{snapshot&&!snapshot.symbols?.length&&<small className="muted">No functions were indexed in this snapshot.</small>}</label>
  <label>Question<textarea value={question} disabled={busy} maxLength={1000} onChange={e=>setQuestion(e.target.value)} placeholder="How are requests prepared and sent?"/></label>
  <label className="checkbox-row"><input type="checkbox" checked={agentic} disabled={busy||!modelConfigured} onChange={e=>setAgentic(e.target.checked)}/><span>Let the configured AI provider choose read-only investigation steps</span></label>
  {!modelConfigured&&<p className="notice">AI assistance is unavailable or not configured. You can still retrieve source evidence.</p>}
  {provider==='groq'&&<p className="muted">Using Groq for AI processing; source excerpts and prompts are sent to the external provider.</p>}
  <label className="assistant-timeout">Investigation time limit<select value={timeout} disabled={busy} onChange={e=>setTimeoutSeconds(e.target.value)}><option value="60">1 minute</option><option value="120">2 minutes</option><option value="180">3 minutes</option></select></label>
  <div className="actions"><Button disabled={busy||!snapshot||!question.trim()} onClick={()=>void investigate()}>Investigate source ↗</Button>{busy&&task&&<Button variant="outline" onClick={()=>void cancel()}>Cancel investigation</Button>}</div>
  {error&&<p className="error-text" role="alert">{error}</p>}
  {busy&&<div className="investigation-progress" role="status" aria-live="polite"><span className="assistant-spinner" aria-hidden="true"/><div><strong>{task?.message||'Starting investigation…'}</strong><p>{Math.max(elapsed,Math.round(task?.elapsed_seconds||0))} seconds elapsed. You can cancel while source retrieval or the model is working.</p><progress aria-label="Investigation progress" max={100} value={task?.progress||0}/></div></div>}
  {task?.error&&<p className={task.state==='cancelled'?'notice':'error-text'} role={task.state==='cancelled'?'status':'alert'}>{task.error}</p>}
  {!!task?.events.length&&<details className="investigation-stages" open={busy}><summary>Investigation progress</summary><ol>{task.events.map((event,i)=><li key={i}>{event.message} <span className="muted">· {Math.round(event.elapsed_seconds)}s</span></li>)}</ol></details>}
  {result&&<div className="investigation-result"><section className="assistant-answer" aria-label="Source assistant answer"><h3>{result.answer_mode.startsWith('local model')?'AI-selected source evidence':'Source evidence'}</h3><span className="badge">{result.answer_mode}</span><p className="answer-text">{result.answer}</p>{result.error&&<p role="alert" className="error-text">{result.error}</p>}<p className="muted">Scope: {result.scope}. Investigation: {result.agent_status}.</p>{result.generation&&<p className="muted">Generated by {result.generation.provider} · {result.generation.generated_tokens} tokens · not a verified root cause.</p>}</section>
   <h3>Source evidence</h3><p className="muted">{result.retrieval.mode}. {result.retrieval.semantic_scope}</p>{result.evidence.map((e,i)=><details key={i}><summary>{e.file}:{e.line}</summary><pre>{e.text}</pre></details>)}
   <h3>Investigation trace</h3>{result.trace.map((step,i)=><details key={i}><summary>{i+1}. {step.action} <span className="badge">{step.kind}</span></summary><pre>{JSON.stringify(step.detail,null,2)}</pre></details>)}
  </div>}
 </article>;
}
