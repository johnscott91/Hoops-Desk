{
// ------------------------------------------------------------------ state
const S = {news: null, articles: null, podcasts: null, analysis: null, teams: [], q: '', team: '', show: '', playing: null,
  todayScores: null, scores: null, scoreDate: '', standings: null, info: null, qrSvg: '', brief: null,
  gameList: null, games: {}};
const VIEWS = ['today', 'scores', 'standings', 'news', 'articles', 'podcasts', 'analysis'];
const $ = sel => document.querySelector(sel);
const view = $('#view');

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const ago = iso => {
  if (!iso) return '';
  const m = Math.round((Date.now() - new Date(iso)) / 60000);
  if (m < 1) return 'just now';
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} hr ago`;
  const d = Math.round(h / 24);
  if (d < 7) return `${d} day${d > 1 ? 's' : ''} ago`;
  return new Date(iso).toLocaleDateString(undefined, {month: 'short', day: 'numeric', year: d > 300 ? 'numeric' : undefined});
};
const teamName = abbr => (S.teams.find(t => t.abbr === abbr) || {}).name || abbr;

// ------------------------------------------------------------------ data
const getJSON = url => fetch(url).then(r => r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)));

function load(force) {
  const r = force ? '?refresh=1' : '';
  const btn = $('#refresh');
  btn.disabled = true;
  btn.textContent = 'Refreshing…';
  const jobs = [
    ['news', '/api/news' + r], ['articles', '/api/articles' + r],
    ['podcasts', '/api/podcasts' + r], ['analysis', '/api/analysis'], ['brief', '/api/brief' + r],
    ['gameList', '/api/games' + r]
  ].map(([key, url]) => getJSON(url)
    .then(d => { S[key] = d; })
    .catch(e => { S[key] = {items: [], errors: [{source: key, error: e.message}]}; })
    .finally(render));
  jobs.push(loadScores(force), loadStandings(force));
  Promise.allSettled(jobs).then(() => { btn.disabled = false; btn.textContent = 'Refresh'; render(); });
}

function loadScores(force) {
  const r = force ? '&refresh=1' : '';
  const today = getJSON('/api/scores?x=1' + r)
    .then(d => { S.todayScores = d; if (!S.scoreDate) S.scores = d; })
    .catch(e => { S.todayScores = {games: [], error: e.message}; if (!S.scoreDate) S.scores = S.todayScores; });
  const dated = S.scoreDate
    ? getJSON(`/api/scores?date=${S.scoreDate}${r}`).then(d => { S.scores = d; }).catch(e => { S.scores = {games: [], error: e.message, date: null}; })
    : Promise.resolve();
  return Promise.allSettled([today, dated]).then(render);
}

function loadStandings(force) {
  return getJSON('/api/standings' + (force ? '?refresh=1' : ''))
    .then(d => { S.standings = d; })
    .catch(e => { S.standings = {conferences: [], error: e.message}; })
    .finally(render);
}

// Phone address + QR code (only when the server was started with --lan)
getJSON('/api/info').then(info => {
  S.info = info;
  if (!info.phone_url || matchMedia('(pointer:coarse)').matches) return render();
  const sc = document.createElement('script');
  sc.src = 'https://cdnjs.cloudflare.com/ajax/libs/qrcode-generator/1.4.4/qrcode.min.js';
  sc.onload = () => {
    try { const qr = qrcode(0, 'M'); qr.addData(info.phone_url); qr.make(); S.qrSvg = qr.createSvgTag(4, 2); } catch (e) { S.qrSvg = ''; }
    render();
  };
  sc.onerror = render;
  document.head.appendChild(sc);
}).catch(() => {});

// Live games: refresh scores every 30 seconds while the page is visible
setInterval(() => {
  const v = route();
  const live = (S.todayScores && S.todayScores.live) || (S.scores && S.scores.live);
  if (live && (v === 'today' || v === 'scores') && document.visibilityState === 'visible') loadScores(false);
}, 30000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') loadScores(false); });

getJSON('/api/teams').then(t => {
  S.teams = t;
  $('#team').insertAdjacentHTML('beforeend', t.map(x => `<option value="${esc(x.abbr)}">${esc(x.name)}</option>`).join(''));
}).catch(() => {});

// ------------------------------------------------------------------ filtering
function filt(list, fields) {
  if (!list) return list;
  const q = S.q.trim().toLowerCase();
  return list.filter(i =>
    (!S.team || (i.teams || []).includes(S.team)) &&
    (!q || fields.some(f => String(i[f] || '').toLowerCase().includes(q))));
}
const items = key => filt(S[key] && S[key].items, ['title', 'summary', 'source', 'show', 'headline']);

// ------------------------------------------------------------------ pieces
const tags = list => (list && list.length) ? `<div class="tags">${list.slice(0, 4).map(a => `<button type="button" class="tag" data-team="${esc(a)}" title="Show only ${esc(teamName(a))}">${esc(a)}</button>`).join('')}</div>` : '';

const ext = url => `href="${esc(url)}" target="_blank" rel="noopener noreferrer"`;

function story(it, mode) {
  const img = it.image && mode !== 'compact'
    ? `<a class="thumb" ${ext(it.link)} tabindex="-1" aria-hidden="true"><img src="${esc(it.image)}" alt="" loading="lazy" referrerpolicy="no-referrer"></a>` : '';
  const cls = ['card', mode === 'lead' ? 'lead' : '', mode === 'compact' ? 'compact noimg' : '', img ? '' : 'noimg'].join(' ');
  return `<article class="${cls}">
    <div>
      <div class="meta"><span class="src">${esc(it.source)}</span><span>${esc(ago(it.published))}</span></div>
      <h3><a ${ext(it.link)}>${esc(it.title)}</a></h3>
      ${mode !== 'compact' && it.summary ? `<p>${esc(it.summary)}</p>` : ''}
      ${mode !== 'compact' ? tags(it.teams) : ''}
    </div>${img}</article>`;
}

function episode(e, full) {
  const on = S.playing === e.id;
  return `<div class="ep">
    ${e.image ? `<img class="art" src="${esc(e.image)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : '<div class="art"></div>'}
    <div>
      <div class="meta"><span class="src">${esc(e.show)}</span><span>${esc(ago(e.published))}</span>${e.duration ? `<span>${esc(e.duration)}</span>` : ''}</div>
      <h3>${esc(e.title)}</h3>
      ${full && e.summary ? `<p>${esc(e.summary)}</p>` : ''}
      <div class="ep-actions">
        <button type="button" class="play${on ? ' on' : ''}" data-ep="${esc(e.id)}">${on ? 'Pause' : 'Play'}</button>
        ${full && e.link ? `<a ${ext(e.link)}>Episode page</a>` : ''}
      </div>
    </div></div>`;
}

const report = r => `<a class="report" href="${esc(r.url)}" target="_blank" rel="noopener">
  <div class="meta"><span class="src">${esc(r.folder)}</span>${r.date ? `<span>${esc(new Date(r.date + 'T12:00').toLocaleDateString(undefined, {month: 'short', day: 'numeric', year: 'numeric'}))}</span>` : ''}</div>
  <h3>${esc(r.title)}</h3>${r.headline ? `<p>${esc(r.headline)}</p>` : ''}</a>`;

const skeleton = n => Array.from({length: n}, (_, i) => `<div class="skel ${i % 2 ? 'w6' : 'w8'}"></div>`).join('');

function problems(...keys) {
  const errs = keys.flatMap(k => (S[k] && S[k].errors) || []);
  return errs.length ? `<p class="note">Couldn't reach: ${errs.map(e => esc(e.source)).join(', ')}. Showing everything else.</p>` : '';
}

function emptyMsg(what) {
  const f = [S.q && `“${S.q}”`, S.team && teamName(S.team)].filter(Boolean).join(' and ');
  return `<p class="empty">No ${what}${f ? ' matching ' + esc(f) : ''} right now.</p>`;
}

const list = (arr, fn, what) => arr === undefined || arr === null ? skeleton(6) : (arr.length ? arr.map(fn).join('') : emptyMsg(what));

// ------------------------------------------------------------------ scores + standings pieces
const shiftDay = (iso, n) => { const d = new Date(iso + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const fmtDay = iso => new Date(iso + 'T12:00:00').toLocaleDateString(undefined, {weekday: 'long', month: 'long', day: 'numeric'});
const tipoff = g => new Date(g.start).toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'});
const status = g => g.state === 'in' ? `<span class="live">${esc(g.detail)}</span>` : esc(g.state === 'post' ? g.detail : tipoff(g));

function gameFilter(games) {
  if (!games) return games;
  const q = S.q.trim().toLowerCase();
  return games.filter(g => (!S.team || g.teams.includes(S.team)) &&
    (!q || `${g.away.full} ${g.home.full} ${g.away.abbr} ${g.home.abbr}`.toLowerCase().includes(q)));
}

const teamRow = (t, g) => {
  const cls = g.state === 'post' ? (t.winner ? ' win' : ' lose') : '';
  return `<div class="tm${cls}">${t.logo ? `<img src="${esc(t.logo)}" alt="" loading="lazy">` : '<span></span>'}
    <span class="nm">${esc(t.name)}</span><span class="rec">${esc(t.record)}</span><b class="sc">${esc(t.score ?? '')}</b></div>`;
};

const gameCard = g => `<article class="game state-${esc(g.state)}">
  <div class="gmeta"><span>${status(g)}</span><span class="tv">${esc(g.tv)}</span></div>
  ${teamRow(g.away, g)}${teamRow(g.home, g)}
  <div class="glinks">
    ${g.state === 'post' ? `<a class="glink an" href="#game-${esc(g.id)}">Game analysis</a>` : ''}
    ${g.link ? `<a class="glink" ${ext(g.link)}>${g.state === 'pre' ? 'Preview' : g.state === 'in' ? 'Live game page' : 'ESPN box score'}</a>` : ''}
  </div>
</article>`;

const chip = g => {
  const r = t => `<div class="r${g.state === 'post' && !t.winner ? ' lose' : ''}"><span>${esc(t.abbr)}</span><span>${esc(t.score ?? '')}</span></div>`;
  const href = g.state === 'post' ? `#game-${esc(g.id)}` : '#scores';
  return `<a class="chip state-${esc(g.state)}" href="${href}"><div class="s">${status(g)}</div>${r(g.away)}${r(g.home)}</a>`;
};

// ------------------------------------------------------------------ game analysis
function loadGame(id) {
  if (S.games[id] !== undefined) return;
  S.games[id] = null;
  getJSON('/api/game?id=' + encodeURIComponent(id))
    .then(d => { S.games[id] = d; })
    .catch(e => { S.games[id] = {error: e.message}; })
    .finally(render);
}

function gameListBlock() {
  const L = S.gameList;
  if (!L) return skeleton(4);
  let xs = L.items || [];
  const q = S.q.trim().toLowerCase();
  xs = xs.filter(g => (!S.team || g.tags.includes(S.team)) && (!q || `${g.headline} ${g.summary}`.toLowerCase().includes(q)));
  if (!xs.length) return (L.items || []).length ? emptyMsg('game analyses') : '<p class="empty">No finished games to analyze yet.</p>';
  const day = L.date ? new Date(L.date + 'T12:00:00').toLocaleDateString(undefined, {weekday: 'long', month: 'long', day: 'numeric'}) : '';
  return `<p class="note" style="margin:0 0 10px">${esc(day)}: every finished game, analyzed from its box score and play-by-play.</p>
    <div class="glist">${xs.map(g => `<a class="gitem" href="#game-${esc(g.id)}">
      <div class="gsc"><span class="${g.winner === 'away' ? 'w' : ''}">${esc(g.teams.away.abbr)} ${esc(g.teams.away.score)}</span><span class="${g.winner === 'home' ? 'w' : ''}">${esc(g.teams.home.abbr)} ${esc(g.teams.home.score)}</span></div>
      <div><h3>${esc(g.headline)}</h3><p>${esc(g.summary)}</p></div></a>`).join('')}</div>`;
}

const ul = xs => xs && xs.length ? `<ul class="gul">${xs.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
const better = (a, b, lowerWins) => (lowerWins ? a < b : a > b) ? ' class="hi"' : '';

function vGame(id) {
  loadGame(id);
  const g = S.games[id];
  const back = `<a class="back" href="#scores">← Scores</a>`;
  if (!g) return back + skeleton(10);
  if (g.error) return back + `<p class="empty">Couldn't load this game. Try Refresh.</p>`;
  if (!g.ready) return back + `<p class="empty">This game hasn't finished yet. The analysis appears when it goes final.</p>`;
  const A = g.teams.away, H = g.teams.home, W = g.teams[g.winner], L = g.teams[g.winner === 'home' ? 'away' : 'home'];
  const side = t => `<div class="gside${t.winner ? ' w' : ''}">${t.logo ? `<img src="${esc(t.logo)}" alt="">` : ''}
    <div><b>${esc(t.full || t.name)}</b><span>${esc(t.record)}</span></div><strong>${esc(t.score)}</strong></div>`;
  const nq = Math.max(A.quarters.length, H.quarters.length);
  const qh = Array.from({length: nq}, (_, i) => `<th>${i < 4 ? 'Q' + (i + 1) : (i === 4 ? 'OT' : (i - 3) + 'OT')}</th>`).join('');
  const qrow = t => `<tr><td class="tl">${esc(t.name)}</td>${t.quarters.map(v => `<td>${v}</td>`).join('')}<td><b>${t.score}</b></td></tr>`;
  const f = g.factors, s = g.team_stats;
  const ffRow = (label, k, lower, fmtv) => `<tr><td class="tl">${label}</td><td${better(f.away[k], f.home[k], lower)}>${fmtv(f.away[k])}</td><td${better(f.home[k], f.away[k], lower)}>${fmtv(f.home[k])}</td></tr>`;
  const p1 = v => (v * 100).toFixed(1) + '%';
  const stRow = (label, a, h, lower, fa = String(a), fh = String(h)) => `<tr><td class="tl">${label}</td><td${better(a, h, lower)}>${esc(fa)}</td><td${better(h, a, lower)}>${esc(fh)}</td></tr>`;
  const fg = t => `${t.fgm}-${t.fga}`, tp = t => `${t.tpm}-${t.tpa}`, ft = t => `${t.ftm}-${t.fta}`;
  const box = (t, rows) => `<h3>${esc(t.full || t.name)}</h3><div class="scroll"><table class="stand box">
    <thead><tr><th class="tl">Player</th><th>MIN</th><th>PTS</th><th>REB</th><th>AST</th><th>FG</th><th>3PT</th><th>FT</th><th>STL</th><th>BLK</th><th>TO</th><th>+/-</th></tr></thead>
    <tbody>${rows.map((p, i) => p.dnp
      ? `<tr class="dnp"><td class="tl">${esc(p.name)}</td><td colspan="11" class="tl">${esc(p.reason || 'Did not play')}</td></tr>`
      : `<tr${i === 4 ? ' class="cut-po"' : ''}><td class="tl">${esc(p.name)}${p.starter ? '' : ''}</td><td>${p.min}</td><td><b>${p.pts}</b></td><td>${p.reb}</td><td>${p.ast}</td><td>${p.fgm}-${p.fga}</td><td>${p.tpm}-${p.tpa}</td><td>${p.ftm}-${p.fta}</td><td>${p.stl}</td><td>${p.blk}</td><td>${p.tov}</td><td>${esc(p.pm)}</td></tr>`).join('')}</tbody></table></div>`;
  const when = g.start ? new Date(g.start).toLocaleDateString(undefined, {weekday: 'long', month: 'long', day: 'numeric', year: 'numeric'}) : '';
  return `${back}
  <section class="ghead">
    <div class="meta"><span class="src">Game analysis</span><span>${esc(when)}</span>${g.venue ? `<span>${esc(g.venue)}</span>` : ''}${g.attendance ? `<span>${Number(g.attendance).toLocaleString()} fans</span>` : ''}</div>
    <div class="gboard">${side(A)}<span class="gfinal">Final${g.overtimes ? (g.overtimes > 1 ? ' / ' + g.overtimes + 'OT' : ' / OT') : ''}</span>${side(H)}</div>
    <h1>${esc(g.headline)}</h1>
    <p class="deck">${esc(g.summary)}</p>
  </section>
  <div class="gcols">
    <div class="gmain">
      <section><h2>How it unfolded</h2>${ul(g.unfolding)}</section>
      <section><h2>Why the ${esc(W.name)} won</h2>${ul(g.why.map(x => x.text))}${g.counter ? `<p class="note">On the other hand: ${esc(g.counter)}</p>` : ''}</section>
      <section><h2>Standouts</h2><div class="stars">${g.standouts.map(p => `<div class="star"><b>${esc(p.name)}</b> <span class="src">${esc(p.team)}</span>
        <p>${esc(p.line)}</p>${p.feats.length ? `<div class="tags">${p.feats.map(x => `<span class="tag">${esc(x)}</span>`).join('')}</div>` : ''}</div>`).join('')}</div>${ul(g.cold)}</section>
      <section><h2>What it means</h2>${ul(g.context)}</section>
      ${g.links.length ? `<section><h2>Read more</h2><ul class="gul">${g.links.map(l => `<li><a ${ext(l.url)}>${esc(l.title)}</a> <span class="note">${esc(l.source)}</span></li>`).join('')}</ul></section>` : ''}
    </div>
    <aside class="gside-col">
      <section><h2>Lead tracker</h2><div class="fig flow" id="flow" data-id="${esc(g.id)}"><svg role="img" aria-label="Score margin through the game"></svg></div></section>
      <section><h2>By quarter</h2><div class="scroll"><table class="stand"><thead><tr><th class="tl">Team</th>${qh}<th>T</th></tr></thead><tbody>${qrow(A)}${qrow(H)}</tbody></table></div></section>
      <section><h2>Four factors</h2><div class="scroll"><table class="stand"><thead><tr><th class="tl"></th><th>${esc(A.abbr)}</th><th>${esc(H.abbr)}</th></tr></thead><tbody>
        ${ffRow('Effective FG%', 'efg', false, p1)}${ffRow('Turnover rate', 'tov_pct', true, p1)}${ffRow('Off. rebound rate', 'orb_pct', false, p1)}${ffRow('Free throw rate', 'ft_rate', false, v => v.toFixed(3).replace(/^0/, ''))}
        <tr><td class="tl">Possessions</td><td>${f.away.poss.toFixed(0)}</td><td>${f.home.poss.toFixed(0)}</td></tr></tbody></table></div></section>
      <section><h2>Team stats</h2><div class="scroll"><table class="stand"><thead><tr><th class="tl"></th><th>${esc(A.abbr)}</th><th>${esc(H.abbr)}</th></tr></thead><tbody>
        ${stRow('Field goals', s.away.fgm / (s.away.fga || 1), s.home.fgm / (s.home.fga || 1), false, fg(s.away), fg(s.home))}
        ${stRow('Threes', s.away.tpm, s.home.tpm, false, tp(s.away), tp(s.home))}
        ${stRow('Free throws', s.away.ftm, s.home.ftm, false, ft(s.away), ft(s.home))}
        ${stRow('Rebounds', s.away.reb, s.home.reb)}${stRow('Offensive rebounds', s.away.oreb, s.home.oreb)}
        ${stRow('Assists', s.away.ast, s.home.ast)}${stRow('Turnovers', s.away.tov, s.home.tov, true)}
        ${stRow('Steals', s.away.stl, s.home.stl)}${stRow('Blocks', s.away.blk, s.home.blk)}
        ${stRow('Points in paint', s.away.paint, s.home.paint)}${stRow('Fast-break points', s.away.fb, s.home.fb)}
        ${stRow('Bench points', g.bench.away, g.bench.home)}</tbody></table></div></section>
    </aside>
  </div>
  <section class="boxes"><h2>Box score</h2>${box(A, g.box.away)}${box(H, g.box.home)}</section>`;
}

let flowRO = null;
function drawFlow() {
  if (flowRO) { flowRO.disconnect(); flowRO = null; }
  const box = document.getElementById('flow');
  if (!box) return;
  const g = S.games[box.dataset.id];
  if (!g || !g.flow) return;
  const sv = box.querySelector('svg');
  const wHome = g.winner === 'home';
  const W_ = g.teams[g.winner].name, L_ = g.teams[wHome ? 'away' : 'home'].name;
  const pts = [[0, 0], ...g.flow.map(([t, a, h]) => [t, wHome ? h - a : a - h])];
  const draw = () => {
    const Wd = box.clientWidth, Hd = box.clientHeight, m = {l: 30, r: 8, t: 22, b: 24};
    const T = Math.max(2880, pts[pts.length - 1][0]);
    const ymax = Math.max(6, ...pts.map(p => Math.abs(p[1])));
    const X = t => m.l + t / T * (Wd - m.l - m.r), Y = v => m.t + (1 - (v + ymax) / (2 * ymax)) * (Hd - m.t - m.b);
    const d = `M${X(0)},${Y(0)}` + pts.slice(1).map(p => `H${X(p[0]).toFixed(1)}V${Y(p[1]).toFixed(1)}`).join('') + `H${X(T)}`;
    const area = d + `V${Y(0)}H${X(0)}Z`;
    const marks = [720, 1440, 2160, 2880];
    for (let t = 3180; t <= T; t += 300) marks.push(t);
    let s = `<defs><clipPath id="cw"><rect x="0" y="0" width="${Wd}" height="${Y(0)}"/></clipPath><clipPath id="cl"><rect x="0" y="${Y(0)}" width="${Wd}" height="${Hd}"/></clipPath></defs>`;
    s += `<path d="${area}" fill="var(--acc)" fill-opacity=".28" clip-path="url(#cw)"/><path d="${area}" fill="var(--ink2)" fill-opacity=".22" clip-path="url(#cl)"/>`;
    marks.forEach((t, i) => {
      if (t < T) s += `<line x1="${X(t)}" x2="${X(t)}" y1="${m.t}" y2="${Hd - m.b}" stroke="var(--rule)"/>`;
      const start = i === 0 ? 0 : marks[i - 1];
      s += `<text x="${X((start + Math.min(t, T)) / 2)}" y="${Hd - 6}" text-anchor="middle">${i < 4 ? 'Q' + (i + 1) : 'OT'}</text>`;
    });
    s += `<line x1="${m.l}" x2="${Wd - m.r}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--ink2)"/>`;
    s += `<path d="${d}" fill="none" stroke="var(--ink)" stroke-width="1.6"/>`;
    s += `<text x="${m.l}" y="14">${esc(W_)} ahead</text><text x="${m.l}" y="${Hd - m.b - 6}" style="opacity:.8">${esc(L_)} ahead</text>`;
    s += `<text x="${m.l - 4}" y="${Y(ymax) + 4}" text-anchor="end">+${ymax}</text><text x="${m.l - 4}" y="${Y(-ymax) + 4}" text-anchor="end">+${ymax}</text>`;
    sv.innerHTML = s;
  };
  flowRO = new ResizeObserver(draw);
  flowRO.observe(box);
}

function phonePanel() {
  if (!S.info) return '';
  const body = S.info.phone_url
    ? `<p>${S.info.hosted ? 'Scan with your phone’s camera to open Hoops Desk anywhere.' : 'Scan with your phone’s camera while it’s on the same Wi-Fi as this PC.'}</p>${S.qrSvg ? `<div class="qr">${S.qrSvg}</div>` : ''}
       <p>Or type <code>${esc(S.info.phone_url)}</code></p><p>Then choose <b>Add to Home Screen</b> to install it like an app.</p>`
    : `<p>Start the app with <b>Start Hoops Desk.bat</b> to open it on your phone. A code to scan will appear here.</p>`;
  return `<section class="sec phone-sec"><h2>On your phone</h2><div class="phone">${body}</div></section>`;
}

// ------------------------------------------------------------------ views
function vScores() {
  const s = S.scores;
  const nav = `<div class="datenav">
    <button type="button" data-day="-1" aria-label="Previous day"${s && s.date ? '' : ' disabled'}>‹</button>
    <span class="day">${s && s.date ? esc(fmtDay(s.date)) : 'Loading…'}</span>
    <button type="button" data-day="1" aria-label="Next day"${s && s.date ? '' : ' disabled'}>›</button>
    ${S.scoreDate ? '<button type="button" data-day="0">Today</button>' : ''}</div>`;
  const games = gameFilter(s && s.games);
  let body;
  if (!s) body = skeleton(6);
  else if (s.error) body = `<p class="empty">Couldn't load scores right now. Try Refresh.</p>`;
  else if (!games.length) body = s.games.length ? emptyMsg('games') : '<p class="empty">No games on this day.</p>';
  else body = `<div class="games">${games.map(gameCard).join('')}</div>`;
  const note = s && s.live ? '<p class="note">Live scores update every 30 seconds.</p>' : '';
  return `<div class="page-head"><h1>Scores</h1><span class="count">${s && s.games ? s.games.length + ' games' : ''}</span></div>${nav}${body}${note}`;
}

function vStandings() {
  const st = S.standings;
  const head = '<div class="page-head"><h1>Standings</h1></div>';
  if (!st) return head + skeleton(10);
  if (st.error || !st.conferences.length) return head + `<p class="empty">Couldn't load standings right now. Try Refresh.</p>`;
  const tbl = c => `<section><h2>${esc(c.name)}</h2><div class="scroll"><table class="stand">
    <thead><tr><th class="tl">#</th><th class="tl">Team</th><th>W</th><th>L</th><th>Pct</th><th>GB</th><th class="wide">Home</th><th class="wide">Road</th><th>L10</th><th>Strk</th></tr></thead>
    <tbody>${c.teams.map(t => `<tr class="${t.seed === 6 ? 'cut-po' : ''}${t.seed === 10 ? ' cut-pi' : ''}${S.team === t.abbr ? ' me' : ''}">
      <td class="tl seed">${t.seed}</td>
      <td class="tl">${t.logo ? `<img src="${esc(t.logo)}" alt="" loading="lazy">` : ''}${esc(t.short)}</td>
      <td>${t.w}</td><td>${t.l}</td><td>${esc(t.pct)}</td><td>${esc(t.gb)}</td>
      <td class="wide">${esc(t.home)}</td><td class="wide">${esc(t.road)}</td><td>${esc(t.l10)}</td>
      <td class="${String(t.streak).startsWith('W') ? 'up' : 'down'}">${esc(t.streak)}</td></tr>`).join('')}</tbody></table></div></section>`;
  return head + `<p class="legend"><span><i></i>Top 6 make the playoffs</span><span><i class="pi"></i>7–10 go to the play-in</span></p>
    <div class="confs">${st.conferences.map(tbl).join('')}</div>`;
}

function vToday() {
  const n = items('news'), a = items('articles'), p = items('podcasts'), r = items('analysis');
  let main;
  if (!n) main = skeleton(8);
  else if (!n.length) main = emptyMsg('headlines');
  else {
    const leadIdx = Math.max(0, n.slice(0, 6).findIndex(i => i.image));
    const lead = n[leadIdx], rest = n.filter((_, i) => i !== leadIdx).slice(0, 12);
    main = story(lead, 'lead') + rest.map(i => story(i)).join('') + `<p class="more"><a href="#news">All news →</a></p>`;
  }
  const ts = gameFilter(S.todayScores && S.todayScores.games);
  const strip = ts && ts.length ? `<div class="strip" aria-label="Today's scores">${ts.map(chip).join('')}</div>` : '';
  return `${strip}<div class="today">
    <section><h2>Latest</h2>${main}${problems('news')}</section>
    <aside class="side">
      ${briefTeaser()}
      <section class="sec"><h2>New episodes</h2>${list(p && p.slice(0, 5), e => episode(e, false), 'episodes')}<p class="more"><a href="#podcasts">All podcasts →</a></p></section>
      <section class="sec"><h2>Long reads</h2>${list(a && a.slice(0, 6), i => story(i, 'compact'), 'articles')}<p class="more"><a href="#articles">All articles →</a></p></section>
      <section class="sec"><h2>Our analysis</h2>${list(r && r.slice(0, 3), report, 'analysis')}</section>
      ${phonePanel()}
    </aside></div>`;
}

function head(title, arr, noun) {
  const n = arr ? `${arr.length} ${noun}${arr.length === 1 ? '' : 's'}` : '';
  return `<div class="page-head"><h1>${title}</h1><span class="count">${n}</span></div>`;
}

function vNews(key, title, noun) {
  const arr = items(key);
  const srcs = S[key] && S[key].sources ? `<p class="note">From ${S[key].sources.map(esc).join(', ')}.</p>` : '';
  return head(title, arr, noun) + list(arr, i => story(i), noun + 's') + problems(key) + srcs;
}

function vPodcasts() {
  let arr = items('podcasts');
  const shows = (S.podcasts && S.podcasts.shows) || [];
  if (arr && S.show) arr = arr.filter(e => e.show === S.show);
  const chips = `<div class="shows" role="group" aria-label="Show">${['', ...shows].map(s =>
    `<button type="button" data-show="${esc(s)}" aria-pressed="${S.show === s}">${s ? esc(s) : 'All shows'}</button>`).join('')}</div>`;
  return head('Podcasts', arr, 'episode') + chips + list(arr, e => episode(e, true), 'episodes') + problems('podcasts');
}

// ------------------------------------------------------------------ daily brief
function briefFindings() {
  const b = S.brief;
  if (!b || !b.findings) return null;
  const q = S.q.trim().toLowerCase();
  return b.findings.filter(f => (!S.team || f.teams.includes(S.team)) &&
    (!q || `${f.title} ${f.text}`.toLowerCase().includes(q)));
}

const findingLi = f => `<li><b>${esc(f.title)}</b><p>${esc(f.text)}</p>${tags(f.teams)}</li>`;

function briefTeaser() {
  const f = briefFindings();
  if (!f) return '';
  return `<section class="sec"><h2>Today's brief</h2>
    ${f.length ? `<ol class="topf small">${f.slice(0, 3).map(x => `<li><b>${esc(x.title)}</b><p>${esc(x.text)}</p></li>`).join('')}</ol>` : emptyMsg('findings')}
    <p class="more"><a href="#analysis">Full brief →</a></p></section>`;
}

function vBrief() {
  const b = S.brief;
  if (!b) return `<section class="brief">${skeleton(6)}</section>`;
  if (b.error || !b.findings) return `<section class="brief"><p class="empty">The daily brief isn't available right now. Try Refresh.</p></section>`;
  const f = briefFindings();
  const top = f.slice(0, 5), rest = f.slice(5);
  const groups = {};
  rest.forEach(x => (groups[x.section] = groups[x.section] || []).push(x));
  const resDay = b.results_date ? new Date(b.results_date + 'T12:00:00').toLocaleDateString(undefined, {weekday: 'long', month: 'short', day: 'numeric'}) : '';
  const results = (b.results || []).filter(r => !S.team || r.winner === S.team || r.loser === S.team);
  const week = b.week || [];
  const weekRows = week.length > 8 ? [...week.slice(0, 5), null, ...week.slice(-3)] : week;
  return `<section class="brief">
    <div class="meta"><span class="src">Daily Brief</span><span>Written automatically from scores and standings, updated ${esc(ago(b.updated))}</span></div>
    <h2 class="bh">${esc(top[0] ? top[0].title : 'Nothing on this filter today')}</h2>
    ${top[0] ? `<p class="bdeck">${esc(top[0].text)}</p>${tags(top[0].teams)}` : ''}
    ${top.length > 1 ? `<ol class="topf lead-list">${top.slice(1).map(findingLi).join('')}</ol>` : ''}
    ${Object.keys(groups).length ? `<div class="bsecs">${Object.entries(groups).map(([sec, xs]) =>
      `<div class="bsec"><h3>${esc(sec)}</h3><ul class="topf small">${xs.map(findingLi).join('')}</ul></div>`).join('')}</div>` : ''}
    <div class="bsecs">
      <div class="bsec"><h3>Results${resDay ? ', ' + esc(resDay) : ''}</h3>${results.length ? `<table class="stand"><tbody>${results.map(r =>
        `<tr><td class="tl"><b>${esc(r.w_name)}</b> over ${esc(r.l_name)}</td><td>${esc(r.score)}${r.ot ? ' OT' : ''}</td></tr>`).join('')}</tbody></table>` : emptyMsg('results')}</div>
      <div class="bsec"><h3>Last 7 days</h3>${weekRows.length ? `<table class="stand"><thead><tr><th class="tl">Team</th><th>W-L</th><th>Margin</th></tr></thead><tbody>${weekRows.map(r => r === null
        ? '<tr><td class="tl" colspan="3">…</td></tr>'
        : `<tr${S.team === r.abbr ? ' class="me"' : ''}><td class="tl">${esc(r.name)}</td><td>${r.w}-${r.l}</td><td class="${r.margin >= 0 ? 'up' : 'down'}">${r.margin > 0 ? '+' : ''}${r.margin}</td></tr>`).join('')}</tbody></table>` : emptyMsg('games')}</div>
    </div>
  </section>`;
}

function vAnalysis() {
  const arr = items('analysis');
  return `<div class="page-head"><h1>Analysis</h1></div>${vBrief()}
    <h2 class="reports-h">Game analysis</h2>${gameListBlock()}
    <h2 class="reports-h">Reports</h2>` +
    (arr === null || arr === undefined ? skeleton(3) : arr.length ? `<div class="reports">${arr.map(report).join('')}</div>` : emptyMsg('reports')) +
    `<p class="note">In-depth reports saved in the NBA folder's Analysis folder show up here automatically, including the morning report Claude writes.</p>`;
}

// ------------------------------------------------------------------ render + routing
const route = () => {
  const h = location.hash.slice(1);
  if (/^game-\d+$/.test(h)) return h;
  return VIEWS.includes(h) ? h : 'today';
};

function render() {
  const v = route();
  const tab = v.startsWith('game-') ? 'scores' : v;
  document.querySelectorAll('#tabs a').forEach(a => {
    if (a.getAttribute('href') === '#' + tab) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  view.innerHTML = v.startsWith('game-') ? vGame(v.slice(5))
    : v === 'scores' ? vScores()
    : v === 'standings' ? vStandings()
    : v === 'news' ? vNews('news', 'News', 'story')
    : v === 'articles' ? vNews('articles', 'Articles', 'article')
    : v === 'podcasts' ? vPodcasts()
    : v === 'analysis' ? vAnalysis()
    : vToday();
  const up = S.news && S.news.updated;
  $('#updated').textContent = up ? `Updated ${ago(up)}` : '';
  drawFlow();
}

window.addEventListener('hashchange', () => { render(); window.scrollTo(0, 0); });

// ------------------------------------------------------------------ events
let qTimer;
$('#q').addEventListener('input', e => { clearTimeout(qTimer); qTimer = setTimeout(() => { S.q = e.target.value; render(); }, 150); });
$('#team').addEventListener('change', e => { S.team = e.target.value; render(); });
$('#refresh').addEventListener('click', () => load(true));

const audio = $('#audio'), player = $('#player');
function play(id) {
  const e = ((S.podcasts && S.podcasts.items) || []).find(x => x.id === id);
  if (!e) return;
  if (S.playing === id) {
    if (audio.paused) audio.play().catch(() => {}); else audio.pause();
    return;
  }
  S.playing = id;
  audio.src = e.audio;
  $('#p-title').textContent = e.title;
  $('#p-show').textContent = e.show + (e.duration ? ' · ' + e.duration : '');
  const art = $('#p-art');
  if (e.image) { art.src = e.image; art.hidden = false; } else art.hidden = true;
  player.hidden = false;
  audio.play().catch(() => {});
  render();
}
// A paused episode is remembered as 'paused:<id>' so its button shows Play again.
audio.addEventListener('pause', () => { if (S.playing && !S.playing.startsWith('paused:')) { S.playing = 'paused:' + S.playing; render(); } });
audio.addEventListener('play', () => { if (S.playing && S.playing.startsWith('paused:')) { S.playing = S.playing.slice(7); render(); } });
$('#p-close').addEventListener('click', () => { audio.pause(); audio.removeAttribute('src'); audio.load(); S.playing = null; player.hidden = true; render(); });

view.addEventListener('click', ev => {
  const t = ev.target.closest('[data-team],[data-ep],[data-show],[data-day]');
  if (!t) return;
  if (t.dataset.day !== undefined) {
    const n = Number(t.dataset.day);
    S.scoreDate = n === 0 || !S.scores || !S.scores.date ? '' : shiftDay(S.scores.date, n).replaceAll('-', '');
    S.scores = S.scoreDate ? null : S.todayScores;
    render();
    if (S.scoreDate) loadScores(false);
  }
  else if (t.dataset.team !== undefined) { S.team = t.dataset.team; $('#team').value = S.team; render(); }
  else if (t.dataset.ep !== undefined) {
    const id = t.dataset.ep;
    if (S.playing === 'paused:' + id) { audio.play().catch(() => {}); return; }
    play(id);
  }
  else if (t.dataset.show !== undefined) { S.show = t.dataset.show; render(); }
});

// broken images: drop the thumbnail instead of showing a broken icon
document.addEventListener('error', ev => {
  const img = ev.target;
  if (img.tagName !== 'IMG' || img.id === 'p-art') return;
  const box = img.closest('.thumb');
  if (box) { box.closest('.card')?.classList.add('noimg'); box.remove(); } else img.style.visibility = 'hidden';
}, true);

setInterval(() => { $('#updated').textContent = S.news && S.news.updated ? `Updated ${ago(S.news.updated)}` : ''; }, 60000);

render();
load(false);
}
