'use client';
import {useEffect,useState} from 'react';
import type {Analysis,ImpactNode} from '@/lib/api';
import {Button} from './ui/button';

export function Explorer({analysis,onSource}:{analysis:Analysis;onSource?:(node:ImpactNode)=>void}){
 const [query,setQuery]=useState(''),[filter,setFilter]=useState('all'),[selected,setSelected]=useState<ImpactNode|null>(null),[expanded,setExpanded]=useState<string|null>(null);
 useEffect(()=>setSelected(null),[analysis]);
 const all=analysis.affected.filter(n=>n.id.toLowerCase().includes(query.toLowerCase())&&(filter==='all'||(filter==='tests'?n.test:n.distance===0)));
 return <article className="panel explorer"><div className="panel-heading"><div><h2>Impact explorer</h2><p className="muted">Resolved call paths and source evidence</p></div><span className="badge">{all.length} functions</span></div>
  <div className="filter-row"><label>Search functions<input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Find a function…"/></label><label>Show<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All affected code</option><option value="changed">Changed functions</option><option value="tests">Connected tests</option></select></label></div>
  {!analysis.graph_edges.length&&<p className="notice">No internal call connections were resolved in this result. Review the source and dependency list; dynamic calls and external libraries may still affect behavior.</p>}
  <div className="dependency-list">{all.length?all.map(node=><button className="dependency-row" aria-pressed={selected?.id===node.id} key={node.id} onClick={()=>setSelected(node)}><span className={`node-dot ${node.distance===0?'changed':node.test?'test':''}`}/><span><b>{node.id}</b><small>{node.file}:{node.line} · {node.distance} hops</small></span><span aria-hidden="true">↗</span></button>):<div className="empty" role="status"><h3>{analysis.affected.length?'No functions match these filters.':'No affected functions were discovered.'}</h3><p>{analysis.affected.length?'Try a different search or filter.':'Static analysis found no resolved impact for this selection. Dynamic calls and unresolved dependencies may still matter.'}</p></div>}</div>
  <div className="legend"><span><i className="node-dot changed"/> Changed</span><span><i className="node-dot"/> Affected</span><span><i className="node-dot test"/> Test</span></div>
  {selected&&<div className="source-detail"><b>{selected.id}</b><p>{selected.path.join(' → ')}</p><Button variant="outline" size="sm" onClick={()=>onSource?.(selected)} disabled={!onSource}>Open {selected.file}:{selected.line}</Button></div>}
 </article>;
}
