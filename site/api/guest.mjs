// POST /api/guest {name, avatar, terms}: sign in as a guest tester (ADR 0072). Guests
// can file and follow reports, but their reports are marked unverified and they never
// appear on the tester wall, which stays for testers signed in with GitHub or Google.

import crypto from 'node:crypto';
import { SESSION_MAX_AGE, avatarOf, clientIp, limited, sessionCookie, sessionToken } from './_lib/auth.mjs';

export default function handler(req, res) {
  res.setHeader('cache-control', 'no-store');
  if (req.method !== 'POST') return res.status(405).json({ error: 'POST only' });
  // Off until reports have a rate limit shared across instances (ADR 0072 amended).
  if (process.env.GUEST_SIGNIN !== 'on') return res.status(403).json({ error: 'Guest sign-in is off. Please sign in with GitHub or Google.' });
  if (limited(`guest:${clientIp(req)}`, 3)) {
    return res.status(429).json({ error: 'Too many sign-ups; try again in a minute.' });
  }
  const b = typeof req.body === 'object' && req.body ? req.body : {};
  if (b.terms !== true) return res.status(400).json({ error: 'Please agree to the tester terms first.' });
  const name = String(b.name || '').replace(/[<>\n\r@]/g, '').replace(/\s+/g, ' ').trim().slice(0, 40);
  if (name.length < 2) return res.status(400).json({ error: 'Pick a name (2 characters or more).' });
  const avatar = avatarOf({ avatar: b.avatar });
  if (avatar === null) return res.status(400).json({ error: 'Pick an avatar.' });
  let token;
  try {
    token = sessionToken({ provider: 'guest', id: crypto.randomBytes(9).toString('hex'), name, avatar });
  } catch {
    return res.status(503).json({ error: 'Sign-in is not switched on yet.' });
  }
  res.setHeader('set-cookie', sessionCookie(token, SESSION_MAX_AGE));
  return res.status(200).json({ ok: true });
}
