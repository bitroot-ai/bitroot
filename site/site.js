{
  // briefing section: type the request, light the hook steps, then print the briefing.
  // Without JS, or with reduced motion, everything is simply shown.
  const brief = document.querySelector('.brief');
  const quiet = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (brief && !quiet && 'IntersectionObserver' in window) {
    const said = brief.querySelector('.said');
    const text = said.textContent;
    const steps = [...brief.querySelectorAll('.flow li')];
    const lines = [...brief.querySelectorAll('.term .cmd, .term .sec h4, .term .row, .term .foot')];
    const wait = ms => new Promise(r => setTimeout(r, ms));
    said.style.minHeight = said.offsetHeight + 'px';
    said.textContent = '';
    brief.classList.add('anim');
    const play = async () => {
      said.classList.add('typing');
      for (let i = 1; i <= text.length; i++) { said.textContent = text.slice(0, i); await wait(32); }
      await wait(350);
      said.classList.remove('typing');
      for (const s of steps) { s.classList.add('on'); await wait(380); }
      for (const l of lines) { l.classList.add('on'); await wait(l.matches('h4, .cmd') ? 260 : 150); }
    };
    const io = new IntersectionObserver(entries => {
      if (entries.some(e => e.isIntersecting)) { io.disconnect(); play(); }
    }, { threshold: 0.35 });
    io.observe(brief);
  }
}
{
  // mobile menu: close after choosing a section
  const menu = document.querySelector('nav .menu');
  menu?.querySelectorAll('a').forEach(a => a.addEventListener('click', () => { menu.open = false; }));
}
{
  // copy buttons for single commands: <button data-copy="id">
  document.querySelectorAll('[data-copy]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const text = document.getElementById(btn.dataset.copy).textContent.trim();
      let copied = true;
      try { await navigator.clipboard.writeText(text); btn.textContent = 'Copied'; }
      catch {
        copied = false;
        getSelection().selectAllChildren(document.getElementById(btn.dataset.copy));
        btn.textContent = 'Selected';
      }
      setTimeout(() => { btn.textContent = 'Copy'; }, 2000);
      const hint = btn.dataset.hint && document.getElementById(btn.dataset.hint);
      if (hint) {
        hint.innerHTML = nextSteps(copied);
        hint.hidden = false;
        const under = hint.nextElementSibling;  // the hint already says what to run next
        if (under?.classList.contains('under')) under.hidden = true;
      }
    });
  });
  // the install command is copied in the browser; this says how to run it on this machine
  // (no web page can open a terminal or type into one)
  function system() {
    const ua = navigator.userAgent, platform = navigator.userAgentData?.platform || navigator.platform || '';
    const touch = navigator.maxTouchPoints > 1;
    if (/Android|iPhone|iPad|iPod/.test(ua) || (/mac/i.test(platform) && touch)) return 'phone';
    if (/mac/i.test(platform)) return 'mac';
    if (/win/i.test(platform)) return 'windows';
    return 'linux';
  }
  function nextSteps(copied) {
    const k = keys => keys.map(x => `<kbd>${x}</kbd>`).join('');
    const paste = { mac: k(['⌘', 'V']), linux: k(['Ctrl', 'Shift', 'V']), windows: 'right-click' };
    const os = system();
    const copy = os === 'mac' ? k(['⌘', 'C']) : k(['Ctrl', 'C']);
    const got = copied ? '<b>Copied.</b>' : `<b>Selected.</b> Copy it with ${copy}.`;
    const then = ' When it asks, drag your project folder into the window.';
    switch (os) {
      case 'mac':
        return `${got} Open Terminal: ${k(['⌘', 'Space'])}, type <b>Terminal</b>, ${k(['Return'])}. Then ${paste.mac} and ${k(['Return'])}.${then}`;
      case 'windows':
        return `${got} On Windows, BitRoot runs in WSL: open <b>Ubuntu</b> from the Start menu, ${paste.windows} to paste, ${k(['Enter'])}.${then} <a href="/setup">No WSL yet?</a>`;
      case 'phone':
        return `${got} BitRoot installs on a Mac or Linux computer. Send the command to yourself and run it there, or open <a href="/setup">setup</a> on your computer.`;
      default:
        return `${got} Open a terminal (${k(['Ctrl', 'Alt', 'T'])} on most desktops), then ${paste.linux} and ${k(['Enter'])}.${then}`;
    }
  }
}
{
  // agent tabs in the install section; without JS every agent's command is listed
  const tabs = [...document.querySelectorAll('.tabs [role="tab"]')];
  if (tabs.length) {
    document.documentElement.classList.add('js');
    const show = tab => tabs.forEach(t => {
      const on = t === tab;
      t.setAttribute('aria-selected', on);
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
    });
    tabs.forEach((t, i) => {
      t.addEventListener('click', () => show(t));
      t.addEventListener('keydown', e => {
        const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
        if (d) { const n = tabs[(i + d + tabs.length) % tabs.length]; show(n); n.focus(); }
      });
    });
    show(tabs[0]);
  }
}
{
  // the nav's Install button: on the setup page itself, scroll to the install step
  // and replay its highlight, even when the address already ends in #install
  const step = document.getElementById('install');
  const btn = document.querySelector('nav a.btn[href="/setup#install"]');
  if (step && btn) {
    btn.addEventListener('click', e => {
      e.preventDefault();
      history.replaceState(null, '', '#install');
      step.classList.remove('flash');
      void step.offsetWidth;  // restart the CSS animation
      step.classList.add('flash');
      step.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
      step.querySelector('button')?.focus({ preventScroll: true });
    });
  }
}
{
  // `bitroot changes` walk: light the graph one step at a time, in step with the report.
  // Plays while on screen; clicking a step jumps there and pauses. Without JS, or
  // with reduced motion, the whole graph, the edit and the report are simply shown.
  const walk = document.getElementById('walk');
  if (walk && 'IntersectionObserver' in window) {
    const quiet = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const buttons = [...walk.querySelectorAll('.wsteps button')];
    const cap = walk.querySelector('.wcap');
    const play = walk.querySelector('.wplay');
    const tabs = [...walk.querySelectorAll('.wtab')];
    const panes = [...walk.querySelectorAll('[data-pane]')];
    const caps = [
      'You change the body of price() and stage it. BitRoot sees which function changed, and that its signature did not.',
      'It follows the resolved call links in its index: checkout() and Cart.total() call price().',
      'One link further: pay() calls checkout(). Reported as potentially affected, not as broken.',
      'Tests linked to that code: run these two rather than the whole suite.',
      'A decision your team anchored to price(). The edit touched it, so it is worth a second look.',
    ];
    const tab = name => {
      tabs.forEach(t => t.classList.toggle('act', t.dataset.tab === name));
      panes.forEach(p => p.classList.toggle('act', p.dataset.pane === name));
    };
    // show(k, pane): steps 0..k lit, step k current
    const show = (k, pane = k === 0 ? 'edit' : 'report') => {
      buttons.forEach((b, i) => {
        b.classList.toggle('on', i <= k);
        b.classList.toggle('cur', i === k);
        b.setAttribute('aria-current', i === k ? 'step' : 'false');
      });
      for (let i = 0; i < 5; i++) {
        walk.querySelectorAll('.s' + i).forEach(el => {
          el.classList.toggle('on', i <= k);
          el.classList.toggle('cur', i === k);
        });
      }
      cap.textContent = caps[k];
      tab(pane);
    };
    walk.classList.add('js');
    let playing = !quiet, visible = false, timer = null, at = 0, phase = 0;
    const setPlay = on => { playing = on; play.textContent = on ? 'Pause' : 'Play'; schedule(); };
    const tick = () => {
      // step 0 has two phases: the edit, then the report's first lines
      if (at === 0 && phase === 0) { phase = 1; show(0, 'report'); }
      else if (at < 4) { at += 1; phase = 0; show(at); }
      else { at = 0; phase = 0; show(0); }
      schedule();
    };
    const schedule = () => {
      clearTimeout(timer);
      if (!playing || !visible || document.hidden) return;
      const ms = at === 0 && phase === 0 ? 3200 : at === 4 ? 6000 : 3400;
      timer = setTimeout(tick, ms);
    };
    buttons.forEach((b, i) => b.addEventListener('click', () => {
      at = i; phase = i === 0 ? 0 : 1; show(i); setPlay(false);
    }));
    tabs.forEach(t => t.addEventListener('click', () => { tab(t.dataset.tab); setPlay(false); }));
    play.addEventListener('click', () => {
      if (!playing && at === 4) { at = 0; phase = 0; show(0); }
      setPlay(!playing);
    });
    if (quiet) { show(4); play.textContent = 'Play'; } else show(0);
    new IntersectionObserver(es => { visible = es[0].isIntersecting; schedule(); }, { threshold: 0.3 }).observe(walk);
    document.addEventListener('visibilitychange', schedule);
  }
}
{
  // testers page: the tester portal (ADR 0070, 0072). Sign in with GitHub, Google or as
  // a guest; file reports with /api/note; follow them with /api/mine.
  const signCard = document.getElementById('signin-card');
  const reportCard = document.getElementById('report-card');
  const post = (url, data) => fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(data || {}) });
  const say = (el, text, cls) => { if (el) { el.textContent = text; el.className = 'small ' + (cls || ''); } };
  const esc = t => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let me = { signedIn: false, avatars: [] };

  function confetti() {
    if (calm) return;
    const c = document.createElement('canvas');
    c.className = 'confetti'; c.setAttribute('aria-hidden', 'true');
    document.body.appendChild(c);
    const x = c.getContext('2d'), dpr = window.devicePixelRatio || 1;
    const W = c.width = innerWidth * dpr, H = c.height = innerHeight * dpr;
    const colors = ['#ff4a1c', '#111111', '#ffb199', '#ffd166', '#4285f4', '#34a853'];
    const bits = Array.from({ length: 170 }, (_, i) => ({
      x: W / 2 + (Math.random() - .5) * W * .25, y: H * .55,
      vx: (Math.random() - .5) * 26 * dpr, vy: -(12 + Math.random() * 20) * dpr,
      w: (6 + Math.random() * 6) * dpr, h: (8 + Math.random() * 8) * dpr,
      r: Math.random() * 6, vr: (Math.random() - .5) * .4, c: colors[i % colors.length] }));
    const t0 = performance.now();
    (function frame(t) {
      x.clearRect(0, 0, W, H);
      for (const b of bits) {
        b.vy += .55 * dpr; b.vx *= .985; b.x += b.vx; b.y += b.vy; b.r += b.vr;
        x.save(); x.translate(b.x, b.y); x.rotate(b.r); x.fillStyle = b.c;
        x.fillRect(-b.w / 2, -b.h / 2, b.w, b.h * Math.abs(Math.cos(b.r * 2))); x.restore();
      }
      if (t - t0 < 3200) requestAnimationFrame(frame); else c.remove();
    })(t0);
  }

  const tabNew = document.getElementById('tab-new'), tabMine = document.getElementById('tab-mine');
  function tab(which) {
    if (!tabNew) return;
    const mine = which === 'mine';
    tabNew.setAttribute('aria-selected', String(!mine)); tabMine.setAttribute('aria-selected', String(mine));
    document.getElementById('pane-new').hidden = mine; document.getElementById('pane-mine').hidden = !mine;
    if (mine) loadMine();
  }
  tabNew?.addEventListener('click', () => tab('new'));
  tabMine?.addEventListener('click', () => tab('mine'));

  function showAvatar() {
    const i = me.avatar ?? 0;
    document.getElementById('my-avatar').textContent = me.avatars[i] || '🦊';
    const r = document.querySelector('input[name=myavatar][value="' + i + '"]'); if (r) r.checked = true;
  }
  async function who() {
    if (!signCard) return;
    try { const r = await fetch('/api/me', { cache: 'no-store' }); me = await r.json(); } catch {}
    signCard.hidden = !!me.signedIn;
    reportCard.hidden = !me.signedIn;
    if (me.signedIn) {
      document.getElementById('who').textContent = me.name;
      document.getElementById('who-via').textContent = me.guest ? 'Guest · unverified' : me.provider === 'github' ? 'GitHub @' + me.login : 'Google';
      document.getElementById('wall-box').hidden = !!me.guest;
      showAvatar();
      loadMine(true);
    }
    const q = new URLSearchParams(location.search).get('signin');
    const why = { expired: 'That sign-in expired. Please try again.', cancelled: 'Sign-in was cancelled.',
      young: 'This GitHub account is under 30 days old. Please use an older account, Google, or join as a guest.',
      unverified: 'This Google account has no verified email.', off: 'Sign-in is not switched on yet. Please try again soon.',
      terms: 'Please agree to the tester terms first.', error: 'Sign-in failed. Please try again.' }[q];
    if (why && !me.signedIn) say(document.getElementById('signin-status'), why, 'err');
  }
  who();

  const terms = document.getElementById('terms');
  const signStatus = document.getElementById('signin-status');
  const providers = document.querySelectorAll('a.pbtn');
  const syncTerms = () => providers.forEach(p => {
    p.setAttribute('aria-disabled', String(!terms.checked));
    p.href = '/api/login?provider=' + p.dataset.provider + (terms.checked ? '&terms=1' : '');
  });
  terms?.addEventListener('change', syncTerms); if (terms) syncTerms();
  const needTerms = () => { terms.focus(); say(signStatus, 'Please agree to the tester terms first.', 'err'); };
  providers.forEach(p => p.addEventListener('click', e => { if (!terms.checked) { e.preventDefault(); needTerms(); } }));

  const guestOpen = document.getElementById('guest-open'), guestForm = document.getElementById('guest-form');
  guestOpen?.addEventListener('click', () => {
    guestForm.hidden = !guestForm.hidden;
    guestOpen.setAttribute('aria-expanded', String(!guestForm.hidden));
    if (!guestForm.hidden) guestForm.name.focus();
  });
  guestForm?.addEventListener('submit', async e => {
    e.preventDefault();
    if (!terms.checked) return needTerms();
    const name = guestForm.name.value.trim();
    if (name.length < 2) { guestForm.name.focus(); return say(signStatus, 'Pick a name (2 characters or more).', 'err'); }
    const btn = guestForm.querySelector('button'); btn.disabled = true;
    try {
      const r = await post('/api/guest', { name, avatar: Number(guestForm.avatar.value), terms: true });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || 'Could not sign you in; please try again.');
      await who();
    } catch (err) { say(signStatus, err.message, 'err'); }
    finally { btn.disabled = false; }
  });

  document.getElementById('signout')?.addEventListener('click', async () => { await post('/api/me'); mineLoaded = null; who(); });
  document.querySelectorAll('input[name=myavatar]').forEach(r => r.addEventListener('change', async () => {
    const r2 = await post('/api/me', { avatar: Number(r.value) });
    if (r2.ok) { me.avatar = Number(r.value); showAvatar(); document.getElementById('avpick').open = false; }
  }));

  // my reports, with each one's stage and timeline
  const STEPS = [['received', '📥', 'Received'], ['confirmed', '🔍', 'Confirmed'], ['fixing', '🛠️', 'Being fixed'], ['fixed', '✅', 'Fixed']];
  const ENDS = { closed: ['🚫', "Won't fix"], duplicate: ['🔁', 'Duplicate'] };
  const LABEL = { received: 'Received', confirmed: 'Confirmed', fixing: 'Being fixed', fixed: 'Fixed', closed: "Won't fix", duplicate: 'Duplicate' };
  const day = d => d ? new Date(d).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '';
  let mineLoaded = null;
  // numbers this browser filed, so a new report shows before GitHub's list catches up
  const filed = () => { try { return JSON.parse(localStorage.getItem('br_filed') || '[]'); } catch { return []; } };
  const remember = n => { try { localStorage.setItem('br_filed', JSON.stringify([n, ...filed().filter(x => x !== n)].slice(0, 10))); } catch {} };
  async function loadMine(quietly) {
    const box = document.getElementById('mine');
    if (!box) return;
    if (mineLoaded && quietly) return;
    let data;
    try {
      const r = await fetch('/api/mine?n=' + filed().join(','), { cache: 'no-store' });
      data = await r.json();
      if (!r.ok) throw new Error(data.error || 'Could not load your reports.');
    } catch (err) { box.innerHTML = '<p class="empty">' + esc(err.message) + '</p>'; return; }
    mineLoaded = data.reports;
    const reps = data.reports;
    const fixed = reps.filter(r => r.stage === 'fixed').length;
    const open = reps.filter(r => r.stage === 'confirmed' || r.stage === 'fixing').length;
    document.getElementById('st-reports').textContent = reps.length;
    document.getElementById('st-open').textContent = open;
    document.getElementById('st-fixed').textContent = fixed;
    document.getElementById('mine-count').textContent = reps.length ? reps.length : '';
    if (!reps.length) {
      box.innerHTML = '<p class="empty">No reports yet. Your first one shows up here, and you can watch it move to fixed.</p>';
      return;
    }
    box.innerHTML = '<ol class="reps">' + reps.map(r => {
      const reached = r.stage in ENDS ? 1 : STEPS.findIndex(s => s[0] === r.stage);
      const track = STEPS.map((s, i) => {
        if (r.stage in ENDS && i === STEPS.length - 1) {
          const [ic, lb] = ENDS[r.stage];
          return '<li class="on end"><i>' + ic + '</i><b>' + lb + '</b><small>' + day(r.at[r.stage]) + '</small></li>';
        }
        if (r.stage in ENDS && i > 0) return '<li class="skip"><i>' + s[1] + '</i><b>' + s[2] + '</b><small></small></li>';
        const on = i <= reached;
        return '<li class="' + (on ? 'on' : '') + (i === reached ? ' now' : '') + '"><i>' + s[1] + '</i><b>' + s[2] + '</b><small>' + (on ? day(r.at[s[0]]) : '') + '</small></li>';
      }).join('');
      return '<li class="rep st-' + r.stage + '"><div class="rtop"><a href="' + esc(r.url) + '">#' + r.number + '</a><b>' + esc(r.title) + '</b>' +
        '<span class="pill">' + esc(LABEL[r.stage]) + '</span></div><ol class="track">' + track + '</ol>' +
        (r.reply ? '<blockquote><span class="small">Reply from the BitRoot team · ' + day(r.reply.at) + '</span>' + esc(r.reply.text) + '</blockquote>' : '') +
        '<a class="small" href="' + esc(r.url) + '">' + (r.comments ? r.comments + (r.comments === 1 ? ' comment' : ' comments') + ' · ' : '') + 'Open on GitHub</a></li>';
    }).join('') + '</ol>';
  }

  const form = document.getElementById('quick');
  const status = document.getElementById('quick-status');
  const sev = document.getElementById('severity');
  const syncKind = () => { if (sev && form) sev.hidden = form.kind.value !== 'Bug'; };
  form?.addEventListener('change', syncKind); syncKind();
  form?.addEventListener('submit', async e => {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(form));
    d.wall = !!d.wall;
    if (String(d.actual || '').trim().length < 10) { form.actual.focus(); return say(status, 'Describe what happened (at least a sentence).', 'err'); }
    const btn = form.querySelector('button[type=submit]');
    btn.disabled = true; btn.textContent = 'Sending…';
    try {
      const r = await post('/api/note', d);
      const j = await r.json().catch(() => ({}));
      if (r.status === 401) { await who(); throw new Error('Your sign-in expired; please sign in again.'); }
      if (!r.ok) throw new Error(j.error || 'Something went wrong; please try again.');
      form.reset(); syncKind();
      form.hidden = true;
      document.getElementById('report-link').href = j.url;
      document.getElementById('done-num').textContent = j.number ? '#' + j.number : '';
      document.getElementById('report-done').hidden = false;
      if (j.number) remember(j.number);
      mineLoaded = null; loadMine(true);
      confetti();
    } catch (err) { say(status, err.message, 'err'); }
    finally { btn.disabled = false; btn.textContent = 'Send report'; }
  });
  document.getElementById('report-again')?.addEventListener('click', () => {
    form.hidden = false; document.getElementById('report-done').hidden = true;
    say(status, "Posted publicly; don't paste private code or secrets.");
    form.actual.focus();
  });
  document.getElementById('report-track')?.addEventListener('click', () => {
    document.getElementById('report-again').click(); tab('mine');
  });

  // live wall and lag counts from /api/wall; the deployed copy stays if it fails
  const live = document.getElementById('live-wall');
  if (live) fetch('/api/wall').then(r => r.ok ? r.json() : null).then(data => {
    if (!data) return;
    if (data.wall.length) {
      document.getElementById('static-wall').hidden = true;
      live.innerHTML = '<ol class="lwall">' + data.wall.map((t, i) =>
        '<li><span class="rank">' + (i + 1) + '</span><span class="nm"><b>' + esc(t.name) + '</b>' +
        (t.company ? '<small>' + esc(t.company) + '</small>' : '') + '</span><span class="ct">' +
        t.reports + (t.reports === 1 ? ' report' : ' reports') + (t.bugs ? ' · ' + t.bugs + (t.bugs === 1 ? ' bug' : ' bugs') : '') +
        '</span><a href="' + esc(t.links[t.links.length - 1]) + '">View</a></li>').join('') + '</ol>';
    }
    const stages = Object.entries(data.stages).sort((a, b) => b[1] - a[1]);
    if (stages.length) {
      document.getElementById('static-lagging').hidden = true;
      const max = stages[0][1];
      document.getElementById('live-lagging').innerHTML = '<p class="note">' + data.reports + (data.reports === 1 ? ' report' : ' reports') + ' so far.</p><ul class="lbars">' +
        stages.map(([s, n]) => '<li><span>' + esc(s) + '</span><i style="--w:' + Math.round(100 * n / max) + '%"></i><b>' + n + '</b></li>').join('') + '</ul>';
    }
  }).catch(() => {});
}

