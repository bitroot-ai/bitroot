// GET /api/callback?provider=...&code=...&state=...: finish sign-in (ADR 0070).
// GitHub accounts younger than 30 days are refused, as are Google accounts whose
// email is not verified. The session keeps name, email, provider and (GitHub) login.

import { cookie, readCookie, redirectUri, SESSION_MAX_AGE, sessionCookie, sessionToken,
  STATE_COOKIE, verify } from './_lib/auth.mjs';

const MIN_GITHUB_AGE_DAYS = 30;

async function json(url, init) {
  const r = await fetch(url, init);
  if (!r.ok) throw new Error(`${url} answered ${r.status}`);
  return r.json();
}

async function github(code, req) {
  const tok = await json('https://github.com/login/oauth/access_token', {
    method: 'POST',
    headers: { accept: 'application/json', 'content-type': 'application/json' },
    body: JSON.stringify({ client_id: (process.env.GITHUB_CLIENT_ID || "").trim(),
      client_secret: (process.env.GITHUB_CLIENT_SECRET || "").trim(), code,
      redirect_uri: redirectUri(req, 'github') }),
  });
  if (!tok.access_token) throw new Error(`GitHub token exchange: ${tok.error || 'no token'}`);
  const h = { authorization: `Bearer ${tok.access_token}`, accept: 'application/vnd.github+json',
              'user-agent': 'bitroot-site' };
  const user = await json('https://api.github.com/user', { headers: h });
  const ageDays = (Date.now() - Date.parse(user.created_at)) / 86_400_000;
  if (!(ageDays >= MIN_GITHUB_AGE_DAYS)) return { refused: 'young' };
  const emails = await json('https://api.github.com/user/emails', { headers: h }).catch(() => []);
  const primary = emails.find(e => e.primary && e.verified) || emails.find(e => e.verified);
  return { provider: 'github', login: user.login, name: user.name || user.login,
           email: primary ? primary.email : '', profile: user.html_url };
}

async function google(code, req) {
  const tok = await json('https://oauth2.googleapis.com/token', {
    method: 'POST',
    headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ client_id: (process.env.GOOGLE_CLIENT_ID || "").trim(),
      client_secret: (process.env.GOOGLE_CLIENT_SECRET || "").trim(), code, grant_type: 'authorization_code',
      redirect_uri: redirectUri(req, 'google') }),
  });
  const me = await json('https://openidconnect.googleapis.com/v1/userinfo', {
    headers: { authorization: `Bearer ${tok.access_token}` } });
  if (!me.email_verified) return { refused: 'unverified' };
  return { provider: 'google', login: '', name: me.name || me.email.split('@')[0],
           email: me.email, profile: '' };
}

export default async function handler(req, res) {
  const url = new URL(req.url, 'https://x');
  const clearState = cookie(STATE_COOKIE, '', 0);
  const back = (where, extra = []) => {
    res.setHeader('set-cookie', [clearState, ...extra]);
    res.setHeader('location', `/testers?signin=${where}#report`);
    return res.status(302).end();
  };
  const provider = url.searchParams.get('provider');
  const state = url.searchParams.get('state');
  const saved = verify(state, 'state');
  if (!saved || saved.provider !== provider || readCookie(req, STATE_COOKIE) !== state) {
    return back('expired');
  }
  const code = url.searchParams.get('code');
  if (!code) return back('cancelled');
  let who;
  try {
    who = provider === 'github' ? await github(code, req) : await google(code, req);
  } catch (err) {
    console.error('sign-in failed:', provider, String(err && err.message).slice(0, 200));
    return back('error');
  }
  if (who.refused) return back(who.refused);
  const clean = v => String(v || '').replace(/[<>\n\r]/g, '').slice(0, 120);
  const session = sessionToken({ provider: who.provider, login: clean(who.login),
    name: clean(who.name), email: clean(who.email), profile: clean(who.profile) });
  return back('ok', [sessionCookie(session, SESSION_MAX_AGE)]);
}
