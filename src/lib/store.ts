'use client';
import { create } from 'zustand';
type Theme='light'|'dark'|'system';
type State = {theme:Theme;motion:boolean;setTheme:(t:Theme)=>void;setMotion:(v:boolean)=>void};
function applyTheme(theme:Theme){const resolved=theme==='system'?(window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):theme;document.documentElement.dataset.theme=resolved;document.documentElement.dataset.themePreference=theme;}
export const usePreferences=create<State>((set)=>({theme:'system',motion:true,
  setTheme:(theme)=>{applyTheme(theme);localStorage.setItem('nervax-theme',theme);set({theme});},
  setMotion:(motion)=>{document.documentElement.dataset.motion=motion?'full':'reduced';set({motion});}}));
