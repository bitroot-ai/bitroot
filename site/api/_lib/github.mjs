// A token for the feedback repo (ADR 0073). Reports are filed by the "BitRoot Reports"
// GitHub App, so issues show as opened by the app's bot, not by the owner's account.
// Environment: GH_APP_ID, GH_APP_INSTALLATION_ID and GH_APP_PRIVATE_KEY (the app's PEM
// key). Until those are set, FEEDBACK_TOKEN (a personal token) is used as before.

import crypto from 'node:crypto';

let cached = null; // { token, until }

const b64 = v => Buffer.from(typeof v === 'string' ? v : JSON.stringify(v)).toString('base64url');

function appJwt(appId, pem) {
  const now = Math.floor(Date.now() / 1000);
  const head = b64({ alg: 'RS256', typ: 'JWT' });
  const body = b64({ iat: now - 60, exp: now + 540, iss: String(appId) });
  const sig = crypto.sign('RSA-SHA256', Buffer.from(`${head}.${body}`), pem).toString('base64url');
  return `${head}.${body}.${sig}`;
}

export async function githubToken() {
  const id = (process.env.GH_APP_ID || '').trim();
  const inst = (process.env.GH_APP_INSTALLATION_ID || '').trim();
  const pem = (process.env.GH_APP_PRIVATE_KEY || '').replace(/\\n/g, '\n').trim();
  if (!id || !inst || !pem) return process.env.FEEDBACK_TOKEN || null;
  if (cached && cached.until > Date.now() + 60_000) return cached.token;
  const r = await fetch(`https://api.github.com/app/installations/${inst}/access_tokens`, {
    method: 'POST',
    headers: { authorization: `Bearer ${appJwt(id, pem)}`, accept: 'application/vnd.github+json',
               'user-agent': 'bitroot-site' },
  });
  if (!r.ok) {
    console.error('github app token failed:', r.status);
    return process.env.FEEDBACK_TOKEN || null;
  }
  const j = await r.json();
  cached = { token: j.token, until: Date.parse(j.expires_at) };
  return cached.token;
}
