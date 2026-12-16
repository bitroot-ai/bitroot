// BitRoot local UI. Talks only to this server's /v1 API with the bearer token.
// All text is inserted as DOM text nodes, never parsed as HTML: code, paths and memories
// come from repositories and must not be able to inject markup.
'use strict';

const API = '/v1';
const TOKEN_KEY = 'bitroot.token';
const AUTHOR_KEY = 'bitroot.author';
const TABS = [
  ['overview', 'Overview'],
  ['ask', 'Ask'],
  ['code', 'Code'],
  ['memory', 'Memory'],
  ['changes', 'Changes'],
  ['agents', 'Agent setup'],
];
const KINDS = ['decision', 'constraint', 'convention', 'bug', 'fix', 'instruction', 'note'];

// The token arrives once in the URL fragment (never sent to the server, never logged)
// and is kept for this tab only.
(function takeToken() {
  const m = location.hash.match(/(?:^#|&)token=([A-Za-z0-9_-]{20,})/);
  if (m) {
    sessionStorage.setItem(TOKEN_KEY, m[1]);
    history.replaceState(null, '', location.pathname + '#/');
  }
})();

// -- helpers ------------------------------------------------------------------------

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'style') el.style.cssText = v; // CSSOM: allowed by the page's CSP
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const main = () => document.getElementById('main');
// replaceChildren() would turn null into the text "null"; skip empty values.
const fill = (el, ...kids) => el.replaceChildren(...kids.flat(Infinity).filter((k) => k != null && k !== false));
const tag = (text, cls) => h('span', { class: 'tag ' + (cls || '') }, text);
const empty = (text) => h('p', { class: 'empty' }, text);
const spinner = (text) => h('p', { class: 'muted' }, h('span', { class: 'spin' }), ' ', text || 'Loading…');
const plural = (n, word) => `${n} ${n === 1 ? word : /[^aeiou]y$/.test(word) ? word.slice(0, -1) + 'ies' : word + 's'}`;
const sum = (obj) => Object.values(obj || {}).reduce((a, b) => a + b, 0);
const enc = encodeURIComponent;

function when(iso) {
  if (!iso) return 'never';
  const d = new Date(iso);
  const s = (Date.now() - d.getTime()) / 1000;
  const rel =
    s < 60 ? 'just now'
    : s < 3600 ? `${Math.round(s / 60)} min ago`
    : s < 86400 ? `${Math.round(s / 3600)} h ago`
    : `${Math.round(s / 86400)} days ago`;
  return `${rel} (${d.toLocaleString()})`;
}

let toastTimer;
function toast(message, isError) {
  const t = document.getElementById('toast');
  t.textContent = message;
  t.className = 'toast show' + (isError ? ' err' : '');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = 'toast'), isError ? 6000 : 3000);
}

async function copy(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    toast(`${label || 'Text'} copied`);
  } catch {
    toast('Could not copy; select the text instead', true);
  }
}

