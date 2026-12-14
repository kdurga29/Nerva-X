'use client';
import { create } from 'zustand';
type State = {theme:'light'|'dark';motion:boolean;setTheme:(t:'light'|'dark')=>void;setMotion:(v:boolean)=>void};
export const usePreferences=create<State>((set)=>({theme:'light',motion:true,
  setTheme:(theme)=>{document.documentElement.dataset.theme=theme;localStorage.setItem('nervax-theme',theme);set({theme});},
  setMotion:(motion)=>{document.documentElement.dataset.motion=motion?'full':'reduced';set({motion});}}));
