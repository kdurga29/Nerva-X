import type { SVGProps } from 'react';

export function OAuthProviderIcon({provider}:{provider:'google'|'github'}) {
  if(provider==='google') return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path fill="currentColor" d="M21.35 12.23c0-.72-.06-1.42-.18-2.1H12v3.98h5.23a4.48 4.48 0 0 1-1.94 2.94v2.43h3.14c1.84-1.69 2.92-4.18 2.92-7.25Z"/>
      <path fill="currentColor" d="M12 21.6c2.64 0 4.86-.88 6.48-2.38l-3.14-2.43c-.87.58-1.98.93-3.34.93-2.56 0-4.73-1.73-5.51-4.06H3.25v2.5A9.78 9.78 0 0 0 12 21.6Z"/>
      <path fill="currentColor" d="M6.49 13.66a5.9 5.9 0 0 1 0-3.76V7.4H3.25a9.78 9.78 0 0 0 0 8.76l3.24-2.5Z"/>
      <path fill="currentColor" d="M12 5.84c1.44 0 2.73.5 3.75 1.49l2.81-2.81C16.85 2.92 14.64 1.9 12 1.9a9.78 9.78 0 0 0-8.75 5.5l3.24 2.5c.78-2.33 2.95-4.06 5.51-4.06Z"/>
    </svg>
  );
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path fill="currentColor" d="M12 .9a11.1 11.1 0 0 0-3.51 21.63c.56.1.76-.24.76-.54v-2.08c-3.1.67-3.76-1.32-3.76-1.32-.5-1.29-1.24-1.63-1.24-1.63-1.02-.7.08-.69.08-.69 1.13.08 1.73 1.16 1.73 1.16 1 .1.75 2.5 3.88 1.77.1-.73.4-1.23.7-1.51-2.48-.28-5.09-1.24-5.09-5.52 0-1.22.44-2.21 1.16-2.99-.12-.28-.5-1.42.11-2.95 0 0 .95-.3 3.06 1.14a10.6 10.6 0 0 1 5.57 0c2.12-1.44 3.06-1.14 3.06-1.14.61 1.53.23 2.67.11 2.95.72.78 1.16 1.77 1.16 2.99 0 4.29-2.62 5.23-5.11 5.51.4.35.76 1.03.76 2.08v3.23c0 .3.2.65.77.54A11.1 11.1 0 0 0 12 .9Z"/>
    </svg>
  );
}

export function PulseMark(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 32 32" fill="none" aria-hidden="true" {...props}>
      <rect width="32" height="32" rx="9" fill="currentColor" />
      <path
        d="M7 17h4l2.1-6 4.1 12 2.8-8H25"
        stroke="var(--pulse-mark-ink, #fff)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
