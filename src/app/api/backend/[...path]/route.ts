import {getAuthSession} from '@/auth';
import {createBackendToken} from '@/lib/backend-auth';

const backendUrl = process.env.CODEPULSE_API_URL || 'http://127.0.0.1:8000';

async function proxy(request: Request, context: {params: Promise<{path: string[]}>}) {
  const {path} = await context.params;
  const target = new URL('/api/' + path.join('/'), backendUrl);
  target.search = new URL(request.url).search;
  const headers = new Headers(request.headers);
  headers.delete('host');
  headers.delete('content-length');
  headers.delete('authorization');
  headers.delete('cookie');
  // This is a same-origin, server-side proxy request. Do not forward the
  // browser's Origin/Referer to the backend as if it were a direct API call;
  // direct backend requests remain protected by its origin allowlist.
  headers.delete('origin');
  headers.delete('referer');

  const accessToken = await createBackendToken(await getAuthSession());
  if (accessToken) headers.set('authorization', 'Bearer ' + accessToken);

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 240_000);
  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body: request.method === 'GET' || request.method === 'HEAD' ? undefined : await request.arrayBuffer(),
      cache: 'no-store',
      signal: controller.signal,
    });
  } finally {
    clearTimeout(timeout);
  }
  if (upstream.status === 401) {
    console.warn(JSON.stringify({
      event: 'auth_api_unauthorized',
      request_id: upstream.headers.get('x-request-id') || 'unknown',
      access_token_retrieved: Boolean(accessToken),
      authorization_forwarded: Boolean(accessToken),
    }));
  }
  const responseHeaders = new Headers(upstream.headers);
  responseHeaders.delete('content-encoding');
  responseHeaders.delete('content-length');
  return new Response(upstream.body, {status: upstream.status, headers: responseHeaders});
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
