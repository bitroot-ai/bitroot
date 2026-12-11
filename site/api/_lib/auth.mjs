// Shared sign-in helpers for the tester pages (ADR 0069, 0070). Files under api/_lib are
// not routes. No database: OAuth state and sessions are HMAC-signed tokens.
//
// Environment: SESSION_SECRET (random, 32+ chars); GITHUB_CLIENT_ID/SECRET and
// GOOGLE_CLIENT_ID/SECRET (OAuth apps). Optional: RESEND_API_KEY, MAIL_FROM and
// ADMIN_EMAIL, to email the owner each report's sender.

import crypto from 'node:crypto';

export const TERMS_VERSION = '2026-12-09';
export const COOKIE = 'br_tester';
const LINK_MINUTES = 15;
const SESSION_DAYS = 30;

function secret() {
  const s = process.env.SESSION_SECRET || '';
  if (s.length < 32) throw new Error('SESSION_SECRET is not set');
  return s;
}

const b64 = buf => Buffer.from(buf).toString('base64url');

export function sign(payload) {
  const body = b64(JSON.stringify(payload));
  const mac = b64(crypto.createHmac('sha256', secret()).update(body).digest());
  return `${body}.${mac}`;
}

export function verify(token, purpose) {
  if (typeof token !== 'string' || !token.includes('.')) return null;
  const [body, mac] = token.split('.', 2);
  const want = b64(crypto.createHmac('sha256', secret()).update(body).digest());
  const a = Buffer.from(mac), b = Buffer.from(want);
  if (a.length !== b.length || !crypto.timingSafeEqual(a, b)) return null;
  let data;
  try { data = JSON.parse(Buffer.from(body, 'base64url').toString()); } catch { return null; }
  if (data.p !== purpose || typeof data.exp !== 'number' || data.exp < Date.now()) return null;
  return data;
}

export const stateToken = provider =>
  sign({ p: 'state', provider, terms: TERMS_VERSION, n: crypto.randomBytes(8).toString('hex'),
         exp: Date.now() + LINK_MINUTES * 60_000 });

export const sessionToken = who =>
  sign({ p: 'session', ...who, terms: TERMS_VERSION, exp: Date.now() + SESSION_DAYS * 86_400_000 });

export function readSession(req) {
  const raw = String(req.headers.cookie || '');
  const hit = raw.split(/;\s*/).find(c => c.startsWith(`${COOKIE}=`));
  return hit ? verify(decodeURIComponent(hit.slice(COOKIE.length + 1)), 'session') : null;
}

export function cookie(name, token, maxAgeSeconds) {
  return `${name}=${encodeURIComponent(token)}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAgeSeconds}`;
}

export function readCookie(req, name) {
  const hit = String(req.headers.cookie || '').split(/;\s*/).find(c => c.startsWith(`${name}=`));
  return hit ? decodeURIComponent(hit.slice(name.length + 1)) : null;
}

export function sessionCookie(token, maxAgeSeconds) {
  return `${COOKIE}=${encodeURIComponent(token)}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAgeSeconds}`;
}

export const SESSION_MAX_AGE = SESSION_DAYS * 86_400;

// Best effort per warm instance.
const recent = new Map();
export function limited(key, perMinute) {
  const now = Date.now();
  const hits = (recent.get(key) || []).filter(t => now - t < 60_000);
  hits.push(now);
  recent.set(key, hits);
  if (recent.size > 5000) recent.clear();
  return hits.length > perMinute;
}

export async function sendMail(to, subject, text) {
  const key = process.env.RESEND_API_KEY, from = process.env.MAIL_FROM;
  if (!key || !from) return false;
  const r = await fetch('https://api.resend.com/emails', {
    method: 'POST',
    headers: { authorization: `Bearer ${key}`, 'content-type': 'application/json' },
    body: JSON.stringify({ from, to: [to], subject, text }),
  });
  return r.ok;
}

export const clientIp = req => String(req.headers['x-forwarded-for'] || '').split(',')[0].trim();

export const STATE_COOKIE = 'br_oauth';

export function redirectUri(req, provider) {
  return `https://${req.headers.host}/api/callback?provider=${provider}`;
}

// Avatars a tester can pick (ADR 0072). Stored in the session as an index.
export const AVATARS = ['🦊', '🐼', '🐙', '🦉', '🐢', '🐝', '🦄', '🐧', '🐳', '🦖', '🌵', '🚀'];
export const avatarOf = s => {
  const n = Number(s && s.avatar);
  return Number.isInteger(n) && n >= 0 && n < AVATARS.length ? n : null;
};

// A stable, non-reversible id for a tester, written into each of their issues so the
// portal can list them. It is an HMAC, so it reveals no email and cannot be forged.
export function testerRef(who) {
  const id = who.provider === 'github' ? `gh:${String(who.login).toLowerCase()}`
    : who.provider === 'google' ? `go:${String(who.email).toLowerCase()}`
    : `gu:${who.id}`;
  return crypto.createHmac('sha256', secret()).update(`ref|${id}`).digest('hex').slice(0, 16);
}
