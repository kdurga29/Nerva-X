import type {BreakingChange} from '@/lib/api';

export function BreakingChanges({items}:{items?:BreakingChange[]}){
 const findings=items||[];
 return <article className="panel breaking-changes"><div className="panel-heading"><div><h2>Breaking change detection</h2><p>Deterministic source-contract findings; potential risks are explicitly marked.</p></div><span className="badge">{findings.length} finding{findings.length===1?'':'s'}</span></div>
  {findings.length?<div className="breaking-list">{findings.map((item,index)=><div className={`breaking-item breaking-${item.severity.toLowerCase()}`} key={`${item.kind}-${item.symbol}-${item.line}-${index}`}><div><strong>{item.severity}</strong><span className="breaking-kind">{item.kind.replaceAll('_',' ')}</span><span className="breaking-status">{item.status} · {item.confidence} confidence</span></div><code>{item.symbol}</code><p>{item.reason}</p><small>{item.file}:{item.line}{item.dependency_impact?.length?` · ${item.dependency_impact.length} direct/transitive dependenc${item.dependency_impact.length===1?'y':'ies'} in graph`:''}</small></div>)}</div>:<p className="notice">No deterministic breaking changes were detected between these snapshots.</p>}
 </article>;
}
