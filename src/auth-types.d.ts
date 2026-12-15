import 'next-auth';
import 'next-auth/jwt';

declare module 'next-auth' {
  interface Session {
    user: {
      id: string;
      provider?: string;
      emailVerified?: boolean;
      emailVerifiedSource?: string;
    } & DefaultSession['user'];
  }
}

declare module 'next-auth/jwt' {
  interface JWT {
    authProvider?: string;
    authSubject?: string;
    emailVerified?: boolean;
    emailVerifiedSource?: string;
  }
}
