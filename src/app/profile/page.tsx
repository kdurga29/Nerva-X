import Link from 'next/link';
import {redirect} from 'next/navigation';
import {getAuthSession} from '@/auth';
import {ProfilePhotoEditor} from '@/components/profile-photo-editor';
import {UsageDashboard} from '@/components/usage-dashboard';
import {pageMetadata} from '@/lib/seo';

export const metadata=pageMetadata('Account Settings | Nerva X','Private Nerva X account, authentication and data controls.','/profile',true);

export default async function ProfilePage(){
 const auth=await getAuthSession();
 if(!auth?.user)redirect('/login');
 const name=auth.user.name?.trim()||'User',email=auth.user.email?.trim(),verified=auth.user.emailVerified===true&&Boolean(email);
 return <div className="settings-layout"><aside className="settings-nav"><div className="settings-nav-title">Settings</div><a href="#account">General</a><a href="#appearance">Appearance</a><a className="active" href="#account">Account</a><a href="#billing">Billing and usage</a><a href="#connections">Connected accounts</a><a href="#privacy">Privacy</a></aside><section className="settings-content"><div className="settings-heading"><div><p className="eyebrow">ACCOUNT</p><h1>Settings</h1><p>Manage your profile, authentication, billing and data.</p></div></div><article className="settings-card" id="account"><h2>Profile</h2><p>Update the profile image shown across your workspace.</p><ProfilePhotoEditor initialPicture={auth.user.image?'/api/auth/avatar':null}/><div className="settings-identity"><strong>{name}</strong><span>Managed by {auth.user.provider==='github'?'GitHub':'Google'}</span></div></article><article className="settings-card" id="billing"><h2>Billing and usage</h2><UsageDashboard/></article><article className="settings-card"><h2>Authentication</h2><p>Manage how you sign in to Nerva X.</p><div className="settings-row"><span>Email</span><strong>{verified?email:'No verified email available'}</strong><em>{verified?'Verified':'Unverified'}</em></div><div className="settings-row"><span>Provider</span><strong>{auth.user.provider==='github'?'GitHub':'Google'} OAuth</strong></div></article><article className="settings-card" id="connections"><h2>Connected accounts</h2><p>External accounts used to sign in and access repositories.</p><div className="settings-row"><span>GitHub</span><strong>Authentication connection</strong><em>Connected</em></div></article><article className="settings-card" id="privacy"><h2>Data controls</h2><p>Manage your account information and privacy choices.</p><div className="settings-actions"><Link href="/account-deletion">Account deletion</Link><Link href="/cookies">Cookie preferences</Link><Link href="/privacy">Privacy policy</Link></div></article></section></div>;
}
