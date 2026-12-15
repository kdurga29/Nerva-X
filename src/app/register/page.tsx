import { AuthForm } from '@/components/auth-form';
import {pageMetadata} from '@/lib/seo';

export const dynamic = 'force-dynamic';
export const metadata=pageMetadata('Create a Nerva X Account','Create a secure Nerva X account for code change impact analysis and repository review.','/register',true);

export default function Register(){
 return <AuthForm register/>;
}
