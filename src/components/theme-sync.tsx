'use client';

import {useEffect} from 'react';
import {usePreferences,type Theme} from '@/lib/store';

export function ThemeSync(){
 const {theme,setTheme}=usePreferences();
 useEffect(()=>{
  const stored=localStorage.getItem('nervax-theme');
  const initial:Theme=stored==='light'||stored==='dark'||stored==='system'?stored:'system';
  if(initial!==theme)setTheme(initial);
  const media=window.matchMedia('(prefers-color-scheme: dark)');
  const onChange=()=>{if((localStorage.getItem('nervax-theme')||initial)==='system')setTheme('system');};
  media.addEventListener?.('change',onChange);
  return ()=>media.removeEventListener?.('change',onChange);
 },[setTheme,theme]);
 return null;
}