class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function api(method, path, { body, params } = {}) {
  const url = new URL(API + path, location.origin);
  for (const [k, v] of Object.entries(params || {})) {
    if (v == null || v === '' || v === false) continue;
    for (const x of [].concat(v)) url.searchParams.append(k, x);
  }
  const headers = { Authorization: 'Bearer ' + (sessionStorage.getItem(TOKEN_KEY) || '') };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const r = await fetch(url, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const isJson = (r.headers.get('content-type') || '').includes('json');
  const data = isJson ? await r.json() : await r.text();
  if (!r.ok) {
    const e = (data && data.error) || { code: 'http_error', message: r.statusText };
    if (r.status === 401) {
      sessionStorage.removeItem(TOKEN_KEY);
      showLogin('The token was not accepted.');
    }
    throw new ApiError(r.status, e.code, e.message);
  }
  return data;
}

function failure(el, err) {
  fill(el, h('div', { class: 'note' }, h('b', null, err.code || 'error'), ': ', err.message));
}

// Run an async view into ``el``, showing a spinner and turning errors into a note.
async function into(el, label, fn) {
  fill(el, spinner(label));
  try {
    await fn();
  } catch (err) {
    if (err.status !== 401) failure(el, err);
  }
}

// -- routing ------------------------------------------------------------------------

let projects = [];
let about = null;

function route() {
  const raw = location.hash.slice(1) || '/';
  const [path, query = ''] = raw.split('?');
  return { parts: path.split('/').filter(Boolean), params: new URLSearchParams(query) };
}

function link(hash, text, cls) {
  return h('a', { href: hash, class: cls || 'link' }, text);
}

function codeHash(pid, target) {
  return `#/p/${pid}/code?target=${enc(target)}`;
}

function targetLabel(path, symbol) {
  return symbol ? `${path}::${symbol}` : path;
}

window.addEventListener('hashchange', render);

async function boot() {
  if (!sessionStorage.getItem(TOKEN_KEY)) return showLogin();
  try {
    [projects, about] = await Promise.all([api('GET', '/projects'), api('GET', '/about')]);
  } catch (err) {
    if (err.status !== 401) failure(main(), err);
    return;
  }
  document.getElementById('version').textContent = `BitRoot ${about.version} · API ${about.api}`;
  document.getElementById('add-project').onclick = () => (location.hash = '#/add');
  render();
}

function showLogin(reason) {
  renderSidebar(null);
  const input = h('input', { type: 'password', autocomplete: 'off', placeholder: 'API token' });
  const form = h(
    'form',
    {
      class: 'form',
      onsubmit: (e) => {
        e.preventDefault();
        const value = input.value.trim();
        if (!value) return;
        sessionStorage.setItem(TOKEN_KEY, value);
        boot();
      },
    },
    h('label', null, 'API token', input),
    h('div', null, h('button', { class: 'btn', type: 'submit' }, 'Connect')),
  );
  fill(main(), 
    h(
      'div',
      { class: 'welcome' },
      h('h1', null, 'Connect to BitRoot'),
      reason ? h('div', { class: 'note' }, reason) : null,
      h(
        'p',
        { class: 'muted' },
        'Open the link that ',
        h('code', null, 'bitroot serve'),
        ' printed (it carries the token), or paste the token from ',
        h('code', null, 'bitroot serve --show-token'),
        '. It is kept only for this browser tab.',
      ),
      form,
    ),
  );
}

function renderSidebar(currentId) {
  const nav = document.getElementById('projects');
  fill(nav, 
    ...projects.map((p) =>
      h(
        'a',
        { href: `#/p/${p.id}/overview`, 'aria-current': p.id === currentId ? 'page' : null, title: p.root_path },
        h('b', null, p.name),
        h('small', null, p.root_path),
      ),
    ),
  );
  if (!projects.length) nav.append(h('p', { class: 'muted', style: null }, ' '));
}

function render() {
  if (!sessionStorage.getItem(TOKEN_KEY)) return showLogin();
  const { parts, params } = route();
  if (parts[0] === 'p' && parts[1]) {
    renderSidebar(parts[1]);
    return renderProject(parts[1], parts[2] || 'overview', params);
  }
  renderSidebar(null);
  if (parts[0] === 'add') return renderAdd();
  if (projects.length) return (location.hash = `#/p/${projects[0].id}/overview`);
  renderAdd(true);
}

// -- add project ------------------------------------------------------------------------

function renderAdd(first) {
  const path = h('input', { placeholder: '/Users/you/code/my-project', required: true, autocomplete: 'off' });
  const name = h('input', { placeholder: 'Defaults to the folder name', autocomplete: 'off' });
  const submit = h('button', { class: 'btn', type: 'submit' }, 'Add and index');
  const out = h('div');
  const form = h(
    'form',
    {
      class: 'form',
      onsubmit: async (e) => {
        e.preventDefault();
        submit.disabled = true;
        fill(out, spinner('Registering and indexing… large repositories take a few seconds.'));
        try {
          const res = await api('POST', '/projects', { body: { path: path.value.trim(), name: name.value.trim() || null } });
          const run = await api('POST', `/projects/${res.project.id}/index`, { params: { wait: true } });
          projects = await api('GET', '/projects');
          toast(`${res.project.name}: ${plural(run.changes.added, 'file')} indexed`);
          location.hash = `#/p/${res.project.id}/overview`;
        } catch (err) {
          if (err.status !== 401) failure(out, err);
        } finally {
          submit.disabled = false;
        }
      },
    },
    h('label', null, 'Repository folder (absolute path)', path),
    h('label', null, 'Name', name),
    h('div', null, submit),
    out,
  );
  fill(main(), 
    h(
      'div',
      { class: 'welcome' },
      h('h1', null, first ? 'Point BitRoot at a repository' : 'Add a project'),
      h(
        'p',
        { class: 'muted' },
        'BitRoot reads the folder (respecting .gitignore), parses Python, TypeScript and JavaScript, ' +
          'and keeps what it learns in its own local database. It never writes into the repository.',
      ),
      form,
    ),
  );
}

// -- project shell ------------------------------------------------------------------------

function renderProject(id, tab, params) {
  const p = projects.find((x) => x.id === id);
  if (!p) return fill(main(), empty('This project is not registered.'));
  if (!VIEWS[tab]) tab = 'overview';
  const content = h('div', { class: 'grid' });
  const status = h('span', { class: 'live', id: 'live', role: 'status' });
  live.project = id;
  live.tab = tab;
  live.content = content;
  live.lastRun = undefined;
  const reindex = h('button', { class: 'btn ghost', type: 'button' }, 'Re-index');
  reindex.onclick = async () => {
    reindex.disabled = true;
    fill(reindex, h('span', { class: 'spin' }), ' Indexing');
    try {
      const run = await api('POST', `/projects/${id}/index`, { params: { wait: true } });
      const c = run.changes;
      toast(`Indexed: ${c.added} added, ${c.modified} changed, ${c.deleted} removed, ${c.unchanged} unchanged`);
      render();
    } catch (err) {
      if (err.status !== 401) toast(`${err.code}: ${err.message}`, true);
    } finally {
      reindex.disabled = false;
      fill(reindex, 'Re-index');
    }
  };
  fill(main(), 
    h(
      'div',
      { class: 'head' },
      h('div', null, h('h1', null, p.name), h('div', { class: 'path' }, p.root_path)),
      h('div', { class: 'actions' }, status, reindex),
    ),
    h(
      'nav',
      { class: 'tabs', 'aria-label': 'Project views' },
      TABS.map(([key, label]) => h('a', { href: `#/p/${id}/${key}`, 'aria-current': key === tab ? 'page' : null }, label)),
    ),
    content,
  );
  pollActivity();
  VIEWS[tab](p, content, params);
}

// -- live index status ---------------------------------------------------------------------
// The server's background indexer keeps the index current when ``bitroot serve --watch``
// runs. The page polls /activity to show what it is doing and, when it records a new run
// for the open project, refreshes the overview so figures never lag the disk for long.

const live = { project: null, tab: null, content: null, lastRun: undefined, timer: null };

function ago(iso) {
  const s = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000));
  return s < 60 ? `${s}s ago` : s < 3600 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`;
}

async function pollActivity() {
  clearTimeout(live.timer);
  const el = document.getElementById('live');
  if (!el || !live.project) return;
  let data;
  try {
    data = await api('GET', '/activity');
  } catch {
    live.timer = setTimeout(pollActivity, 10000);
    return;
  }
  if (document.getElementById('live') !== el) return; // the page moved on
  const a = data.projects[live.project] || {};
  const runId = a.last_run ? a.last_run.id : null;
  if (live.lastRun === undefined) {
    live.lastRun = runId;
  } else if (runId && runId !== live.lastRun) {
    live.lastRun = runId;
    const c = a.last_run.changes || {};
    toast(`Index updated: ${c.added || 0} added, ${c.modified || 0} changed, ${c.deleted || 0} removed`);
    if (live.tab === 'overview' && live.content) VIEWS.overview(projects.find((x) => x.id === live.project), live.content, {});
  }
  if (a.state === 'indexing' || a.state === 'queued') {
    fill(el, h('span', { class: 'spin' }), ' ', a.state === 'indexing' ? 'Indexing' : 'Queued');
    el.className = 'live busy';
  } else if (a.last_error) {
    fill(el, tag('Index failed', 'red'));
    el.title = a.last_error;
    el.className = 'live';
  } else if (data.watching) {
    fill(el, h('i', { class: 'dot' }), 'Watching', a.last_checked_at ? ` · checked ${ago(a.last_checked_at)}` : '');
    el.title = `The index follows changes on disk (checked every ${data.interval}s or so).`;
    el.className = 'live on';
  } else {
    fill(el, 'Not watching');
    el.title = 'Run bitroot serve --watch to keep the index current automatically.';
    el.className = 'live';
  }
  live.timer = setTimeout(pollActivity, document.hidden ? 15000 : 3000);
}

// -- overview ------------------------------------------------------------------------------

function bars(entries, max) {
  const top = max || Math.max(1, ...entries.map(([, n]) => n));
  return h(
    'div',
    { class: 'bars' },
    entries.map(([label, n]) =>
      h(
        'div',
        { class: 'bar' },
        h('span', { title: label, class: 'mono', style: null }, label),
        h('div', { class: 'track' }, h('i', { style: `width:${Math.max(2, (100 * n) / top)}%` })),
        h('em', null, n.toLocaleString()),
      ),
    ),
  );
}

function overview(p, el) {
  into(el, 'Reading the index…', async () => {
    const [st, dirs, arch] = await Promise.all([
      api('GET', `/projects/${p.id}`),
      api('GET', `/projects/${p.id}/structure`, { params: { depth: 2 } }),
      api('GET', `/projects/${p.id}/architecture`, { params: { top: 8 } }).catch(() => null),
    ]);
    const blocks = [];
    if (st.index_state !== 'indexed') {
      blocks.push(h('div', { class: 'note' }, 'This project has not been indexed yet. Use Re-index above.'));
    }
    const review = (st.memories || {}).needs_review || 0;
    blocks.push(
      h(
        'div',
        { class: 'stats' },
        stat(st.file_count, 'files indexed'),
        stat(st.symbol_count, 'symbols'),
        stat(sum(st.relationships), 'relationships'),
        stat((st.memories || {}).active || 0, 'active memories'),
        stat(review, 'memories need review', review > 0),
      ),
    );
    const run = st.last_successful_run;
    const issues = Object.entries(st.parse_issues || {});
    blocks.push(
      h(
        'div',
        { class: 'cols' },
        h(
          'section',
          { class: 'card' },
          h('h2', null, 'Index'),
          h('p', null, 'Last indexed ', h('b', null, when(run && run.finished_at))),
          run
            ? h(
                'p',
                { class: 'muted' },
                `Source: ${run.source}. Last run: ${run.changes.added} added, ${run.changes.modified} changed, ` +
                  `${run.changes.deleted} removed; ${run.parsing.parsed} parsed` +
                  (run.parsing.partial ? `, ${run.parsing.partial} partly` : '') +
                  (run.parsing.failed ? `, ${run.parsing.failed} failed` : '') +
                  '.',
              )
            : null,
          issues.length
            ? h('div', { class: 'note' }, 'Parse issues: ', issues.map(([k, n]) => `${n} ${k}`).join(', '))
            : null,
          h('h3', null, 'Languages'),
          bars(Object.entries(st.languages || {}).slice(0, 8)),
        ),
        h('section', { class: 'card' }, h('h2', null, 'Where the code is'), dirs.length ? bars(dirs.slice(0, 12).map((d) => [d.path, d.files])) : empty('No files indexed.')),
      ),
    );
    if (arch) blocks.push(architecture(p, arch));
    fill(el, ...blocks);
  });
}

function stat(n, label, hot) {
  return h('div', { class: 'stat' + (hot ? ' hot' : '') }, h('b', null, (n || 0).toLocaleString()), h('span', null, label));
}

function architecture(p, arch) {
  const fileList = (rows, unit) =>
    rows.length
      ? h(
          'div',
          { class: 'list' },
          rows.map(([path, n]) => h('div', { class: 'item' }, h('div', { class: 'title' }, link(codeHash(p.id, path), path), h('small', null, plural(n, unit))))),
        )
      : empty('None.');
  const kinds = Object.entries(arch.relationships || {});
  return h(
    'div',
    { class: 'cols' },
    h(
      'section',
      { class: 'card' },
      h('h2', null, 'How the code connects'),
      h(
        'div',
        { class: 'list' },
        kinds.map(([kind, byRes]) =>
          h(
            'div',
            { class: 'item' },
            h('div', { class: 'title' }, h('b', null, kind), ...Object.entries(byRes).map(([res, n]) => tag(`${n.toLocaleString()} ${res}`, res))),
          ),
        ),
      ),
      h('p', { class: 'muted' }, 'Resolved links were followed from the code; inferred ones are heuristics and may be wrong.'),
      arch.import_cycles && arch.import_cycles.length
        ? h('div', { class: 'note' }, `${plural(arch.import_cycles.length, 'import cycle')}: `, arch.import_cycles.slice(0, 3).map((c) => c.join(' → ')).join('; '))
        : null,
    ),
    h('section', { class: 'card' }, h('h2', null, 'Most depended on'), fileList(arch.most_depended_on || [], 'dependent')),
    h('section', { class: 'card' }, h('h2', null, 'Most dependencies'), fileList(arch.most_dependencies || [], 'dependency')),
  );
}

// -- ask (context packages & search) ---------------------------------------------------------

const askState = {};

function ask(p, el) {
  const state = (askState[p.id] = askState[p.id] || { text: '', result: null, mode: null });
  const input = h('textarea', { placeholder: 'e.g. add a refund endpoint to checkout, or: where are prices calculated?', rows: 3 });
  input.value = state.text;
  const out = h('div', { class: 'grid' });
  const briefBtn = h('button', { class: 'btn', type: 'submit' }, 'Brief me');
  const searchBtn = h('button', { class: 'btn ghost', type: 'button' }, 'Search');
  const run = async (mode) => {
    const text = input.value.trim();
    if (!text) return input.focus();
    state.text = text;
    state.mode = mode;
    into(out, mode === 'brief' ? 'Assembling context…' : 'Searching…', async () => {
      state.result =
        mode === 'brief'
          ? await api('POST', `/projects/${p.id}/context`, { body: { task: text } })
          : await api('GET', `/projects/${p.id}/code/search`, { params: { q: text, limit: 25 } });
      showAsk(p, out, state);
    });
  };
  searchBtn.onclick = () => run('search');
  fill(el, 
    h(
      'form',
      { class: 'card tint form', onsubmit: (e) => (e.preventDefault(), run('brief')) },
      h('label', null, 'What are you about to do, or what do you want to find?', input),
      h('div', { class: 'actions' }, briefBtn, searchBtn),
      h('p', { class: 'muted' }, '“Brief me” gathers the code, tests, dependents and memories for a task, the same package agents get. “Search” ranks symbols, files and memories by the words you typed.'),
    ),
    out,
  );
  if (state.result) showAsk(p, out, state);
}

function hitItem(p, hit) {
  if (hit.kind === 'memory' && hit.memory) return memoryItem(p, hit.memory, null, true);
  const target = hit.kind === 'symbol' ? `${hit.path}::${hit.title}` : hit.path;
  const lines = hit.start_line ? `:${hit.start_line}–${hit.end_line}` : '';
  return h(
    'div',
    { class: 'item' },
    h('div', { class: 'title' }, link(codeHash(p.id, target), target + lines), tag(hit.symbol_kind || hit.language || hit.kind)),
    hit.signature ? h('div', { class: 'sig' }, hit.signature) : null,
    hit.doc ? h('small', null, hit.doc) : null,
    hit.adjustments && hit.adjustments.length
      ? h('details', { class: 'more' }, h('summary', null, `score ${hit.score.toFixed(2)}`), h('small', null, `matched ${hit.matched.join(', ')}; ${hit.adjustments.join('; ')}`))
      : null,
  );
}

function showAsk(p, out, state) {
  const r = state.result;
  if (state.mode === 'search') {
    fill(out, 
      h('section', { class: 'card' }, h('h2', null, 'Results', h('small', null, String(r.hits.length))), r.hits.length ? h('div', { class: 'list' }, r.hits.map((x) => hitItem(p, x))) : empty('Nothing matched. Try other words or an identifier.')),
    );
    return;
  }
  const md = h('button', { class: 'btn ghost sm', type: 'button' }, 'Copy as Markdown');
  md.onclick = async () => {
    const text = await api('POST', `/projects/${p.id}/context`, { body: { task: r.task }, params: { format: 'markdown', record: false } });
    copy(text, 'Briefing');
  };
  const rating = h('span', { class: 'rate' });
  if (r.query_id) {
    const rate = (value, label) =>
      h('button', {
        class: 'btn ghost sm',
        type: 'button',
        onclick: async () => {
          try {
            await api('POST', `/projects/${p.id}/context-queries/${r.query_id}/rating`, { body: { rating: value, by: author() || 'browser' } });
            fill(rating, h('span', { class: 'muted' }, `Rated “${label}”. Thanks: ratings measure BitRoot’s context.`));
          } catch (err) {
            if (err.status !== 401) toast(`${err.code}: ${err.message}`, true);
          }
        },
      }, label);
    fill(rating, h('span', { class: 'muted' }, 'Did this have what the task needs?'), rate('useful', 'Useful'), rate('partly', 'Partly'), rate('not_useful', 'Not useful'));
  }
  fill(out, 
    ...(r.warnings || []).map((w) => h('div', { class: 'note' }, w)),
    h('div', { class: 'actions' }, md, rating),
    h(
      'div',
      { class: 'split' },
      h('section', { class: 'card' }, h('h2', null, 'Relevant code', h('small', null, String(r.code.length))), r.code.length ? h('div', { class: 'list' }, r.code.map((x) => hitItem(p, x))) : empty('No code matched the task.')),
      h(
        'div',
        { class: 'grid' },
        h('section', { class: 'card' }, h('h2', null, 'Memories that apply', h('small', null, String(r.memories.length))), r.memories.length ? h('div', { class: 'list' }, r.memories.map((m) => memoryItem(p, m.memory || m, null, true, m.reason))) : empty('No recorded knowledge applies yet.')),
        h(
          'section',
          { class: 'card' },
          h('h2', null, 'Tests and dependents', h('small', null, String(r.related.length))),
          r.related.length
            ? h(
                'div',
                { class: 'list' },
                r.related.map((x) =>
                  h(
                    'div',
                    { class: 'item' },
                    h('div', { class: 'title' }, link(codeHash(p.id, targetLabel(x.path, x.symbol)), targetLabel(x.path, x.symbol)), x.is_test ? tag('test', 'test') : null, tag(x.resolution, x.resolution)),
                    h('small', null, x.reason),
                  ),
                ),
              )
            : empty('None found.'),
        ),
        r.recent_changes && r.recent_changes.length
          ? h(
              'section',
              { class: 'card' },
              h('h2', null, 'Recent changes', h('small', null, 'git')),
              h('div', { class: 'list' }, r.recent_changes.map((c) => h('div', { class: 'item' }, h('div', { class: 'title' }, link(codeHash(p.id, c.path), c.path)), ...c.commits.map(commitLine)))),
            )
          : null,
        r.routes && r.routes.length ? h('section', { class: 'card' }, h('h2', null, 'HTTP endpoints', h('small', null, String(r.routes.length))), h('div', { class: 'list' }, r.routes.map((x) => routeItem(p, x)))) : null,
        r.files.length ? h('section', { class: 'card' }, h('h2', null, 'Files'), h('div', { class: 'list' }, r.files.map((x) => hitItem(p, x)))) : null,
      ),
    ),
  );
}

// -- git history ------------------------------------------------------------------------------

function commitLine(c) {
  return h('small', { class: 'commit' }, h('code', null, c.sha.slice(0, 10)), ` ${c.committed_at.slice(0, 10)} · ${c.subject}`);
}

function historyCard(p, file) {
  const card = h('section', { class: 'card' });
  into(card, 'Reading history…', async () => {
    const r = await api('GET', `/projects/${p.id}/files/history`, { params: { path: file, limit: 8, together: 8 } });
    fill(
      card,
      h('h2', null, 'History', h('small', null, plural(r.commits, 'commit'))),
      r.recent.length ? h('div', { class: 'list' }, r.recent.map((c) => h('div', { class: 'item' }, commitLine(c), h('small', { class: 'muted' }, ` ${plural(c.files_changed, 'file')}`)))) : empty('No commits touched this file in the stored history.'),
      r.co_changed.length
        ? h(
            'div',
            null,
            h('h3', null, 'Usually changed together with'),
            h('div', { class: 'list' }, r.co_changed.map((x) => h('div', { class: 'item' }, h('div', { class: 'title' }, link(codeHash(p.id, x.path), x.path), tag(`${x.together}× · ${Math.round(x.share * 100)}%`))))),
          )
        : null,
      ...r.notes.map((n) => h('p', { class: 'muted' }, n)),
    );
  });
  return card;
}

// -- HTTP routes ------------------------------------------------------------------------------

const LOCAL_HANDLERS = new Set(['decorator', 'next-app']); // handler is defined in the same file

function routeItem(p, r) {
  const target = r.handler && LOCAL_HANDLERS.has(r.framework) ? `${r.path}::${r.handler}` : r.path;
  return h(
    'div',
    { class: 'item' },
    h('div', { class: 'title' }, h('span', { class: 'method' }, r.method), h('code', { class: 'route' }, r.route), r.is_stale ? tag('stale', 'stale') : null),
    h('small', null, r.handler ? `${r.handler} · ` : '', link(codeHash(p.id, target), `${r.path}:${r.line}`), ` · ${r.framework}`),
  );
}

function routesCard(p) {
  const card = h('section', { class: 'card' });
  into(card, 'Finding endpoints…', async () => {
    const all = await api('GET', `/projects/${p.id}/routes`);
    if (!all.length) {
      fill(card, h('h2', null, 'HTTP endpoints'), empty('No endpoints recognised (FastAPI, Flask, Django, Express-style or Next.js).'));
      return;
    }
    const list = h('div', { class: 'list' });
    const filter = h('input', { placeholder: 'Filter by path, handler or file', autocomplete: 'off', 'aria-label': 'Filter endpoints' });
    const LIMIT = 200;
    const render = () => {
      const q = filter.value.trim().toLowerCase();
      const shown = all.filter((r) => !q || `${r.method} ${r.route} ${r.handler || ''} ${r.path}`.toLowerCase().includes(q));
      fill(list, ...shown.slice(0, LIMIT).map((r) => routeItem(p, r)), shown.length > LIMIT ? h('small', { class: 'muted' }, `${shown.length - LIMIT} more: narrow the filter.`) : null, shown.length ? null : empty('No endpoint matches.'));
    };
    filter.oninput = render;
    fill(card, h('h2', null, 'HTTP endpoints', h('small', null, String(all.length))), h('p', { class: 'muted' }, 'Declared in code and recognised by convention. Paths are as written: prefixes added where a router is mounted are not applied.'), filter, list);
    render();
  });
  return card;
}

// -- code (outline & relationships) ----------------------------------------------------------

function code(p, el, params) {
  const target = params.get('target') || '';
  const direction = params.get('direction') || 'dependents';
  const depth = params.get('depth') || '1';
  const resolvedOnly = params.get('resolved') === '1';
  const tInput = h('input', { placeholder: 'src/app/pricing.py or src/app/pricing.py::Cart.total', autocomplete: 'off' });
  tInput.value = target;
  const dSel = h('select', null, [['dependents', 'What uses it'], ['dependencies', 'What it uses'], ['tests', 'Tests that reach it']].map(([v, l]) => h('option', { value: v, selected: v === direction }, l)));
  const depthSel = h('select', null, ['1', '2', '3', '4', '5'].map((v) => h('option', { value: v, selected: v === depth }, `${v} hop${v === '1' ? '' : 's'}`)));
  const resolved = h('input', { type: 'checkbox', checked: resolvedOnly });
  const form = h(
    'form',
    {
      class: 'card tint form',
      onsubmit: (e) => {
        e.preventDefault();
        const t = tInput.value.trim();
        if (!t) return tInput.focus();
        location.hash = `#/p/${p.id}/code?target=${enc(t)}&direction=${dSel.value}&depth=${depthSel.value}${resolved.checked ? '&resolved=1' : ''}`;
      },
    },
    h('div', { class: 'row' }, h('label', null, 'File or symbol (relative to the project root)', tInput), h('label', { class: 'narrow' }, 'Show', dSel), h('label', { class: 'narrow' }, 'Depth', depthSel)),
    h('div', { class: 'row' }, h('label', { class: 'check' }, resolved, 'Resolved links only'), h('button', { class: 'btn', type: 'submit' }, 'Explore')),
  );
  const graph = h('section', { class: 'card' });
  const outline = h('section', { class: 'card' });
  fill(el, form);
  if (!target) {
    el.append(h('p', { class: 'muted' }, 'Pick a file from the Overview, a result from Ask, or type a path. Click any symbol to follow it.'), routesCard(p));
    return;
  }
  const file = target.split('::')[0];
  el.append(h('div', { class: 'split' }, graph, outline), historyCard(p, file));
  into(graph, 'Walking the graph…', async () => {
    const r = await api('GET', `/projects/${p.id}/relationships`, { params: { target, direction, depth, resolved_only: resolvedOnly || null, limit: 100 } });
    const title = { dependents: 'What uses it', dependencies: 'What it uses', tests: 'Tests that reach it' }[direction];
    fill(graph, 
      h('h2', null, title, h('small', null, String(r.total))),
      ...(r.warnings || []).map((w) => h('div', { class: 'note' }, w)),
      r.results.length
        ? h(
            'div',
            { class: 'list' },
            r.results.map((x) => {
              const label = targetLabel(x.path, x.symbol);
              return h(
                'div',
                { class: 'item' },
                h('div', { class: 'title' }, link(codeHash(p.id, label), label), tag(x.resolution, x.resolution), x.is_test ? tag('test', 'test') : null, x.distance > 1 ? tag(`${x.distance} hops`) : null),
                h('div', { class: 'via' }, x.via.map((v) => `${v.kind} (${v.method}${v.line ? `, line ${v.line}` : ''})`).join(' → ')),
              );
            }),
          )
        : empty('Nothing found in the graph. Framework dispatch (routes, signals) is not visible to it.'),
    );
  });
  into(outline, 'Reading the file…', async () => {
    const o = await api('GET', `/projects/${p.id}/files/outline`, { params: { path: file } });
    fill(outline, 
      h('h2', null, file, h('small', null, `${o.language || 'unknown'} · ${plural(o.symbols.length, 'symbol')}`)),
      o.is_stale ? h('div', { class: 'note' }, 'The file changed since it was indexed; re-index for current symbols.') : null,
      o.symbols.length
        ? h(
            'div',
            { class: 'list' },
            o.symbols.map((s) =>
              h(
                'div',
                { class: 'item' },
                h('div', { class: 'title' }, link(codeHash(p.id, `${file}::${s.qualified_name}`), s.qualified_name), tag(s.kind), h('small', null, `lines ${s.start_line}–${s.end_line}`)),
                s.signature ? h('div', { class: 'sig' }, s.signature) : null,
              ),
            ),
          )
        : empty('No symbols (or no parser for this language).'),
      o.imports && o.imports.length ? h('details', { class: 'more' }, h('summary', null, plural(o.imports.length, 'import')), h('div', { class: 'via' }, o.imports.map((i) => i.module + (i.name ? `.${i.name}` : '')).join(' · '))) : null,
    );
  });
}

