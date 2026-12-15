import {NextRequest,NextResponse} from 'next/server';

export function proxy(request:NextRequest){
 const nonce=Buffer.from(crypto.randomUUID()).toString('base64');
 const development=process.env.NODE_ENV==='development';
 const clarityHosts=['https://www.clarity.ms','https://c.bing.com',...Array.from('abcdefghijklmnopqrstuvwxyz',letter=>`https://${letter}.clarity.ms`)].join(' ');
 const policy=["default-src 'self'",`script-src 'self' https://sdk.cashfree.com https://www.googletagmanager.com https://www.clarity.ms 'nonce-${nonce}' 'strict-dynamic'${development?" 'unsafe-eval'":''}`,
  "style-src 'self' 'unsafe-inline'", `img-src 'self' blob: data: https://www.google-analytics.com ${clarityHosts}`, "font-src 'self'", `connect-src 'self' https://sandbox.cashfree.com https://sdk.cashfree.com https://www.google-analytics.com https://region1.google-analytics.com ${clarityHosts}`,
  "object-src 'none'", "base-uri 'self'", "form-action 'self' https://sandbox.cashfree.com", "frame-src 'self' https://sandbox.cashfree.com", "frame-ancestors 'none'"].join('; ');
 const headers=new Headers(request.headers);
 headers.set('x-nonce',nonce);headers.set('Content-Security-Policy',policy);
 const response=NextResponse.next({request:{headers}});
 response.headers.set('Content-Security-Policy',policy);
 const privatePath=request.nextUrl.pathname.startsWith('/workspace')||request.nextUrl.pathname.startsWith('/profile')||request.nextUrl.pathname.startsWith('/login')||request.nextUrl.pathname.startsWith('/register');
 response.headers.set('Cache-Control',privatePath?'private, no-store':'public, max-age=300, s-maxage=600, stale-while-revalidate=86400');
 if(process.env.CODEPULSE_ENV==='production')response.headers.set('Strict-Transport-Security','max-age=31536000');
 return response;
}
export const config={matcher:['/((?!api|_next/static|_next/image|favicon.ico|icon.svg|robots.txt|sitemap.xml|opengraph-image).*)']};
