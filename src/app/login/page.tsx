import { AuthForm } from '@/components/auth-form';
import {pageMetadata} from '@/lib/seo';

export const dynamic = 'force-dynamic';
export const metadata=pageMetadata('Sign In to Nerva X','Sign in securely to access your Nerva X code impact analysis workspace.','/login',true);

export default function Login(){
 return <AuthForm/>;
}
