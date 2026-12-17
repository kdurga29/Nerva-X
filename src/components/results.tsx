'use client';
import type { Analysis, ImpactNode } from '@/lib/api';
import { download, downloadUrl } from '@/lib/api';
import { Explorer } from './explorer-static';
import { Button } from './ui/button';
import {TestRecommendations} from './test-recommendations';
import {BreakingChanges} from './breaking-changes';
import {DependencyLayers} from './dependency-layers';

export function Results({analysis,projectId,jobId,onSource}:{analysis:Analysis;projectId?:string;jobId?:string;onSource?:(node:ImpactNode)=>void}){
 const coverage=analysis.call_coverage;
 const currentProject=projectId||(typeof window!=='undefined'?window.location.pathname.match(/\/workspace\/([^/]+)/)?.[1]:'');
 const reportBase=currentProject?(jobId?`/api/projects/${currentProject}/jobs/${jobId}/report`:`/api/projects/${currentProject}/reports/latest`):'';
 return <div className="results"><div className="panel-heading"><div><h2>Change Impact Analysis</h2><p>{analysis.scope}</p></div><div className="actions"><Button variant="outline" size="sm" aria-label="Export report as JSON" onClick={()=>download('codepulse-analysis.json',JSON.stringify(analysis,null,2))}>JSON</Button>{reportBase&&<><Button variant="outline" size="sm" aria-label="Export report as PDF" onClick={()=>downloadUrl('codepulse-analysis.pdf',`${reportBase}/pdf`)}>PDF</Button><Button variant="outline" size="sm" aria-label="Export report as Word" onClick={()=>downloadUrl('codepulse-analysis.docx',`${reportBase}/docx`)}>Word</Button></>}</div></div>
 <div className="stats">{Object.entries(analysis.summary).map(([k,v])=><div className="stat" key={k}><span>{({changed:'Changed functions',affected:'Affected functions',tests:'Discovered tests',recommended:'Connected tests'} as Record<string,string>)[k]}</span><strong>{v.toString().padStart(2,'0')}</strong></div>)}</div>
 {analysis.dependency_context&&<div className="dependency-context"><h3>What the graph can tell you</h3><p>{analysis.dependency_context.message}</p><p className="muted">{analysis.dependency_context.callers} resolved affected callers · {analysis.dependency_context.direct_callees} direct outgoing dependencies.</p></div>}
 <Explorer analysis={analysis} onSource={onSource}/>
 {projectId&&<DependencyLayers analysis={analysis}/>}
 <BreakingChanges items={analysis.breaking_changes}/>
 <div className="two-column"><article className="panel"><h3>What changed</h3>{analysis.file_changes?.map(f=><div className="change-row" key={f.file}><code>{f.file}</code><span className="badge">{f.kind}</span></div>)}{Object.entries(analysis.changes).map(([name,change])=><div className="change-row" key={name}><code>{name}</code><span className="badge">{change.kind}</span></div>)}{!Object.keys(analysis.changes).length&&<p>No function changes detected. Module-level changes may still affect behavior.</p>}</article>
 <article className="panel"><h3>Call resolution coverage</h3>{coverage?<><dl><dt>Resolved internal calls</dt><dd>{coverage.resolved_internal}</dd><dt>External library calls</dt><dd>{coverage.external}</dd><dt>Built-in calls</dt><dd>{coverage.builtins}</dd><dt>Unresolved internal targets</dt><dd>{coverage.unresolved_internal}</dd><dt>Unknown or dynamic targets</dt><dd>{coverage.unknown}</dd></dl><p>External libraries and built-ins are outside this repository's graph. Unknown receiver types stay unknown; they are not asserted to be missing internal dependencies.</p></>:<p>{analysis.unresolved_calls} calls were outside the resolved graph. Re-run this saved analysis to see categorized coverage.</p>}<p>{analysis.cycles?.length||0} circular dependency groups.</p>{analysis.warnings.map(w=><p key={w} className="muted">{w}</p>)}</article></div>
 <article className="panel"><div className="panel-heading"><h2>Recommended Tests</h2><span className="badge">{analysis.model}</span></div><p className="muted">{analysis.ranking_explanation||'This analysis uses the indicated ranker. Scores rank tests; they are not failure probabilities. No learned model has been promoted for imported repositories.'}</p><TestRecommendations key={JSON.stringify(analysis.changes)} tests={analysis.tests}/></article>
 </div>;
}
