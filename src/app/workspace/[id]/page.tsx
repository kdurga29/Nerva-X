import {getAuthSession} from '@/auth';
import {redirect} from 'next/navigation';
import { Workspace } from '@/components/workspace';
import {pageMetadata} from '@/lib/seo';

export const dynamic = 'force-dynamic';
export const metadata=pageMetadata('Private Project Workspace | Nerva X','Private Nerva X project workspace for source snapshots and code impact analysis.','/workspace/project',true);

export default async function ProjectPage({params}:{params:Promise<{id:string}>}){const auth=await getAuthSession();if(!auth?.user)redirect('/login');const {id}=await params;return <Workspace projectId={id} authenticated/>;}
