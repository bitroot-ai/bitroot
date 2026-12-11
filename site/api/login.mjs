// GET /api/login?provider=github|google&terms=1: start sign-in (ADR 0070). Refuses
// without terms=1, so a tester has ticked the terms box before leaving the site. The
// signed state also goes in a short-lived cookie, so a callback from another browser
// is refused (CSRF).

import { cookie, redirectUri, STATE_COOKIE, stateToken } from './_lib/auth.mjs';

const PROVIDERS = {
  github: id => 'https://github.com/login/oauth/authorize?' + new URLSearchParams({
    client_id: id, scope: 'read:user user:email', allow_signup: 'false' }),
  google: id => 'https://accounts.google.com/o/oauth2/v2/auth?' + new URLSearchParams({
    client_id: id, response_type: 'code', scope: 'openid email profile', prompt: 'select_account' }),
};

export default function handler(req, res) {
  const url = new URL(req.url, 'https://x');
  const provider = url.searchParams.get('provider');
  const back = where => { res.setHeader('location', `/testers?signin=${where}#report`); res.status(302).end(); };
  if (!PROVIDERS[provider]) return back('error');
  if (url.searchParams.get('terms') !== '1') return back('terms');
  const id = (process.env[`${provider.toUpperCase()}_CLIENT_ID`] || "").trim();
  if (!id || !process.env.SESSION_SECRET) return back('off');
  const state = stateToken(provider);
  res.setHeader('set-cookie', cookie(STATE_COOKIE, state, 900));
  res.setHeader('location', PROVIDERS[provider](id) + '&' + new URLSearchParams({
    redirect_uri: redirectUri(req, provider), state }));
  return res.status(302).end();
}
