// POST /api/note: a signed-in tester's report from /testers, filed as a public issue in
// bitroot-ai/bitroot-feedback (ADR 0054, 0070, 0072). Testers sign in with GitHub,
// Google or as a guest, and agree to the tester terms first. The public issue shows
// their name and GitHub profile, never their email.
// Issues are filed by the BitRoot Reports GitHub App (ADR 0073), see _lib/github.mjs.

import { githubToken } from './_lib/github.mjs';
import { clientIp, limited, readSession, sendMail, testerRef } from './_lib/auth.mjs';

const REPO = 'bitroot-ai/bitroot-feedback';
const STAGES = [
  'Install',
  'Setup (bitroot setup, connecting the agent)',
  'The briefing was wrong, noisy or missing something',
  'Speed (setup, indexing or briefings felt slow)',
  'Rules and memory (adding, importing, reviewing)',
  'The agent ignored a rule anyway',
  'Docs or the website',
  'Something else',
  'Nothing, it all worked',
];
const KINDS = ['Bug', 'Confusing', 'Worked well', 'Idea'];
const SEVERITIES = ['Blocked me', 'Annoying', 'Minor'];
const SYSTEMS = ['macOS', 'Linux', 'Windows (WSL)', 'Other'];
const AGENTS = ['Claude Code', 'Codex', 'Cursor', 'Gemini CLI', 'GitHub Copilot', 'Windsurf',
  'OpenCode', 'Other MCP client'];

// Plain text in, inert markdown out: no mentions, no HTML, bounded length.
function clean(value, max) {
  return String(value ?? '')
    .replace(/\r\n?/g, '\n')
    .replace(/[<>]/g, c => (c === '<' ? '&lt;' : '&gt;'))
    .replace(/@(?=\w)/g, '@​')
    .replace(/^(\s*)(#|- \[)/gm, '$1\\$2') // no headings or tick boxes that look like the form's
    .trim()
    .slice(0, max);
}

export default async function handler(req, res) {
  if (req.method !== 'POST') return res.status(405).json({ error: 'POST only' });
  let who = null;
  try { who = readSession(req); } catch { who = null; }
  if (!who) return res.status(401).json({ error: 'Please sign in first.' });
  if (who.provider === 'guest' && process.env.GUEST_SIGNIN !== 'on') {
    return res.status(403).json({ error: 'Guest reports are off. Please sign in with GitHub or Google.' });
  }
  if (limited(`ip:${clientIp(req)}`, 5) || limited(`who:${testerRef(who)}`, 5)) {
    return res.status(429).json({ error: 'Too many reports; try again in a minute.' });
  }

  const b = typeof req.body === 'object' && req.body ? req.body : {};
  const kind = KINDS.includes(b.kind) ? b.kind : null;
  const stage = STAGES.includes(b.stage) ? b.stage : null;
  const actual = clean(b.actual, 4000);
  if (!kind || !stage || actual.length < 10) {
    return res.status(400).json({ error: 'Choose a type and an area, and describe what happened (10+ characters).' });
  }
  const steps = clean(b.steps, 3000);
  const expected = clean(b.expected, 2000);
  const error = clean(b.error, 6000).replace(/```/g, "'''");
  const severity = kind === 'Bug' && SEVERITIES.includes(b.severity) ? b.severity : '';
  const system = SYSTEMS.includes(b.system) ? b.system : '';
  const version = clean(b.version, 40).replace(/\n/g, ' ');
  const rating = ['1', '2', '3', '4', '5'].includes(String(b.setup_rating)) ? String(b.setup_rating) : '';
  const agent = AGENTS.includes(b.agent) ? b.agent : '';
  const name = clean(who.name, 80).replace(/\n/g, ' ');
  const company = clean(b.company, 80).replace(/\n/g, ' ');
  const guest = who.provider === 'guest';
  const wall = !guest && (b.wall === true || b.wall === 'on');

  const none = '_No response_';
  const happened = [
    steps && `**What I did:** ${steps}`,
    expected && `**What I expected:** ${expected}`,
    `**What happened:** ${actual}`,
  ].filter(Boolean).join('\n\n');
  const body = [
    '### Type', '', kind, '',
    '### Where did it lag, break or get in the way?', '', stage, '',
    '### What happened', '', happened, '',
    ...(error ? ['### Error or output', '', '```', error, '```', ''] : []),
    ...(severity ? ['### Severity', '', severity, ''] : []),
    '### How easy was it to set up? (1 = gave up, 5 = no help needed)', '', rating || none, '',
    '### Agent you used most', '', agent || none, '',
    '### System', '', [system, version && `BitRoot ${version}`].filter(Boolean).join(', ') || none, '',
    '### Your name', '', name || none, '',
    '### Signed in with', '', who.provider === 'github'
      ? `GitHub [@${clean(who.login, 40)}](https://github.com/${encodeURIComponent(who.login)})`
      : guest ? 'Guest (unverified)' : 'Google (verified email)', '',
    '### Where you work', '', company || none, '',
    '### Tester wall', '', `- [${wall ? 'X' : ' '}] List me on the tester wall`, '',
    `<sub>Sent from bitroot-delta.vercel.app/testers by a tester who signed in and agreed to the tester terms (${who.terms}).</sub>`,
    `<!-- tester:${testerRef(who)} -->`,
  ].join('\n');

  const token = await githubToken().catch(() => process.env.FEEDBACK_TOKEN);
  if (!token) return res.status(503).json({ error: 'Notes are not switched on yet.' });
  const gh = await fetch(`https://api.github.com/repos/${REPO}/issues`, {
    method: 'POST',
    headers: {
      authorization: `Bearer ${token}`,
      accept: 'application/vnd.github+json',
      'content-type': 'application/json',
      'user-agent': 'bitroot-site',
    },
    body: JSON.stringify({
      title: `${kind} from ${name || 'a tester'}${guest ? ' (guest)' : ''}: ${actual.split('\n')[0]}`.slice(0, 120),
      body,
      labels: ['tester-report', 'web-note', ...(kind === 'Bug' ? ['bug'] : []), ...(guest ? ['guest'] : [])],
    }),
  });
  if (!gh.ok) return res.status(502).json({ error: 'Could not file the note; please try again.' });
  const issue = await gh.json();
  if (process.env.ADMIN_EMAIL) {
    await sendMail(process.env.ADMIN_EMAIL, `Tester report #${issue.number} from ${name}`,
      `${name} <${who.email || 'no public email'}> (${who.provider}${who.login ? ' @' + who.login : ''}) filed ${issue.html_url}\n\n${kind} · ${stage}\n\n${actual}\n`)
      .catch(() => false);
  }
  return res.status(201).json({ ok: true, url: issue.html_url, number: issue.number });
}