// -- memory --------------------------------------------------------------------------------

function author() {
  return (localStorage.getItem(AUTHOR_KEY) || '').trim();
}

function needAuthor() {
  if (author()) return author();
  toast('Enter your name first (top of the Memory tab)', true);
  const field = document.getElementById('author');
  if (field) field.focus();
  return null;
}

// What a memory or suggestion is based on (ADR 0062): links for http(s), text otherwise.
function evidenceLine(evidence) {
  if (!evidence || !evidence.length) return null;
  return h('small', { class: 'evidence' }, 'evidence: ', ...evidence.flatMap((e, i) => [
    i ? ' · ' : '',
    /^https?:\/\//.test(e.ref)
      ? h('a', { href: e.ref, target: '_blank', rel: 'noopener noreferrer' }, `${e.kind} ${e.ref}`)
      : `${e.kind} ${e.ref}`,
  ]));
}

// An agent's suggested memory, waiting for a person (ADR 0034).
function suggestionItem(p, s, reload) {
  const prov = s.provenance;
  const decide = async (path, body, message) => {
    const who = needAuthor();
    if (!who) return;
    try {
      await api('POST', `/projects/${p.id}/memory-suggestions/${s.id}/${path}`, { body: { actor: who, ...body } });
      toast(message);
      reload();
    } catch (err) {
      if (err.status !== 401) toast(`${err.code}: ${err.message}`, true);
    }
  };
  const why = h('input', { placeholder: 'Why should it not become a memory?', autocomplete: 'off' });
  const rejectForm = h(
    'form',
    {
      class: 'row',
      hidden: true,
      onsubmit: (e) => {
        e.preventDefault();
        if (!why.value.trim()) return why.focus();
        decide('reject', { reason: why.value.trim() }, 'Rejected. The suggestion is kept with your reason.');
      },
    },
    h('label', null, 'Reason', why),
    h('button', { class: 'btn sm', type: 'submit' }, 'Reject'),
  );
  return h(
    'div',
    { class: 'item' },
    h('div', { class: 'title' }, h('b', null, s.title), tag(s.kind), tag('suggested', 'review')),
    h('small', null, `suggested by ${prov.source_type} ${prov.author}${prov.source_ref ? ` · ${prov.source_ref}` : ''} · ${when(s.suggested_at)}${s.supersedes ? ` · replaces ${s.supersedes.slice(0, 8)}` : ''}`),
    s.anchors && s.anchors.length ? h('div', { class: 'title' }, s.anchors.map((a) => link(codeHash(p.id, targetLabel(a.path, a.symbol)), targetLabel(a.path, a.symbol)))) : null,
    s.tags && s.tags.length ? h('div', { class: 'title' }, s.tags.map((t) => tag('#' + t))) : null,
    s.body ? h('div', { class: 'body' }, s.body) : null,
    evidenceLine(s.evidence),
    h(
      'div',
      { class: 'actions' },
      h('button', { class: 'btn sm', type: 'button', onclick: () => decide('approve', {}, 'Approved: now a team memory, labelled as the agent’s (asserted)') }, 'Approve'),
      h('button', { class: 'btn ghost sm', type: 'button', onclick: () => decide('approve', { verify: true }, 'Approved and verified by you') }, 'Approve and verify'),
      h('button', { class: 'btn ghost sm', type: 'button', onclick: () => ((rejectForm.hidden = !rejectForm.hidden), why.focus()) }, 'Reject…'),
    ),
    rejectForm,
  );
}

