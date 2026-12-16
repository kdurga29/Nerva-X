'use client';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Line, OrbitControls } from '@react-three/drei';
import { useMemo, useRef,type ComponentRef } from 'react';
import type { Mesh } from 'three';
import { CanvasTexture, SRGBColorSpace } from 'three';
import { useEffect } from 'react';
import type { Analysis, ImpactNode } from '@/lib/api';
type Point=[number,number,number];
function Label({name}:{name:string}){
 const label=useMemo(()=>{const canvas=document.createElement('canvas');const ctx=canvas.getContext('2d')!;ctx.font='28px monospace';canvas.width=Math.min(900,Math.max(96,Math.ceil(ctx.measureText(name).width)+28));canvas.height=56;ctx.fillStyle='#171717';ctx.beginPath();ctx.roundRect(0,0,canvas.width,56,10);ctx.fill();ctx.fillStyle='#f5f5f5';ctx.font='28px monospace';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(name,canvas.width/2,28,canvas.width-20);const texture=new CanvasTexture(canvas);texture.colorSpace=SRGBColorSpace;return {texture,width:canvas.width};},[name]);
 useEffect(()=>()=>label.texture.dispose(),[label]);
 return <sprite position={[0,.38,0]} scale={[label.width/56*.35,.35,1]}><spriteMaterial map={label.texture} transparent depthTest={false}/></sprite>;
}
function Flow({start,end,moving,highlighted}:{start:Point;end:Point;moving:boolean;highlighted:boolean}){
 const ref=useRef<Mesh>(null);
 useFrame(({clock})=>{if(ref.current&&moving){const t=(clock.elapsedTime*.25)%1;ref.current.position.set(...start.map((v,i)=>v+(end[i]-v)*t) as Point);}});
 return <><Line points={[start,end]} color={highlighted?'#111111':'#999999'} opacity={highlighted?1:.5} transparent lineWidth={highlighted?3:1}/>{moving&&<mesh ref={ref}><sphereGeometry args={[highlighted?.055:.035,8,8]}/><meshBasicMaterial color={highlighted?'#111111':'#bbbbbb'}/></mesh>}</>;
}
function CameraControls({moving,reset,zoom}:{moving:boolean;reset:number;zoom:number}){
 const ref=useRef<ComponentRef<typeof OrbitControls>>(null),previous=useRef(zoom);const {camera,invalidate}=useThree();
 useEffect(()=>{ref.current?.reset();invalidate();},[reset,invalidate]);
 useEffect(()=>{camera.position.multiplyScalar(Math.exp((previous.current-zoom)*.18));previous.current=zoom;invalidate();},[zoom,camera,invalidate]);
 return <OrbitControls ref={ref} makeDefault enableDamping={moving} minDistance={2} maxDistance={100}/>;
}
export default function GraphScene({analysis,nodes,onSelect,moving,reset,zoom,selected}:{analysis:Analysis;nodes:ImpactNode[];onSelect:(node:ImpactNode)=>void;moving:boolean;reset:number;zoom:number;selected:ImpactNode|null}){
 const points=useMemo(()=>{const groups=new Map<number,ImpactNode[]>();nodes.forEach(n=>{const level=n.distance||0;groups.set(level,[...(groups.get(level)||[]),n]);});const positions=new Map<string,Point>();groups.forEach((group,level)=>group.forEach((n,i)=>{const angle=(i/group.length)*Math.PI*2;const radius=level?Math.max(1+level*.65,group.length*.12):group.length>1?.85:0;positions.set(n.id,[Math.cos(angle)*radius, (level-1)*.85, Math.sin(angle)*radius]);}));const values=[...positions.values()];if(values.length){const center=[0,1,2].map(axis=>(Math.min(...values.map(p=>p[axis]))+Math.max(...values.map(p=>p[axis])))/2);positions.forEach((point,id)=>positions.set(id,point.map((v,i)=>v-center[i]) as Point));}return positions;},[nodes]);
 const extent=Math.max(1.5,...[...points.values()].map(p=>Math.hypot(...p)));
 const distance=Math.max(4.5,extent*2.8);
 return <Canvas role="img" key={nodes.map(n=>n.id).join("|")} camera={{position:[0,distance*.4,distance],fov:45}} dpr={[1,1.5]} frameloop={moving?'always':'demand'} aria-label="Three-dimensional dependency graph"><ambientLight intensity={1.2}/><directionalLight position={[3,5,4]} intensity={3}/>
 {analysis.graph_edges.filter(([a,b])=>points.has(a)&&points.has(b)).map(([a,b])=><Flow key={JSON.stringify([a,b])} start={points.get(b)!} end={points.get(a)!} moving={moving} highlighted={!!selected?.path.some((id,i,path)=>i>0&&((path[i-1]===a&&id===b)||(path[i-1]===b&&id===a)))}/>)}
 {nodes.map(node=><mesh key={node.id} position={points.get(node.id)} onClick={event=>{event.stopPropagation();onSelect(node);}}><sphereGeometry args={[node.distance===0?.16:.10,20,20]}/><meshStandardMaterial color={node.distance===0?'#111111':node.test?'#777777':'#bbbbbb'} roughness={.3} emissive={selected?.id===node.id?'#333333':'#000000'} emissiveIntensity={.5}/>{nodes.length<=35&&<Label name={`${node.id.split('.').pop()} · ${node.file.split(/[\\/]/).pop()}:${node.line}`}/>}</mesh>)}
 <CameraControls moving={moving} reset={reset} zoom={zoom}/></Canvas>;
}
