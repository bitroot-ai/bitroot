// GET /api/mine: the signed-in tester's reports, each with where it stands and a short
// timeline, read from the public feedback issues (ADR 0072). Stages come from labels the
// maintainer sets: confirmed, in-progress, fixed; closing as completed also means fixed,
// closing as not planned means "won't fix". The latest maintainer reply is included.

import { githubToken } from './_lib/github.mjs';
import { readSession, testerRef } from './_lib/auth.mjs';

const REPO = 'bitroot-ai/bitroot-feedback';
const HIDDEN = ['not-a-report', 'invalid', 'spam'];

function stageOf(issue) {
  const labels = issue.labels.map(l => l.name);
  if (issue.state === 'closed') {
    if (labels.includes('duplicate')) return 'duplicate';
    if (issue.state_reason === 'not_planned' || labels.includes('wontfix')) return 'closed';
    return 'fixed';
  }
  if (labels.includes('fixed')) return 'fixed';
  if (labels.includes('in-progress')) return 'fixing';
  if (labels.includes('confirmed')) return 'confirmed';
  return 'received';
}

const plain = t => String(t || '').replace(/<!--[\s\S]*?-->/g, '').replace(/\r/g, '').trim();

export default async function handler(req, res) {
  res.setHeader('cache-control', 'no-store');
  let who = null;
  try { who = readSession(req); } catch { who = null; }
  if (!who) return res.status(401).json({ error: 'Please sign in first.' });
  const token = await githubToken().catch(() => process.env.FEEDBACK_TOKEN);
  const headers = { accept: 'application/vnd.github+json', 'user-agent': 'bitroot-site',
                    ...(token ? { authorization: `Bearer ${token}` } : {}) };
  const gh = async path => {
    const r = await fetch(`https://api.github.com/repos/${REPO}${path}`, { headers });
    if (!r.ok) throw new Error(`github ${r.status}`);
    return r.json();
  };

  const marker = `<!-- tester:${testerRef(who)} -->`;
  const profile = who.provider === 'github' && who.login
    ? new RegExp(`### Signed in with\\s+GitHub \\[@${who.login.replace(/[^A-Za-z0-9-]/g, '')}\\]`, 'i')
    : null;
  let issues;
  try {
    issues = await gh('/issues?state=all&labels=tester-report&per_page=100&sort=created&direction=desc');
  } catch {
    return res.status(502).json({ error: 'Could not read the feedback tracker.' });
  }
  // GitHub's issue list can lag a new issue by a few seconds, so the page also sends the
  // numbers it filed; each is read directly and kept only if it carries this tester's marker.
  const url = new URL(req.url, 'https://x');
  const extra = [...new Set(String(url.searchParams.get('n') || '').split(',')
    .map(Number).filter(n => Number.isInteger(n) && n > 0))].slice(0, 10)
    .filter(n => !issues.some(i => i.number === n));
  for (const n of extra) {
    try { issues.push(await gh(`/issues/${n}`)); } catch { /* not found yet or deleted */ }
  }
  issues.sort((a, b) => b.number - a.number);
  const mine = issues.filter(i => !i.pull_request
    && !i.labels.some(l => HIDDEN.includes(l.name))
    && (String(i.body || '').includes(marker) || (profile && profile.test(String(i.body || '')))))
    .slice(0, 20);

  const reports = await Promise.all(mine.map(async i => {
    const at = { received: i.created_at };
    let reply = null;
    try {
      const events = await gh(`/issues/${i.number}/events?per_page=100`);
      for (const e of events) {
        if (e.event === 'labeled' && e.label) {
          if (e.label.name === 'confirmed') at.confirmed ||= e.created_at;
          if (e.label.name === 'in-progress') at.fixing ||= e.created_at;
          if (e.label.name === 'fixed') at.fixed ||= e.created_at;
        }
      }
      if (i.comments) {
        const comments = await gh(`/issues/${i.number}/comments?per_page=100`);
        const staff = comments.filter(c => ['OWNER', 'MEMBER', 'COLLABORATOR'].includes(c.author_association)
          || (c.user && c.user.type === 'Bot' && /^bitroot-reports/.test(c.user.login)));
        const last = staff[staff.length - 1];
        if (last) reply = { text: plain(last.body).slice(0, 400), at: last.created_at };
      }
    } catch { /* timeline is best effort; the stage still comes from labels */ }
    const stage = stageOf(i);
    if (i.closed_at && (stage === 'fixed' || stage === 'closed' || stage === 'duplicate')) {
      at[stage] ||= i.closed_at;
    }
    const kind = (String(i.body || '').match(/### Type\s+(\S[^\n]*)/) || [])[1] || '';
    return { number: i.number, url: i.html_url, title: i.title, kind, stage, at, reply,
             comments: i.comments };
  }));
  return res.status(200).json({ reports });
}