// Agent tabs: one install line per agent (the installer's --agent skips its question)
(() => {
  const tabs = document.querySelectorAll('.agentpick [data-agent]');
  const line = document.getElementById('oneline');
  const then = document.getElementById('then-claude');
  const text = document.getElementById('then-text');
  if (!tabs.length || !line) return;
  const base = 'curl -LsSf https://bitroot-delta.vercel.app/install.sh | sh';
  const next = {codex: 'run <code>codex</code> in your project', cursor: 'open your project in Cursor',
                gemini: 'run <code>gemini</code> in your project', copilot: 'run <code>copilot</code> in your project',
                windsurf: 'open your project in Windsurf', opencode: 'run <code>opencode</code> in your project'};
  const claudeText = text ? text.innerHTML : '';
  tabs.forEach(tab => tab.addEventListener('click', () => {
    const agent = tab.dataset.agent;
    tabs.forEach(t => t.setAttribute('aria-selected', String(t === tab)));
    line.textContent = agent === 'claude' ? base : `${base} -s ${agent}`;
    if (then) then.hidden = agent !== 'claude';
    if (text) text.innerHTML = agent === 'claude' ? claudeText
      : `Then ${next[agent]}: BitRoot is connected. <a href="/setup#${agent}">Details</a>`;
  }));
})();
{
  // First impression (ADR 0095): the hero's live session, scroll reveals, counting
  // figures and the nav's shadow. html.motion turns the motion styles on; without JS
  // or with reduced motion, everything is simply shown.
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const nav = document.querySelector('nav');
  if (nav) {
    const shade = () => nav.classList.toggle('scrolled', scrollY > 8);
    addEventListener('scroll', shade, { passive: true }); shade();
  }
  if (false) { // no entrance motion (ADR 0100)
    document.documentElement.classList.add('motion');

    // the session window: type the request, brief it, write the code, hold, repeat
    const win = document.querySelector('.hwin');
    if (win) {
      const q = win.querySelector('.hq'), text = q.textContent;
      const lines = [...win.querySelectorAll('.hl')].filter(l => !l.classList.contains('you'));
      const you = win.querySelector('.you');
      let visible = false, wake = null;
      const ready = () => (visible && !document.hidden) ? Promise.resolve() : new Promise(r => { wake = r; });
      const check = () => { if (wake && visible && !document.hidden) { wake(); wake = null; } };
      const wait = async ms => { await new Promise(r => setTimeout(r, ms)); await ready(); };
      const beat = { hbrief: 500, hr: 360, ag: 650, hcode: 520, hok: 600 };
      const chip = win.querySelector('.hc-rules'), n = chip && chip.querySelector('.hc-n'), of = chip && chip.querySelector('.hc-of');
      const rules = (all, k) => {  // the rules card: all of them, then only the ones that apply
        if (!chip) return;
        n.textContent = all ? '48' : '2'; of.textContent = all ? ' rules' : ' of 48 apply';
        chip.style.setProperty('--fill', all ? '100%' : '4.2%');
        if (k) { chip.classList.add('bump'); setTimeout(() => chip.classList.remove('bump'), 350); }
      };
      win.classList.add('play');
      rules(true);
      // the window and its cards drift a little with the pointer, without tilting
      const hero = document.querySelector('.hero');
      if (hero && matchMedia('(pointer: fine)').matches) {
        hero.addEventListener('pointermove', e => {
          const r = hero.getBoundingClientRect();
          win.style.setProperty('--px', ((e.clientX - r.left) / r.width - 0.5).toFixed(3));
          win.style.setProperty('--py', ((e.clientY - r.top) / r.height - 0.5).toFixed(3));
        });
        hero.addEventListener('pointerleave', () => { win.style.setProperty('--px', 0); win.style.setProperty('--py', 0); });
      }
      (async () => {
        await wait(1100);  // let the entrance finish first
        for (;;) {
          await ready();
          win.classList.remove('fade', 'briefed');
          rules(true);
          [you, ...lines].forEach(l => l.classList.remove('on'));
          q.textContent = '';
          you.classList.add('on');
          await wait(350);
          q.classList.add('typing');
          for (let i = 1; i <= text.length; i++) { q.textContent = text.slice(0, i); await wait(32 + Math.random() * 30); }
          await wait(380);
          q.classList.remove('typing');
          for (const l of lines) {
            const kind = Object.keys(beat).find(k => l.classList.contains(k));
            await wait(beat[kind] || 400);
            l.classList.add('on');
            if (kind === 'hbrief') { win.classList.add('briefed'); rules(false, true); }
          }
          await wait(4600);
          win.classList.add('fade');
          await wait(600);
        }
      })();
      new IntersectionObserver(es => { visible = es[0].isIntersecting; check(); }).observe(win);
      document.addEventListener('visibilitychange', check);
    }

    // scroll reveals: each section's blocks, with grid items in turn
    const groups = '.learn>li,.nums>div,.steps>.step,.split>div,.eng>div,.road>div,.rules>div,.tsteps>li,.flowsteps>li,.agents-list>.agent,.faq>details';
    const marks = new Set();
    document.querySelectorAll('main .band .wrap>*, .stage>.wrap').forEach(el => {
      if (el.querySelector(groups) && el.matches('.learn,.nums,.steps,.split,.road,.rules')) return;  // its items reveal instead
      marks.add(el);
    });
    document.querySelectorAll(groups).forEach(el => {
      el.style.setProperty('--rd', (([...el.parentElement.children].indexOf(el)) * 0.09) + 's');
      marks.add(el);
    });
    const top = innerHeight;
    const seen = new IntersectionObserver(es => es.forEach(e => {
      if (!e.isIntersecting) return;
      e.target.classList.add('in');
      seen.unobserve(e.target);
      e.target.querySelectorAll?.('.nums b').forEach(count);
      if (e.target.matches('.nums>div')) e.target.querySelectorAll('b').forEach(count);
    }), { rootMargin: '0px 0px -8% 0px', threshold: 0.12 });
    const waiting = [];
    marks.forEach(el => {
      if (el.getBoundingClientRect().top < top * 0.92) return;  // already on screen: leave it be
      el.setAttribute('data-rv', '');
      seen.observe(el);
      waiting.push(el);
    });
    // a second way in, by position on scroll, so nothing can stay hidden if the observer is late
    let busy = false;
    const sweep = () => {
      busy = false;
      for (const el of waiting) if (!el.classList.contains('in') && el.getBoundingClientRect().top < innerHeight * 0.96) {
        el.classList.add('in');
        if (el.matches('.nums>div')) el.querySelectorAll('b').forEach(count);
      }
    };
    addEventListener('scroll', () => { if (!busy) { busy = true; setTimeout(sweep, 80); } }, { passive: true });
    addEventListener('resize', sweep);

    // headline figures count up the first time they are seen
    function count(b) {
      if (b.dataset.counted) return;
      b.dataset.counted = '1';
      const m = b.textContent.match(/^(\d+)(.*)$/s);
      if (!m) return;
      const end = +m[1], rest = m[2], from = Math.max(1, Math.round(end * 0.35)), t0 = performance.now(), dur = 1100;
      const tick = t => {
        const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3);
        b.textContent = Math.round(from + (end - from) * e) + rest;
        if (k < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }
  }
}
{
  // Every page (ADR 0095): sequences in the page-header visuals, the reading bar and the
  // table of contents that follows the reader.
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!calm && 'IntersectionObserver' in window) {
    document.querySelectorAll('[data-seq]').forEach(box => {
      const items = [...box.querySelectorAll('.sq')], gap = +box.dataset.seq || 800;
      let visible = false, timer = null, k = 0;
      box.setAttribute('data-seq-on', '');
      const tick = () => {
        if (!visible || document.hidden) { timer = null; return; }
        if (k < items.length) { items[k++].classList.add('on'); timer = setTimeout(tick, gap); }
        else { timer = setTimeout(() => { items.forEach(i => i.classList.remove('on')); k = 0; timer = setTimeout(tick, 500); }, 3200); }
      };
      const go = () => { if (!timer && visible && !document.hidden) timer = setTimeout(tick, k ? gap : 900); };
      new IntersectionObserver(es => { visible = es[0].isIntersecting; go(); }).observe(box);
      document.addEventListener('visibilitychange', go);
    });
  }
  const prose = document.querySelector('.prose');
  if (prose && document.querySelector('.toc')) {
    const bar = document.createElement('div');
    bar.className = 'readbar'; bar.setAttribute('aria-hidden', 'true');
    document.body.append(bar);
    const links = [...document.querySelectorAll('.toc a[href^="#"]')];
    const heads = links.map(a => document.getElementById(a.getAttribute('href').slice(1))).filter(Boolean);
    let ticking = false;
    const update = () => {
      ticking = false;
      const r = prose.getBoundingClientRect(), span = r.height - innerHeight * 0.6;
      bar.style.setProperty('--read', Math.min(1, Math.max(0, -r.top / Math.max(1, span))).toFixed(4));
      let cur = heads[0];
      for (const h of heads) if (h.getBoundingClientRect().top < innerHeight * 0.3) cur = h;
      links.forEach(a => a.classList.toggle('cur', cur && a.getAttribute('href') === '#' + cur.id));
    };
    addEventListener('scroll', () => { if (!ticking) { ticking = true; requestAnimationFrame(update); } }, { passive: true });
    update();
  }
}


