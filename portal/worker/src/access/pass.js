/* Cloudflare Access JWT verification logic for the portal. */

const KEY_CACHE = new Map();

function parseJwt(token) {
  const parts = token.split('.');
  if (parts.length !== 3) return null;
  try {
    const header = JSON.parse(atob(parts[0].replace(/-/g, '+').replace(/_/g, '/')));
    const claims = JSON.parse(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')));
    return { header, claims, encodedHeader: parts[0], encodedPayload: parts[1], signature: parts[2] };
  } catch (e) {
    return null;
  }
}

async function getPublicKey(teamDomain, kid) {
  const cacheKey = `${teamDomain}:${kid}`;
  if (KEY_CACHE.has(cacheKey)) {
    return KEY_CACHE.get(cacheKey);
  }
  try {
    const res = await fetch(`https://${teamDomain}/cdn-cgi/access/certs`);
    if (!res.ok) return null;
    const data = await res.json();
    const keys = data.keys || [];
    for (const k of keys) {
      if (k.kid) {
        const imported = await crypto.subtle.importKey(
          'jwk',
          k,
          { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' },
          false,
          ['verify']
        );
        KEY_CACHE.set(`${teamDomain}:${k.kid}`, imported);
      }
    }
    return KEY_CACHE.get(cacheKey) || null;
  } catch (e) {
    return null;
  }
}

// A key (service token) may only reach the program addresses and only when it is listed in PROGRAM_KEYS.
function programAccess(claims, request, env) {
  const keys = (env.PROGRAM_KEYS || '').split(',').map(k => k.trim()).filter(Boolean);
  const path = new URL(request.url).pathname;
  if (!keys.includes(claims.common_name) || !path.startsWith('/api/programs/')) {
    return { ok: false, status: 403, message: 'You have no access with this account.' };
  }
  return { ok: true };
}

export async function verifyPass(request, env) {
  const teamDomain = env.ACCESS_TEAM_DOMAIN;
  const expectedAud = env.ACCESS_APP_AUD;
  const allowedEmailsStr = env.PORTAL_SIGNIN_ALLOWED_EMAILS;

  if (!teamDomain || !expectedAud) {
    return { ok: false, status: 401, message: 'Please sign in.' };
  }

  const cookieHeader = request.headers.get('cookie') || '';
  let rawToken = null;
  const cookies = cookieHeader.split(';');
  for (const cookie of cookies) {
    const [name, ...rest] = cookie.trim().split('=');
    if (name === 'CF_Authorization') {
      rawToken = rest.join('=');
      break;
    }
  }
  if (!rawToken) {
    rawToken = request.headers.get('cf-access-jwt-assertion');
  }

  if (!rawToken) {
    return { ok: false, status: 401, message: 'Please sign in.' };
  }

  const parsed = parseJwt(rawToken);
  if (!parsed) {
    return { ok: false, status: 401, message: 'Please sign in.' };
  }

  const { header, claims, encodedHeader, encodedPayload, signature } = parsed;

  if (header.alg !== 'RS256') {
    return { ok: false, status: 401, message: 'Please sign in.' };
  }

  if (claims.iss !== `https://${teamDomain}`) {
    return { ok: false, status: 401, message: 'Please sign in.' };
  }

  const aud = claims.aud;
  if (!Array.isArray(aud) || !aud.includes(expectedAud)) {
    return { ok: false, status: 401, message: 'Please sign in.' };
  }

  const now = Math.floor(Date.now() / 1000);
  if (typeof claims.exp !== 'number' || claims.exp <= now) {
    return { ok: false, status: 401, message: 'Please sign in.' };
  }

  const pubKey = await getPublicKey(teamDomain, header.kid);
  if (!pubKey) {
    return { ok: false, status: 401, message: 'Please sign in.' };
  }

  try {
    const dataToVerify = new TextEncoder().encode(`${encodedHeader}.${encodedPayload}`);
    const sigBytes = Uint8Array.from(atob(signature.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
    const valid = await crypto.subtle.verify(
      'RSASSA-PKCS1-v1_5',
      pubKey,
      sigBytes,
      dataToVerify
    );
    if (!valid) {
      return { ok: false, status: 401, message: 'Please sign in.' };
    }
  } catch (e) {
    return { ok: false, status: 401, message: 'Please sign in.' };
  }

  const email = claims.email;
  if (email && typeof email === 'string') {
    const allowedEmails = (allowedEmailsStr || '').split(',').map(e => e.trim().toLowerCase()).filter(Boolean);
    if (!allowedEmails.includes(email.toLowerCase())) {
      return { ok: false, status: 403, message: 'You have no access with this account.' };
    }
    return { ok: true };
  }

  if (typeof claims.common_name === 'string' && claims.common_name) {
    return programAccess(claims, request, env);
  }

  return { ok: false, status: 401, message: 'Please sign in.' };
}
