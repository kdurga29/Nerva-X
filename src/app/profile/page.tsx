import {getAuthSession} from '@/auth';
import {redirect} from 'next/navigation';
import {ProfilePhotoEditor} from '@/components/profile-photo-editor';
import {pageMetadata} from '@/lib/seo';
export const metadata=pageMetadata('Account Profile | Nerva X','Private Nerva X account profile and authentication settings.','/profile',true);

export default async function ProfilePage() {
  const auth = await getAuthSession();
  if (!auth?.user) redirect('/login');
  const name = auth.user.name?.trim() || 'User';
  const email = auth.user.email?.trim();
  const verified = auth.user.emailVerified === true && Boolean(email);

  return <section className="container section profile-page">
    <div className="profile-page-card">
      <h1>My Profile</h1>
      <div className="profile-page-identity">
        <ProfilePhotoEditor initialPicture={auth.user.image ? '/api/auth/avatar' : null}/>
        <div><strong>{name}</strong><span>Managed by {auth.user.provider === 'github' ? 'GitHub' : 'Google'}</span></div>
      </div>
      <div className="profile-page-email"><div><span>Email address</span><strong>{verified ? email : 'No verified email available'}</strong></div><span className="profile-page-managed">OAuth account</span></div>
    </div>
  </section>;
}
