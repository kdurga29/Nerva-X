'use client';
import { create } from 'zustand';
export type Theme='light'|'dark'|'system';
type State = {theme:Theme;motion:boolean;setTheme:(t:Theme)=>void;setMotion:(v:boolean)=>void};
export function resolveTheme(theme:Theme){return theme==='system'?(window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):theme;}
function applyTheme(theme:Theme){document.documentElement.dataset.theme=resolveTheme(theme);document.documentElement.dataset.themePreference=theme;}
export const usePreferences=create<State>((set)=>({theme:'system',motion:true,
  setTheme:(theme)=>{applyTheme(theme);localStorage.setItem('nervax-theme',theme);set({theme});},
  setMotion:(motion)=>{document.documentElement.dataset.motion=motion?'full':'reduced';set({motion});}}));