function memoryItem(p, m, reload, compact, reason) {
  const review = m.freshness && m.freshness.findings && m.freshness.findings.length;
  const prov = m.provenance;
  const actions = [];
  if (!compact && m.status === 'active') {
    const verify = h('button', { class: 'btn ghost sm', type: 'button' }, 'Still true');
    verify.onclick = async () => {
      const who = needAuthor();
      if (!who) return;
      try {
        await api('POST', `/projects/${p.id}/memory/${m.id}/verify`, { body: { actor: who } });
        toast('Verified and re-anchored to the current code');
        reload();
      } catch (err) {
        if (err.status !== 401) toast(`${err.code}: ${err.message}`, true);
      }
    };
    const why = h('input', { placeholder: 'Why is it wrong or obsolete?', autocomplete: 'off' });
    const retractForm = h(
      'form',
      {
        class: 'row',
        hidden: true,
        onsubmit: async (e) => {
          e.preventDefault();
          const who = needAuthor();
          if (!who || !why.value.trim()) return why.focus();
          try {
            await api('POST', `/projects/${p.id}/memory/${m.id}/retract`, { body: { actor: who, reason: why.value.trim() } });
            toast('Retracted. It stays readable, with its history.');
            reload();
          } catch (err) {
            if (err.status !== 401) toast(`${err.code}: ${err.message}`, true);
          }
        },
      },
      h('label', null, 'Reason', why),
      h('button', { class: 'btn sm', type: 'submit' }, 'Retract'),
    );
    const retract = h('button', { class: 'btn ghost sm', type: 'button', onclick: () => ((retractForm.hidden = !retractForm.hidden), why.focus()) }, 'Retract…');
    actions.push(h('div', { class: 'actions' }, verify, retract), retractForm);
  }
  return h(
    'div',
    { class: 'item' },
    h(
      'div',
      { class: 'title' },
      h('b', null, m.title),
      tag(m.kind),
      tag(m.confidence, m.confidence),
      m.status !== 'active' ? tag(m.status, 'red') : null,
      review ? tag('needs review', 'review') : m.status === 'active' ? tag('fresh', 'fresh') : null,
    ),
    h('small', null, `${prov.source_type}: ${prov.author}${prov.source_ref ? ` · ${prov.source_ref}` : ''} · recorded ${when(m.created_at)} · verified ${when(m.last_verified_at)}`),
    reason ? h('small', null, reason) : null,
    m.anchors && m.anchors.length ? h('div', { class: 'title' }, m.anchors.map((a) => link(codeHash(p.id, targetLabel(a.path, a.symbol)), targetLabel(a.path, a.symbol)))) : null,
    m.tags && m.tags.length ? h('div', { class: 'title' }, m.tags.map((t) => tag('#' + t))) : null,
    m.body && !compact ? h('div', { class: 'body' }, m.body) : null,
    review ? h('div', { class: 'note' }, m.freshness.findings.map((f) => h('div', null, (f.anchor ? `${f.anchor}: ` : '') + f.detail))) : null,
    ...actions,
  );
}

