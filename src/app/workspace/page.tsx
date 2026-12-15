import {getAuthSession} from '@/auth';
import {redirect} from 'next/navigation';
import {Workspace} from '@/components/workspace';
import {pageMetadata} from '@/lib/seo';

export const dynamic = 'force-dynamic';
export const metadata=pageMetadata('Private Workspace | Nerva X','Authenticated Nerva X workspace for repository snapshots, impact analysis and regression evidence.','/workspace',true);

export default async function WorkspacePage(){
 const auth=await getAuthSession();
 if (!auth?.user) redirect('/login');
 return <Workspace authenticated/>;
}
