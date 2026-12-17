'use client';

import {useState} from 'react';
import type {Analysis} from '@/lib/api';

export function DependencyLayers({analysis}:{analysis:Analysis}){
 const [open,setOpen]=useState<string|null>(null);
 const nodes=analysis.affected.filter(node=>node.path.length>1).slice(0,24);
 if(!nodes.length)return null;
 return <section className="panel dependency-layers" aria-label="Dependency layers"><div className="panel-heading"><div><h3>Dependency layers</h3><p className="muted">Expand a resolved path to inspect the actual affected chain.</p></div><span className="badge">{nodes.length} paths</span></div><div className="dependency-layer-list">{nodes.map(node=><div className="dependency-layer-item" key={node.id}><button type="button" aria-expanded={open===node.id} onClick={()=>setOpen(open===node.id?null:node.id)}><span>{node.id}</span><small>{node.distance} hops</small><b aria-hidden="true">{open===node.id?'−':'+'}</b></button>{open===node.id&&<ol className="dependency-path" aria-label={`Dependency path for ${node.id}`}>{node.path.map((part,index)=><li key={`${node.id}-${index}`}><span>{index+1}</span><code>{part}</code></li>)}</ol>}</div>)}</div></section>;
}