function memory(p, el) {
  const who = h('input', { id: 'author', placeholder: 'Your name, recorded as the author', autocomplete: 'name' });
  who.value = author();
  who.onchange = () => localStorage.setItem(AUTHOR_KEY, who.value.trim());
  const kind = h('select', null, h('option', { value: '' }, 'All kinds'), KINDS.map((k) => h('option', { value: k }, k)));
  const status = h('select', null, ['active', 'superseded', 'retracted'].map((s) => h('option', { value: s }, s)));
  const reviewOnly = h('input', { type: 'checkbox' });
  const q = h('input', { type: 'search', placeholder: 'Search memories', autocomplete: 'off' });
  const list = h('section', { class: 'card' });
  const form = newMemoryForm(p, () => load());
  form.hidden = true;
  const toggle = h('button', { class: 'btn', type: 'button', onclick: () => ((form.hidden = !form.hidden), form.hidden || form.querySelector('input').focus()) }, 'Record a memory');
  const imp = h('section', { class: 'card' });
  imp.hidden = true;
  const importBtn = h('button', { class: 'btn ghost', type: 'button', onclick: () => ((imp.hidden = !imp.hidden), imp.hidden || importPanel(p, imp, () => load())) }, 'Import from repo files');

  const load = () =>
    into(list, 'Loading memories…', async () => {
      const [items, ov, suggested] = await Promise.all([
        api('GET', `/projects/${p.id}/memory`, {
          params: { kind: kind.value || null, status: q.value.trim() ? null : status.value, needs_review: reviewOnly.checked || null, q: q.value.trim() || null },
        }),
        api('GET', `/projects/${p.id}/memory-overlaps`),
        api('GET', `/projects/${p.id}/memory-suggestions`),
      ]);
      const titles = Object.fromEntries(items.map((m) => [m.id, m.title]));
      const pairs = ov.overlaps.filter((o) => titles[o.first] && titles[o.second]);
      fill(list, 
        suggested.length
          ? h(
              'section',
              { class: 'card tint' },
              h('h2', null, 'Suggested by agents', h('small', null, String(suggested.length))),
              h('p', { class: 'muted' }, 'Not team memories yet: agents do not see these until you approve them. Approving keeps them labelled as the agent’s and asserted; verify only what you know is true.'),
              h('div', { class: 'list' }, suggested.map((s) => suggestionItem(p, s, load))),
            )
          : null,
        h('h2', null, 'Engineering memory', h('small', null, String(items.length))),
        pairs.length
          ? h(
              'div',
              { class: 'note' },
              h('b', null, `${plural(pairs.length, 'pair')} to compare. `),
              'These may disagree or repeat each other; BitRoot cannot tell which. Retract or supersede one if so.',
              h('ul', null, pairs.map((o) => h('li', null, `“${titles[o.first]}” and “${titles[o.second]}”: ${o.detail}`))),
            )
          : null,
        items.length ? h('div', { class: 'list' }, items.map((m) => memoryItem(p, m, load))) : empty('Nothing recorded here yet. Decisions, constraints and known bugs belong here, anchored to the code they describe.'),
      );
    });
  for (const c of [kind, status, reviewOnly]) c.onchange = load;
  q.onkeydown = (e) => e.key === 'Enter' && load();

  fill(el, 
    h('div', { class: 'card tint' }, h('div', { class: 'row' }, h('label', null, 'You are', who), h('label', { class: 'narrow' }, 'Kind', kind), h('label', { class: 'narrow' }, 'Status', status), h('label', null, 'Search', q)), h('div', { class: 'row' }, h('label', { class: 'check' }, reviewOnly, 'Only memories that need review'), h('span', { style: null }), importBtn, toggle)),
    imp,
    form,
    list,
  );
  load();
}