{
  // Hero (ADR 0097): ask, pick the few rules that apply out of 48, start with those.
  // Each loop shows a different example task, so the idea is seen more than once.
  const f = document.querySelector('.hflow');
  if (f && document.documentElement.classList.contains('motion')) {
    const examples = [
      { ask: 'Add a shipping fee to the checkout total.', hits: [9, 30],
        rules: ['Charge in integer cents, never floats', 'Prices include VAT; never add tax at checkout'], read: 'app/checkout.py' },
      { ask: 'Count how many flashcards a student reviews each day.', hits: [21],
        rules: ['Day keys come from todayStr(), never toISOString()'], read: 'src/lib/streak.ts' },
      { ask: 'Add rate limiting to the login endpoint.', hits: [4, 26, 41],
        rules: ['Return 429 with a Retry-After header', 'Never log passwords or tokens', 'Auth routes live in app/auth/'], read: 'app/auth/routes.py' },
      { ask: 'Rename the email column on the users table.', hits: [14, 35],
        rules: ['Every schema change ships with a migration', 'Never edit a migration that has run'], read: 'db/migrations/' },
    ];
    const q = f.querySelector('.hf-q'), tiles = [...f.querySelectorAll('.hf-grid i')];
    const list = f.querySelector('.hf-out ul'), note = f.querySelector('.hf-note');
    let visible = false, wake = null, n = 0;
    const ready = () => (visible && !document.hidden) ? Promise.resolve() : new Promise(r => { wake = r; });
    const check = () => { if (wake && visible && !document.hidden) { wake(); wake = null; } };
    const wait = async ms => { await new Promise(r => setTimeout(r, ms)); await ready(); };
    const state = s => { f.classList.remove('s1', 's2', 's3', 's4'); f.classList.add(s); };
    const esc = t => t.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
    const load = ex => {
      tiles.forEach((t, k) => t.classList.toggle('hit', ex.hits.includes(k)));
      const k = ex.rules.length;
      note.innerHTML = `<b>${k} appl${k === 1 ? 'ies' : 'y'}</b> to this task · ${48 - k} left out`;
      list.innerHTML = ex.rules.map(r => `<li><b>rule</b>${esc(r)}</li>`).join('') + `<li class="rd"><b>read</b>${esc(ex.read)}</li>`;
      [...list.children].forEach((li, i) => li.style.transitionDelay = (i * 0.22) + 's');
    };
    f.classList.add('play');
    new IntersectionObserver(es => { visible = es[0].isIntersecting; check(); }).observe(f);
    document.addEventListener('visibilitychange', check);
    (async () => {
      await wait(900);
      for (;;) {
        const ex = examples[n++ % examples.length];
        state('s1'); load(ex);
        q.textContent = ''; q.classList.add('hq-typing');
        await wait(350);
        for (let i = 1; i <= ex.ask.length; i++) { q.textContent = ex.ask.slice(0, i); await wait(34); }
        q.classList.remove('hq-typing'); await wait(450);
        state('s2');
        for (let c = 0; c < 12; c++) {  // a sweep across the rules, column by column
          tiles.forEach((t, k) => t.classList.toggle('scan', k % 12 === c));
          await wait(100);
        }
        tiles.forEach(t => t.classList.remove('scan'));
        state('s3'); await wait(1500);
        state('s4'); await wait(4300);
      }
    })();
  }
}
{
  // phones read tables as cards: each cell is labelled with its column's heading (ADR 0096)
  document.querySelectorAll('.tablewrap:not(.stack)').forEach(w => {
    const t = w.querySelector('table'), heads = t && [...t.querySelectorAll('thead th')].map(th => th.textContent.trim());
    if (!heads || !heads.length) return;
    t.querySelectorAll('tbody tr').forEach(tr => [...tr.children].forEach((td, i) => { if (heads[i]) td.dataset.label = heads[i]; }));
    w.classList.add('cards');
  });
}

