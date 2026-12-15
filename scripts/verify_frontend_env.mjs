// Fail closed before serving the production frontend; values are never printed.
const required = (name) => {
  const value = (process.env[name] || '').trim();
  if (!value) throw new Error(`${name} is required in production.`);
  return value;
};

const httpsOrigin = (name, allowLocal = false) => {
  const value = required(name);
  let parsed;
  try { parsed = new URL(value); } catch { throw new Error(`${name} must be a valid URL.`); }
  const local = ['localhost', '127.0.0.1'].includes(parsed.hostname);
  if ((parsed.protocol !== 'https:' && !(allowLocal && parsed.protocol === 'http:' && local)) ||
      parsed.username || parsed.password || parsed.search || parsed.hash || parsed.pathname !== '/') {
    throw new Error(`${name} must be an HTTPS origin without credentials, path, query, or fragment.`);
  }
  return value;
};

if (process.env.NODE_ENV === 'production') {
  for (const name of ['AUTH_SECRET', 'AUTH_BACKEND_SECRET', 'AUTH_GOOGLE_ID', 'AUTH_GOOGLE_SECRET', 'AUTH_GITHUB_ID', 'AUTH_GITHUB_SECRET']) {
    if (required(name).length < (name.includes('SECRET') ? 32 : 1)) throw new Error(`${name} is too short for production.`);
  }
  httpsOrigin('NEXTAUTH_URL');
  httpsOrigin('CODEPULSE_API_URL');
}