// Preview, then import AGENTS.md/CLAUDE.md-style instructions and ADRs (ADR 0021).
function importPanel(p, el, done) {
  into(el, 'Reading instruction files and ADRs…', async () => {
    const r = await api('POST', `/projects/${p.id}/memory-import`, { body: { dry_run: true } });
    const changes = r.added.length + r.updated.length + r.retracted.length;
    const group = (label, cls, titles) =>
      titles.length ? h('div', null, h('b', null, `${label} `, h('small', null, String(titles.length))), h('ul', { class: `imports ${cls}` }, titles.map((t) => h('li', null, t)))) : null;
    const go = h('button', { class: 'btn', type: 'button' }, changes ? `Import ${plural(changes, 'change')}` : 'Nothing to import');
    go.disabled = !changes;
    go.onclick = async () => {
      go.disabled = true;
      try {
        const done_ = await api('POST', `/projects/${p.id}/memory-import`, { body: { dry_run: false } });
        toast(`Imported: ${done_.added.length} new, ${done_.updated.length} updated, ${done_.retracted.length} retracted`);
        el.hidden = true;
        done();
      } catch (err) {
        go.disabled = false;
        if (err.status !== 401) toast(`${err.code}: ${err.message}`, true);
      }
    };
    fill(el,
      h('h2', null, 'Import from repository files'),
      h('p', { class: 'muted' }, 'Reads AGENTS.md, CLAUDE.md, .cursorrules, Copilot instructions and ADRs in docs/adr. Files are never changed. Imported memories are labelled asserted and point back at their file.'),
      r.files.length ? h('details', { class: 'muted' }, h('summary', null, `Read ${plural(r.files.length, 'file')}`), h('p', null, r.files.join(', '))) : empty('No instruction files or ADRs found in this project.'),
      group('New', 'add', r.added),
      group('Changed in the file', 'upd', r.updated),
      group('No longer in the file (will be retracted)', 'del', r.retracted),
      r.unchanged ? h('p', { class: 'muted' }, `${plural(r.unchanged, 'memory')} already up to date.`) : null,
      r.skipped.length ? h('p', { class: 'muted' }, `Skipped: ${r.skipped.join('; ')}`) : null,
      h('div', null, go),
    );
  });
}

