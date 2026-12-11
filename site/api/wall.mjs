// GET /api/wall: the tester wall and "what's lagging" counts, read live from the public
// feedback issues (ADR 0069). Cached for five minutes at the edge. Names, workplaces and
// the wall box come from the issue as the tester filed it; issues labelled
// not-a-report (tests, spam) are left out.

import { githubToken } from './_lib/github.mjs';
const REPO = 'bitroot-ai/bitroot-feedback';

function section(body, heading) {
  const at = body.indexOf(`### ${heading}`);
  if (at < 0) return '';
  const rest = body.slice(at + heading.length + 4).replace(/^\s*\n/, '');
  const value = rest.split(/\n### /)[0].trim();
  return value === '_No response_' ? '' : value;
}

export default async function handler(req, res) {
  const token = await githubToken().catch(() => process.env.FEEDBACK_TOKEN);
  const headers = { accept: 'application/vnd.github+json', 'user-agent': 'bitroot-site',
                    ...(token ? { authorization: `Bearer ${token}` } : {}) };
  const r = await fetch(
    `https://api.github.com/repos/${REPO}/issues?state=all&labels=tester-report&per_page=100`,
    { headers });
  if (!r.ok) return res.status(502).json({ error: 'Could not read the feedback tracker.' });
  const issues = (await r.json()).filter(
    i => !i.pull_request && !i.labels.some(l => ['not-a-report', 'invalid', 'duplicate', 'spam'].includes(l.name)));

  const testers = new Map();
  const stages = {};
  for (const i of issues) {
    const body = String(i.body || '');
    const stage = section(body, 'Where did it lag, break or get in the way?');
    if (stage) stages[stage] = (stages[stage] || 0) + 1;
    const guest = i.labels.some(l => l.name === 'guest') || /### Signed in with\s+Guest/.test(body);
    const onWall = !guest && /- \[[xX]\] List me on the tester wall/.test(body);
    if (!onWall) continue;
    const name = section(body, 'Your name').split('\n')[0].slice(0, 80) || i.user.login;
    const key = name.toLowerCase();
    const t = testers.get(key) || { name, company: '', reports: 0, bugs: 0, first: i.created_at,
                                    links: [] };
    const gh = section(body, 'Signed in with').match(/github\.com\/([A-Za-z0-9-]+)/);
    if (gh) t.github = gh[1];
    t.company = section(body, 'Where you work').split('\n')[0].slice(0, 80) || t.company;
    t.reports += 1;
    if (i.labels.some(l => l.name === 'bug')) t.bugs += 1;
    if (i.created_at < t.first) t.first = i.created_at;
    t.links.push(i.html_url);
    testers.set(key, t);
  }
  const wall = [...testers.values()].sort(
    (a, b) => b.bugs - a.bugs || b.reports - a.reports || a.first.localeCompare(b.first));
  res.setHeader('cache-control', 'public, s-maxage=60, stale-while-revalidate=120');
  return res.status(200).json({ reports: issues.length, wall, stages });
}
