import {redirect} from 'next/navigation';
import {getAuthSession} from '@/auth';
import {SettingsPage} from '@/components/settings-page';
import {pageMetadata} from '@/lib/seo';

export const metadata=pageMetadata('Account Settings | Nerva X','Private Nerva X account, authentication and data controls.','/profile',true);

export default async function ProfilePage(){
 const auth=await getAuthSession();
 if(!auth?.user)redirect('/login');
 const name=auth.user.name?.trim()||auth.user.username?.trim()||'User';
 const email=auth.user.email?.trim()||'';
 return <SettingsPage name={name} email={email} picture={null} provider={auth.user.provider}/>;
}
