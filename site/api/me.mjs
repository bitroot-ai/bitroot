// GET /api/me: who is signed in. POST /api/me {avatar}: change avatar; POST /api/me {}:
// sign out (ADR 0070, 0072).

import { AVATARS, SESSION_MAX_AGE, avatarOf, readSession, sessionCookie, sessionToken } from './_lib/auth.mjs';

export default function handler(req, res) {
  res.setHeader('cache-control', 'no-store');
  let s = null;
  try { s = readSession(req); } catch { s = null; }
  if (req.method === 'POST') {
    const b = typeof req.body === 'object' && req.body ? req.body : {};
    if (s && b.avatar !== undefined) {
      const avatar = avatarOf({ avatar: b.avatar });
      if (avatar === null) return res.status(400).json({ error: 'Unknown avatar.' });
      const { p, exp, terms, ...who } = s;
      res.setHeader('set-cookie', sessionCookie(sessionToken({ ...who, avatar }), SESSION_MAX_AGE));
      return res.status(200).json({ ok: true, avatar });
    }
    res.setHeader('set-cookie', sessionCookie('', 0));
    return res.status(200).json({ ok: true });
  }
  if (!s) return res.status(401).json({ signedIn: false, avatars: AVATARS });
  return res.status(200).json({ signedIn: true, name: s.name, provider: s.provider,
    login: s.login || '', guest: s.provider === 'guest', avatar: avatarOf(s), avatars: AVATARS });
}
