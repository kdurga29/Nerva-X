import {SignJWT} from 'jose';
import type {Session} from 'next-auth';

const encoder = new TextEncoder();

export async function createBackendToken(session: Session | null) {
  const user = session?.user;
  if (!user?.id || !user.provider || !user.email) return null;
  const secret = process.env.AUTH_BACKEND_SECRET;
  if (!secret || secret.length < 32) throw new Error('AUTH_BACKEND_SECRET is not configured.');
  return new SignJWT({
    email: user.email,
    email_verified: user.emailVerified === true,
    email_verified_source: user.emailVerifiedSource,
    provider: user.provider,
  })
    .setProtectedHeader({alg: 'HS256', typ: 'JWT'})
    .setIssuer('codepulse-frontend')
    .setAudience('codepulse-api')
    .setSubject(user.id)
    .setIssuedAt()
    .setExpirationTime('5m')
    .sign(encoder.encode(secret));
}
