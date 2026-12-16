'use client';
import {useEffect,useState} from 'react';
import {X,HelpCircle,FolderPlus,GitBranch,ScanSearch} from 'lucide-react';
const steps=[['Create a project.','Start with a focused workspace.',FolderPlus],['Connect your repository.','Import GitHub or a ZIP snapshot.',GitBranch],['Analyze a change.','Trace impact and connected tests.',ScanSearch]] as const;
export function FirstUseGuide(){
 const [open,setOpen]=useState(false);
 useEffect(()=>{setOpen(localStorage.getItem('nervax-guide-dismissed')!=='1');},[]);
 if(!open)return <button className="guide-reopen" type="button" onClick={()=>setOpen(true)}><HelpCircle size={15}/> How to use</button>;
 return <aside className="first-use-guide panel" aria-label="Get started"><button className="guide-close" type="button" aria-label="Dismiss onboarding" onClick={()=>{localStorage.setItem('nervax-guide-dismissed','1');setOpen(false)}}><X size={16}/></button><h2>Get started</h2><p className="muted">Set up your first project in a few steps.</p><ol>{steps.map(([title,body,Icon])=><li key={title}><span className="guide-step-icon"><Icon size={15}/></span><span><strong>{title}</strong><small>{body}</small></span></li>)}</ol><button className="button small" type="button" onClick={()=>{localStorage.setItem('nervax-guide-dismissed','1');setOpen(false)}}>Got it</button></aside>;
}