function newMemoryForm(p, done) {
  const kind = h('select', null, KINDS.map((k) => h('option', { value: k }, k)));
  const title = h('input', { placeholder: 'One line, e.g. “Prices are stored in cents”', maxlength: 200, autocomplete: 'off' });
  const body = h('textarea', { placeholder: 'Details and rationale' });
  const anchors = h('textarea', { rows: 2, placeholder: 'One per line: src/app/pricing.py or src/app/pricing.py::Cart.total' });
  const tags = h('input', { placeholder: 'billing, money', autocomplete: 'off' });
  const ref = h('input', { placeholder: 'PR, issue, commit or URL (optional)', autocomplete: 'off' });
  const save = h('button', { class: 'btn', type: 'submit' }, 'Save memory');
  return h(
    'form',
    {
      class: 'card form',
      onsubmit: async (e) => {
        e.preventDefault();
        const who = needAuthor();
        if (!who) return;
        save.disabled = true;
        try {
          await api('POST', `/projects/${p.id}/memory`, {
            body: {
              kind: kind.value,
              title: title.value.trim(),
              body: body.value,
              source_type: 'human',
              author: who,
              source_ref: ref.value.trim() || null,
              tags: tags.value.split(',').map((t) => t.trim()).filter(Boolean),
              anchors: anchors.value.split('\n').map((a) => a.trim()).filter(Boolean),
            },
          });
          toast('Memory recorded');
          e.target.reset();
          e.target.hidden = true;
          done();
        } catch (err) {
          if (err.status !== 401) toast(`${err.code}: ${err.message}`, true);
        } finally {
          save.disabled = false;
        }
      },
    },
    h('h2', null, 'Record a memory'),
    h('div', { class: 'row' }, h('label', { class: 'narrow' }, 'Kind', kind), h('label', null, 'Title', title)),
    h('label', null, 'Details', body),
    h('label', null, 'Anchored to (files or symbols; BitRoot flags the memory when that code changes)', anchors),
    h('div', { class: 'row' }, h('label', null, 'Tags (comma separated)', tags), h('label', null, 'Source', ref)),
    h('div', null, save),
  );
}

// -- changes --------------------------------------------------------------------------------

function changes(p, el) {
  const mode = h('select', null, [['work', 'Working tree vs HEAD (with untracked files)'], ['staged', 'Staged changes'], ['spec', 'A commit or range…']].map(([v, l]) => h('option', { value: v }, l)));
  const spec = h('input', { placeholder: 'HEAD, HEAD~3..HEAD, main...feature', autocomplete: 'off' });
  const specLabel = h('label', { hidden: true }, 'Commit or range', spec);
  mode.onchange = () => (specLabel.hidden = mode.value !== 'spec');
  const depth = h('select', null, ['1', '2', '3', '4'].map((v) => h('option', { value: v, selected: v === '2' }, `${v} hop${v === '1' ? '' : 's'}`)));
  const resolved = h('input', { type: 'checkbox' });
  const out = h('div', { class: 'grid' });
  fill(el, 
    h(
      'form',
      {
        class: 'card tint form',
        onsubmit: (e) => {
          e.preventDefault();
          const body = { staged: mode.value === 'staged', spec: mode.value === 'spec' ? spec.value.trim() || null : null, depth: Number(depth.value), resolved_only: resolved.checked, limit: 100 };
          into(out, 'Reading git and walking the graph…', async () => renderImpact(p, out, await api('POST', `/projects/${p.id}/changes/analyze`, { body })));
        },
      },
      h('div', { class: 'row' }, h('label', null, 'Compare', mode), specLabel, h('label', { class: 'narrow' }, 'Depth', depth)),
      h('div', { class: 'row' }, h('label', { class: 'check' }, resolved, 'Resolved links only'), h('button', { class: 'btn', type: 'submit' }, 'Analyse')),
      h('p', { class: 'muted' }, 'Git is only read. The graph comes from the last index, so re-index first if the code moved on.'),
    ),
    out,
  );
}

