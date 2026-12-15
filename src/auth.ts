import type {NextAuthOptions, Session} from 'next-auth';
import GoogleProvider from 'next-auth/providers/google';
import GitHubProvider from 'next-auth/providers/github';
import {getServerSession} from 'next-auth/next';

async function verifiedGithubEmail(accessToken: string | undefined, email: unknown) {
  if (!accessToken || typeof email !== 'string' || !email.includes('@')) return false;
  try {
    const response = await fetch('https://api.github.com/user/emails', {
      headers: {Authorization: `Bearer ${accessToken}`, Accept: 'application/vnd.github+json', 'User-Agent': 'NervaX-auth'},
      signal: AbortSignal.timeout(5000),
      cache: 'no-store',
    });
    if (!response.ok) return false;
    const addresses = await response.json() as unknown;
    return Array.isArray(addresses) && addresses.some(item =>
      item && typeof item === 'object' &&
      typeof (item as {email?: unknown}).email === 'string' &&
      (item as {email: string}).email.trim().toLowerCase() === email.trim().toLowerCase() &&
      (item as {verified?: unknown}).verified === true);
  } catch {
    return false;
  }
}

export const authOptions: NextAuthOptions = {
  providers: [
    GoogleProvider({
      clientId: process.env.AUTH_GOOGLE_ID || '',
      clientSecret: process.env.AUTH_GOOGLE_SECRET || '',
    }),
    GitHubProvider({
      clientId: process.env.AUTH_GITHUB_ID || '',
      clientSecret: process.env.AUTH_GITHUB_SECRET || '',
      authorization: {params: {scope: 'read:user user:email'}},
    }),
  ],
  secret: process.env.AUTH_SECRET,
  session: {strategy: 'jwt', maxAge: 60 * 60 * 24 * 7},
  pages: {signIn: '/login'},
  callbacks: {
    async signIn({account, profile}) {
      if (account?.provider === 'google') {
        return (profile as {email_verified?: unknown} | undefined)?.email_verified === true;
      }
      if (account?.provider === 'github') {
        return verifiedGithubEmail(account.access_token, (profile as {email?: unknown} | undefined)?.email);
      }
      return false;
    },
    async jwt({token, account, profile}) {
      if (account) {
        token.authProvider = account.provider;
        token.authSubject = account.providerAccountId;
        token.emailVerified = account.provider === 'google'
          ? (profile as {email_verified?: boolean} | undefined)?.email_verified === true
          : true;
        token.emailVerifiedSource = account.provider === 'google' ? 'google_profile' : 'github_api';
      }
      return token;
    },
    async session({session, token}) {
      if (session.user) {
        session.user.id = token.authSubject || token.sub || '';
        session.user.provider = token.authProvider;
        session.user.emailVerified = token.emailVerified === true;
        session.user.emailVerifiedSource = token.emailVerifiedSource;
      }
      return session;
    },
  },
};

export function getAuthSession(): Promise<Session | null> {
  return getServerSession(authOptions);
}
