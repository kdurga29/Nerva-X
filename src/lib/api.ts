export class ApiError extends Error {constructor(message:string,public status:number,public requestId?:string){super(message);this.name='ApiError';}}
export async function api<T>(path: string, data?: unknown, method?: string, options: {signal?:AbortSignal;timeoutMs?:number} = {}): Promise<T> {
  const controller=new AbortController();
  const cancel=()=>controller.abort();
  options.signal?.addEventListener('abort',cancel,{once:true});
  if(options.signal?.aborted)controller.abort();
  let timedOut=false;
  const timer=setTimeout(()=>{timedOut=true;controller.abort();},options.timeoutMs??235000);
  try {
  const response = await fetch(`/api/backend${path}`, { method: method || (data === undefined ? 'GET' : 'POST'), signal:controller.signal,
    headers: data instanceof File ? {} : {'Content-Type':'application/json'},
    body: data === undefined ? undefined : data instanceof File ? data : JSON.stringify(data), credentials:'same-origin' });
  const text=await response.text();
  let result;
  try { result=text?JSON.parse(text):{}; } catch { if(!response.ok)throw new ApiError(`The server could not complete this request (HTTP ${response.status}). Check that the backend is running, then retry.`,response.status,response.headers.get('x-request-id')||undefined);throw new Error('The server returned an unreadable response. Please retry.'); }
  if (!response.ok) throw new ApiError(typeof result.detail === 'string' ? result.detail : 'Check the supplied information and try again.',response.status,response.headers.get('x-request-id')||undefined);
  return result as T;
  } catch(error) {
    if(timedOut)throw new Error('The server did not respond in time. Check the connection and retry.');
    if(error instanceof TypeError)throw new Error('Could not reach Nerva X. Check that the frontend and backend are running.');
    throw error;
  } finally {clearTimeout(timer);options.signal?.removeEventListener('abort',cancel);}
}
export function download(name:string, value:string, type='application/json') {
  const url=URL.createObjectURL(new Blob([value],{type})); const link=document.createElement('a');
  link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export function downloadUrl(name:string, url:string) { const link=document.createElement('a'); link.href=url; link.download=name; link.click(); }
export type Source = Record<string,string>;
export type ImpactNode = {id:string;file:string;line:number;distance:number|null;path:string[];test:boolean;score:number;reason?:string;priority?:string;recommendation_type?:'existing'|'untested';execution_status?:'not_executed'|'executed';confidence?:'high'|'medium'|'low';mapping_kind?:'resolved'|'inferred'|'mixed'|'unmapped';mapping_evidence?:Record<string,unknown>[];risk?:string;mapped_functions?:string[];source_evidence?:Record<string,unknown>[]};
export type SuggestedTestScenario = {id:string;recommendation_type:'suggested';execution_status:'not_executed';severity:string;priority:string;confidence:string;status:'confirmed'|'potential';target:string;scenario:string;reason:string;file:string;line:number;source_evidence:Record<string,unknown>[];dependency_impact?:{id:string;distance:number;path:string[]}[]};
export type BreakingChange = {kind:string;severity:'Critical'|'High'|'Medium'|'Low';confidence:'high'|'medium'|'low';status:'confirmed'|'potential';symbol:string;file:string;line:number;reason:string;dependency_impact?:{id:string;distance:number;path:string[]}[]};
export type Analysis = {scope:string;model:string;summary:Record<string,number>;changes:Record<string,{kind:string}>;breaking_changes?:BreakingChange[];breaking_summary?:Record<string,number>;test_mapping?:{test:string;mapped_functions:string[];confidence:string;mapping_kind:string;mapping_evidence:Record<string,unknown>[];execution_status:string}[];suggested_test_scenarios?:SuggestedTestScenario[];untested_affected?:ImpactNode[];affected:ImpactNode[];tests:ImpactNode[];graph_edges:[string,string][];warnings:string[];unresolved_calls:number;cycles:string[][];file_changes:{file:string;kind:string}[];metrics?:{average_precision:number;baseline_average_precision:number};ranking_explanation?:string;dependency_context?:{message:string;direct_callees:number;callers:number};call_coverage?:{resolved_internal:number;external:number;builtins:number;unresolved_internal:number;unknown:number}};
export type Snapshot = {id:string;label:string;created?:number;files?:Source;symbols?:string[];warnings?:string[];repository_url?:string|null;repository_full_name?:string|null;repository_ref?:string|null;repository_sha?:string|null};
export type Job = {id:string;state:string;progress:number;message:string;result:Analysis|null;snapshot_id:string;created:number};
export type TestObservation = {name:string;class:string;state:string;duration_seconds:number;traceback?:string};
export type PatchVerification = {verified:boolean;reason?:string;runs?:{baseline:{tests:TestObservation[]};changed:{tests:TestObservation[]};corrected:{tests:TestObservation[]}}};
export type Patch = {id:string;snapshot_id:string;path:string;original:string;corrected:string;explanation:string;diff:string;state:string;verified:boolean;verification:PatchVerification|null};
export type PullRequestAnalysis = {id:string;repository:string;number:number;title:string;head_sha:string;state:string;summary:{changed?:number;affected?:number;recommended?:number}|null;comment_url:string|null;error:string|null;created:number};
export type Project = {id:string;name:string;snapshots:Snapshot[];history:Job[];patches:Patch[];pull_requests?:PullRequestAnalysis[]};
