"""Opaque, expiring sessions; scrypt passwords; bounded shared rate limiting."""
import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from collections import OrderedDict
from urllib.parse import urlsplit
from fastapi import HTTPException, Request
from sqlalchemy import select
from codepulse.storage import LoginSession, OAuthIdentity, User, lock_record, session
import jwt

COOKIE = 'codepulse_session'
_buckets = OrderedDict()
_lock = threading.Lock()
logger = logging.getLogger('codepulse.security')


def production():
    return os.getenv('CODEPULSE_ENV') == 'production'


def production_origins():
    """Reject unusable or unsafe origin configuration before opening storage."""
    values=os.getenv('CODEPULSE_ALLOWED_ORIGINS','').split(',')
    for value in values:
        try:
            parsed=urlsplit(value)
            valid=(value==value.strip() and not any(character.isspace() for character in value)
                   and parsed.scheme=='https' and bool(parsed.hostname)
                   and parsed.username is None and parsed.password is None
                   and not parsed.path and '?' not in value and '#' not in value and '*' not in value
                   and (parsed.port is None or 1<=parsed.port<=65535))
        except ValueError:
            valid=False
        if not valid:
            raise RuntimeError('Production requires explicit HTTPS origins without credentials, paths, queries or wildcards.')
    return tuple(values)


def validate_production(factory):
    from codepulse.storage import database_url
    from sqlalchemy import text
    if not str(database_url()).startswith('postgresql') or not os.getenv('CODEPULSE_REDIS_URL'):
        raise RuntimeError('Production requires PostgreSQL, Redis and explicit database migrations.')
    if len(os.getenv('AUTH_BACKEND_SECRET', '')) < 32:
        raise RuntimeError('Production requires a strong AUTH_BACKEND_SECRET shared with the frontend.')
    production_origins()
    if os.getenv('CODEPULSE_JOB_BACKEND')!='redis':
        raise RuntimeError('Production requires durable Redis background workers.')
    with factory() as db:
        flags=db.execute(text("SELECT rolsuper,rolcreatedb,rolcreaterole,has_schema_privilege(current_user,'public','CREATE') FROM pg_roles WHERE rolname=current_user")).first()
        if not flags or not all(value is False for value in flags):
            raise RuntimeError('Production requires a restricted PostgreSQL runtime role; use a separate migration owner.')


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return salt + ':' + digest


def verify_password(password, encoded):
    return hmac.compare_digest(password_hash(password, encoded.split(':')[0]), encoded)


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


DUMMY_PASSWORD = password_hash('invalid-account-dummy-password')


_AUTH_ISSUER = 'codepulse-frontend'
_AUTH_AUDIENCE = 'codepulse-api'


def _authjs_claims(token, request_id='unknown'):
    if not isinstance(token, str) or not token.strip():
        raise HTTPException(401, 'Invalid OAuth session.')
    secret = os.getenv('AUTH_BACKEND_SECRET', '')
    if len(secret) < 32:
        raise HTTPException(503, 'OAuth backend authentication is not configured.')
    try:
        claims = jwt.decode(token, secret, algorithms=['HS256'], issuer=_AUTH_ISSUER,
                           audience=_AUTH_AUDIENCE, leeway=30,
                           options={'require': ['exp', 'iat', 'sub', 'iss', 'aud']})
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, 'OAuth session expired.') from None
    except jwt.PyJWTError:
        raise HTTPException(401, 'Invalid OAuth session.') from None
    provider = claims.get('provider')
    if provider not in {'google', 'github'} or not isinstance(claims.get('sub'), str):
        raise HTTPException(401, 'Invalid OAuth session.')
    return claims


def _authjs_user(claims, request_id='unknown'):
    provider = claims['provider']
    subject = claims['sub']
    email = claims.get('email')
    email = email.strip().casefold() if isinstance(email, str) and '@' in email else None
    verified = (claims.get('email_verified') is True and
                claims.get('email_verified_source') in {'google_profile', 'github_api'})
    with session() as db:
        identity = db.scalar(select(OAuthIdentity).where(
            OAuthIdentity.provider == provider, OAuthIdentity.subject == subject))
        if identity:
            user = db.get(User, identity.user_id)
            if user:
                return user
        user = db.scalar(select(User).where(User.email == email)) if verified and email else None
        if not user:
            if production() and os.getenv('CODEPULSE_PUBLIC_REGISTRATION') != '1':
                raise HTTPException(403, 'Account registration is disabled.')
            user = User(email=(email if verified and email else
                              f'oauth+{provider}+{hashlib.sha256(subject.encode()).hexdigest()}@accounts.codepulse.invalid'),
                        password=password_hash(secrets.token_urlsafe(48)))
            db.add(user)
            db.flush()
        db.add(OAuthIdentity(user_id=user.id, provider=provider, subject=subject,
                             email=email, email_verified=verified))
        try:
            db.commit()
        except Exception:
            db.rollback()
            identity = db.scalar(select(OAuthIdentity).where(
                OAuthIdentity.provider == provider, OAuthIdentity.subject == subject))
            if not identity:
                raise
            user = db.get(User, identity.user_id)
        return user


def current_user(request: Request):
    authorization = request.headers.get('authorization', '')
    if authorization.lower().startswith('bearer '):
        request_id = getattr(request.state, 'request_id', 'unknown')
        return _authjs_user(_authjs_claims(authorization[7:].strip(), request_id), request_id)
    logger.warning('oauth_auth_rejected request_id=%s reason=missing_bearer',
                   getattr(request.state, 'request_id', 'unknown'))
    raise HTTPException(401, 'Sign in with Google or GitHub to continue.')


def rate_limit(key, limit=60, seconds=60):
    redis_url = os.getenv('CODEPULSE_REDIS_URL')
    if redis_url:
        import redis
        try:
            client = redis.Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
            # Atomic increment and expiry; no permanent bucket after a crashed request.
            count = client.eval("local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return n", 1,
                                'codepulse:rate:' + token_digest(key), seconds)
        except redis.RedisError:
            raise HTTPException(503, 'Rate limiting service unavailable.')
    else:
        if production():
            raise HTTPException(503, 'Shared rate limiter is required.')
        now = time.monotonic()
        with _lock:
            count, expiry = _buckets.pop(key, (0, now + seconds))
            if now >= expiry:
                count, expiry = 0, now + seconds
            count += 1
            _buckets[key] = (count, expiry)
            if len(_buckets) > 10000:
                _buckets.popitem(last=False)
    if count > limit:
        raise HTTPException(429, 'Too many requests. Try again later.', headers={'Retry-After': str(seconds)})


def create_login(db, user, response):
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(digest=token_digest(token), user_id=user.id, expires=time.time() + 86400))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=86400, httponly=True, secure=production(), samesite='strict', path='/')