function impactList(p, items, emptyText) {
  return items.length
    ? h(
        'div',
        { class: 'list' },
        items.map((x) => {
          const label = targetLabel(x.path, x.symbol);
          return h(
            'div',
            { class: 'item' },
            h('div', { class: 'title' }, link(codeHash(p.id, label), label), tag(x.resolution, x.resolution), x.distance > 1 ? tag(`${x.distance} hops`) : null, x.reached_from > 1 ? tag(`from ${x.reached_from} changes`, 'red') : null, x.changed_in_diff ? tag('edited in this change', 'test') : null),
            h('small', null, x.reason),
          );
        }),
      )
    : empty(emptyText);
}

function renderImpact(p, out, r) {
  const t = r.totals || {};
  const shown = (key, list) => (t[key] > list.length ? ` (showing ${list.length} of ${t[key]})` : '');
  fill(out, 
    h('div', { class: 'card' }, h('h2', null, r.spec, h('small', null, `${r.old} → ${r.new}`)), r.subject ? h('p', null, r.subject) : null, h('div', { class: 'note plain' }, 'These are places to check, not predicted failures.')),
    ...(r.warnings || []).map((w) => h('div', { class: 'note' }, w)),
    h('div', { class: 'stats' }, stat(t.files, 'files changed'), stat(t.symbols, 'symbols changed'), stat(t.known_dependents, 'known dependents', t.known_dependents > 0), stat(t.potentially_affected, 'potentially affected'), stat(t.tests, 'related tests'), stat(t.memories, 'memories to review', t.memories > 0)),
    h(
      'div',
      { class: 'split' },
      h(
        'section',
        { class: 'card' },
        h('h2', null, 'Changed'),
        r.files.length
          ? h(
              'div',
              { class: 'list' },
              r.files.map((f) =>
                h(
                  'div',
                  { class: 'item' },
                  h('div', { class: 'title' }, h('code', null, f.old_path && f.old_path !== f.path ? `${f.old_path} → ${f.path}` : f.path), tag(f.status), h('small', null, `+${f.lines_added} −${f.lines_removed}`), f.is_test ? tag('test', 'test') : null),
                  f.analysed ? null : h('small', null, f.note || 'not analysed'),
                  f.symbols.map((s) => h('div', { class: 'title' }, link(codeHash(p.id, `${s.path}::${s.qualified_name}`), s.qualified_name), tag(s.change, s.change === 'deleted' ? 'red' : ''), s.signature_changed ? tag('signature changed', 'review') : null)),
                  f.module_lines && f.module_lines.length ? h('small', null, `${plural(f.module_lines.length, 'module-level line')} changed`) : null,
                  f.import_lines && f.import_lines.length ? h('small', null, `${plural(f.import_lines.length, 'import line')} changed (importers are not affected)`) : null,
                ),
              ),
            )
          : empty('No changes.'),
      ),
      h(
        'div',
        { class: 'grid' },
        h('section', { class: 'card' }, h('h2', null, 'Known dependents', h('small', null, 'one resolved link away' + shown('known_dependents', r.known))), impactList(p, r.known, 'None.')),
        h('section', { class: 'card' }, h('h2', null, 'Related tests', h('small', null, shown('tests', r.tests))), impactList(p, r.tests, 'No tests reach the change.')),
        h('section', { class: 'card' }, h('h2', null, 'Potentially affected', h('small', null, 'further away or inferred' + shown('potentially_affected', r.potential))), impactList(p, r.potential, 'None.')),
        h('section', { class: 'card' }, h('h2', null, 'Memories to review'), r.memories.length ? h('div', { class: 'list' }, r.memories.map((x) => memoryItem(p, x.memory, null, true, x.reason))) : empty('No memories are anchored to the changed code.')),
      ),
    ),
  );
}

// -- agent setup ----------------------------------------------------------------------------

function agents(p, el) {
  const exe = (about && about.executable) || '/path/to/BitRoot/.venv/bin/bitroot';
  const config = JSON.stringify({ mcpServers: { bitroot: { command: exe, args: ['mcp', '-p', p.root_path] } } }, null, 2);
  const quote = (s) => (/^[\w@%+=:,./-]+$/.test(s) ? s : `'${s.replace(/'/g, `'\\''`)}'`);
  const add = `claude mcp add bitroot -- ${quote(exe)} mcp -p ${quote(p.root_path)}`;
  const block = (title, text, label, note) =>
    h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', null, title), h('button', { class: 'btn ghost sm', type: 'button', onclick: () => copy(text, label) }, 'Copy')), h('pre', { class: 'code' }, text), note ? h('p', { class: 'muted' }, note) : null);
  fill(el, 
    h('div', { class: 'note plain' }, 'Coding agents reach this project through BitRoot’s MCP server, which the agent starts itself. Agents can read the index and suggest memories; nothing becomes a memory until you approve it on the Memory tab or with ', h('code', null, 'bitroot memory approve'), ' (always labelled as the agent’s). ', h('code', null, '--no-suggest'), ' turns suggestions off; ', h('code', null, '--allow-writes'), ' also lets agents refresh the index.'),
    about && !about.executable ? h('div', { class: 'note' }, 'Could not find the bitroot executable on PATH; replace the command below with its full path.') : null,
    h(
      'div',
      { class: 'cols' },
      block('Claude Code: one command', add, 'Command', 'Run it in a terminal inside the project. Needs the MCP extra: uv sync --extra mcp.'),
      block('Any MCP client: .mcp.json', config, 'Config', 'Put this in .mcp.json at the project root, or in your client’s MCP settings.'),
    ),
    h(
      'section',
      { class: 'card' },
      h('h2', null, 'What the agent can ask'),
      h(
        'div',
        { class: 'list' },
        [
          ['retrieve_context', 'a briefing for a task: code, tests, dependents and memories'],
          ['search_code', 'ranked symbols, files and memories'],
          ['get_relationships', 'what uses X, what X uses, which tests reach X'],
          ['analyze_change_impact', 'what an edit touched and may affect'],
          ['retrieve_memory', 'decisions, constraints and bugs, with provenance and freshness'],
          ['get_project_structure · get_architecture · get_file_outline · list_projects', 'orientation'],
        ].map(([name, what]) => h('div', { class: 'item' }, h('div', { class: 'title' }, h('code', null, name)), h('small', null, what))),
      ),
    ),
  );
}

const VIEWS = { overview, ask, code, memory, changes, agents };

boot();
