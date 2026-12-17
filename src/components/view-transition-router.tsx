'use client';

import {useRouter} from 'next/navigation';
import {useEffect} from 'react';

export function ViewTransitionRouter(){
 const router=useRouter();
 useEffect(()=>{
  function onClick(event:MouseEvent){
   if(event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
   const target=event.target as HTMLElement|null;
   const link=target?.closest<HTMLAnchorElement>('a.project-card[href^="/workspace/"]');
   if(!link)return;
   event.preventDefault();
   const run=()=>router.push(link.pathname+link.search+link.hash);
   const transition=(document as Document&{startViewTransition?: (callback:()=>void)=>unknown}).startViewTransition;
   if(transition&&!matchMedia('(prefers-reduced-motion: reduce)').matches)transition(run);else run();
  }
  document.addEventListener('click',onClick);
  return()=>document.removeEventListener('click',onClick);
 },[router]);
 return null;
}
