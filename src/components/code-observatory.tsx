'use client';
import {Canvas,useFrame,type ThreeEvent} from '@react-three/fiber';
import {Line} from '@react-three/drei';
import {Component,useMemo,useRef,type ReactNode,type RefObject} from 'react';
import {Group,Vector3} from 'three';
type Point=[number,number,number];
const globeRadius=2.15;
const positions:Point[]=[
 [0,0,0],
 ...Array.from({length:24},(_,index)=>{
  const y=1-(index+.5)/24*2;
  const radius=Math.sqrt(1-y*y);
  const angle=index*Math.PI*(3-Math.sqrt(5));
  return [Math.cos(angle)*radius*globeRadius,y*globeRadius,Math.sin(angle)*radius*globeRadius] as Point;
 }),
];
const edges=[...Array.from({length:positions.length-1},(_,index)=>{
 const start=positions[index+1];
 const nearest=positions.slice(1).map((point,target)=>({target:target+1,distance:Math.hypot(point[0]-start[0],point[1]-start[1],point[2]-start[2])})).sort((a,b)=>a.distance-b.distance).slice(0,3);
 return nearest.map(({target})=>[index+1,target] as [number,number]);
}).flat().filter(([a,b],index,all)=>a!==b&&index===all.findIndex(edge=>(edge[0]===a&&edge[1]===b)||(edge[0]===b&&edge[1]===a))),
 ...[1,5,9,13,17,21].map(index=>[0,index] as [number,number])];
class Boundary extends Component<{children:ReactNode},{failed:boolean}>{state={failed:false};static getDerivedStateFromError(){return{failed:true};}render(){return this.state.failed?<div className="scene-fallback">3D is unavailable. Explore real dependencies in the demo’s list view.</div>:this.props.children;}}
function Model({moving,progress}:{moving:boolean;progress:RefObject<{value:number}>}){
 const group=useRef<Group>(null);const time=useRef(0);
 const target=useMemo(()=>new Vector3(),[]);const pointerTarget=useMemo(()=>new Vector3(),[]);const drag=useRef({active:false,x:0,y:0,last:0,lastMove:0});const velocity=useRef({x:0,y:0});
 useFrame(({camera,pointer},delta)=>{time.current+=Math.min(delta,.05);if(group.current){const idle=Date.now()-drag.current.lastMove>900;if(moving&&idle){velocity.current.y+=(.08-velocity.current.y)*.025;}group.current.rotation.y+=velocity.current.y*delta;group.current.rotation.x+=velocity.current.x*delta;velocity.current.x*=Math.pow(.05,delta);velocity.current.y*=Math.pow(.05,delta);if(!drag.current.active)group.current.rotation.y+=progress.current.value*.0005;}
  if(moving){pointerTarget.set(pointer.x*.35,4.15+pointer.y*.18,7.1);target.lerp(pointerTarget,.08);camera.position.lerp(target,.025);camera.lookAt(0,0,0);}
 });
 const start=(event:ThreeEvent<PointerEvent>)=>{if(!group.current)return;drag.current={active:true,x:event.clientX,y:event.clientY,last:Date.now(),lastMove:Date.now()};(event.nativeEvent.target as HTMLElement).setPointerCapture?.(event.pointerId);};
 const move=(event:ThreeEvent<PointerEvent>)=>{if(!drag.current.active||!group.current)return;const dx=event.clientX-drag.current.x,dy=event.clientY-drag.current.y;group.current.rotation.y+=dx*.008;group.current.rotation.x=Math.max(-.9,Math.min(.9,group.current.rotation.x+dy*.008));velocity.current={x:dy*.008,y:dx*.008};drag.current.x=event.clientX;drag.current.y=event.clientY;drag.current.lastMove=Date.now();};
 const end=(event:ThreeEvent<PointerEvent>)=>{drag.current.active=false;(event.nativeEvent.target as HTMLElement).releasePointerCapture?.(event.pointerId);};
 return <group ref={group} rotation={[0,-.35,0]} onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end}>
  <mesh position={[0,0,0]}>
   <sphereGeometry args={[.34,32,32]}/><meshPhysicalMaterial color="#bdbdbd" metalness={.12} roughness={.2} clearcoat={1} emissive="#555555" emissiveIntensity={.42}/>
   <mesh position={[0,-.47,0]} rotation={[-Math.PI/2,0,0]}><ringGeometry args={[.43,.47,48]}/><meshBasicMaterial color="#dddddd" transparent opacity={.82}/></mesh>
  </mesh>
  {edges.map(([a,b],i)=><Signal key={i} start={positions[a]} end={positions[b]}/>)}
  {positions.map((p,i)=><group key={i} position={p}>
   {i>0&&<mesh>
    <sphereGeometry args={[i%5===0?.16:.105,20,20]}/>
    <meshPhysicalMaterial
      color={i%5===0?'#aaaaaa':'#f5f5f5'}
      metalness={.28}
      roughness={.19}
      clearcoat={1}
      clearcoatRoughness={.12}
      emissive="#333333"
      emissiveIntensity={i%5===0?.22:.1}
    />
   </mesh>}
  </group>)}
 </group>;
}
function Signal({start,end}:{start:Point;end:Point}){
 const points=useMemo(()=>[new Vector3(...start),new Vector3(...end)],[start,end]);
 return <Line points={points} color="#bdbdbd" lineWidth={.8} transparent opacity={.58}/>;
}
export default function Observatory(props:{moving:boolean;progress:RefObject<{value:number}>}){
 return <Boundary><Canvas role="img" onCreated={({camera})=>camera.lookAt(0,0,0)} camera={{position:[0,4.4,6.8],fov:39}} dpr={[1,1.35]} frameloop={props.moving?'always':'demand'} gl={{antialias:true,powerPreference:'low-power'}} aria-label="Interactive rotating spherical network">
  <ambientLight intensity={1.1}/><directionalLight position={[3,6,3]} intensity={3.5} color="#ffffff"/><pointLight position={[-4,1,-2]} intensity={16} color="#aaaaaa"/>
  <Model {...props}/>
 </Canvas></Boundary>;
}
