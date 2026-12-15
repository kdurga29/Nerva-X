import type { NextConfig } from 'next';
const config: NextConfig = {
  output: 'standalone',
  turbopack: { root: process.cwd() },
  poweredByHeader: false,
  experimental: { proxyTimeout: 240000, cpus: 1, webpackMemoryOptimizations: true },
  async headers() {
    return [{source: '/:path*', headers: [
      {key:'X-Content-Type-Options', value:'nosniff'},
      {key:'Referrer-Policy', value:'same-origin'},
      {key:'X-Frame-Options', value:'DENY'},
      {key:'Permissions-Policy', value:'camera=(), microphone=(), geolocation=()'}
    ]},{source:'/api/:path*',headers:[{key:'X-Robots-Tag',value:'noindex, nofollow, noarchive'}]}];
  }
};
export default config;
