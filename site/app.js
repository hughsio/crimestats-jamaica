// Loads the CSV files the scraper writes and draws the interactive page. Zero external dependencies.
const SVG_NS = 'http://www.w3.org/2000/svg';
const S = {
  crime: 'total',
  div: 'All divisions',
  mode: 'pct',
  sort: 'now',
  range: 1962,
  cmp: ['St. James', 'St. Catherine North', ''],
};
S.names = {
  total: 'All serious crimes',
  murder: 'Murder',
  shooting: 'Shooting',
  injured: 'People injured',
  rape: 'Rape',
  robbery: 'Robbery',
  breakin: 'Break-in',
};
S.plural = {
  total: 'serious crimes',
  murder: 'murders',
  shooting: 'shootings',
  rape: 'rapes',
  robbery: 'robberies',
  breakin: 'break-ins',
};
S.fmt = n => new Intl.NumberFormat('en-US').format(n);
S.sign = (v, p) => v === null ? 'n/a' : (v > 0 ? '+' : v < 0 ? '−' : '') + (p ? Math.abs(v).toFixed(1) + '%' : S.fmt(Math.abs(v)));
S.cls = v => v < 0 ? 'jc-good' : v > 0 ? 'jc-bad' : '';
S.col = v => v < 0 ? 'var(--ok)' : v > 0 ? 'var(--bad)' : 'var(--text-secondary)';
// Must match slug() in build.py.
const slug = d => d.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

// Exact integer half-away-from-zero rounding to one decimal, matching build.py's percent().
function pctRound(delta, base) {
  if (!base) return delta ? null : 0;
  if (!delta) return 0;
  const mag = Math.floor((2000 * Math.abs(delta) + base) / (2 * base)) / 10;
  return delta > 0 ? mag : -mag;
}

// ---- Tiny vanilla helpers replacing D3
const sum = (arr, fn) => arr.reduce((acc, item) => acc + fn(item), 0);
const max = (arr, fn) => arr.reduce((m, item) => { const v = fn(item); return v > m ? v : m; }, -Infinity);
const asc = (a, b) => a < b ? -1 : a > b ? 1 : 0;
const least = (arr, fn) => arr.reduce((best, cur) => fn(cur) < fn(best) ? cur : best, arr[0]);
const greatest = (arr, fn) => arr.reduce((best, cur) => fn(cur) > fn(best) ? cur : best, arr[0]);

function svgEl(tag, attrs = {}, parent = null, text = null) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== null && v !== undefined) el.setAttribute(k, String(v));
  }
  if (text !== null) el.textContent = text;
  if (parent) parent.append(el);
  return el;
}

function niceStep(span, count) {
  const raw = Math.abs(span) / Math.max(1, count);
  if (!raw || !Number.isFinite(raw)) return 1;
  const power = Math.floor(Math.log10(raw));
  const err = raw / Math.pow(10, power);
  const mult = err >= Math.sqrt(50) ? 10 : err >= Math.sqrt(10) ? 5 : err >= Math.sqrt(2) ? 2 : 1;
  return mult * Math.pow(10, power);
}

function linearScale(domain, range, niceCount = 0) {
  let [d0, d1] = domain;
  if (d0 === d1) d1 = d0 + 1;
  if (niceCount > 0) {
    const step = niceStep(d1 - d0, niceCount);
    d0 = Math.floor(d0 / step) * step;
    d1 = Math.ceil(d1 / step) * step;
  }
  const [r0, r1] = range;
  const fn = v => r0 + ((v - d0) / (d1 - d0)) * (r1 - r0);
  fn.invert = px => d0 + ((px - r0) / (r1 - r0)) * (d1 - d0);
  fn.ticks = (count = 5) => {
    const step = niceStep(d1 - d0, count);
    const start = Math.ceil(d0 / step) * step;
    const out = [];
    for (let v = start; v <= d1 + step * 1e-9; v += step) {
      out.push(Number(v.toFixed(10)));
    }
    return out;
  };
  return fn;
}

function parseCsv(text) {
  const rows = [];
  let row = [], cell = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (ch === '"') quoted = false;
      else cell += ch;
    } else if (ch === '"') {
      quoted = true;
    } else if (ch === ',') {
      row.push(cell); cell = '';
    } else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      row.push(cell); cell = '';
      if (row.length > 1 || row[0] !== '') rows.push(row);
      row = [];
    } else {
      cell += ch;
    }
  }
  if (cell !== '' || row.length > 0) {
    row.push(cell);
    rows.push(row);
  }
  const header = rows.shift() || [];
  return rows.map(r => Object.fromEntries(header.map((h, i) => [h, r[i] ?? ''])));
}

async function fetchJson(url) {
  const res = await fetch(url, {cache: 'no-cache'});
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return res.json();
}

async function fetchCsv(url) {
  const res = await fetch(url, {cache: 'no-cache'});
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return parseCsv(await res.text());
}

const pointerPos = (e, target) => {
  const r = target.getBoundingClientRect();
  return [e.clientX - r.left, e.clientY - r.top];
};

const date = (iso, year) => new Intl.DateTimeFormat('en-US', {
  timeZone: 'UTC',
  month: 'long',
  day: 'numeric',
  ...(year ? {year: 'numeric'} : {}),
}).format(new Date(iso + 'T00:00:00Z'));

// Each data-draw="name" element is filled by the function registered under that name.
const drawings = {};
const define = (name, fn) => { drawings[name] = fn; };
const draw = name => document.querySelectorAll(`[data-draw="${name}"]`).forEach(drawings[name]);

let meta, divisions, murders, population, long, direction, record;
S.get = (d, c) => long.find(r => r.division === d && r.crime === c);
S.tip = el => {
  const t = document.createElement('div'); t.className = 'jc-tip'; t.hidden = true; el.append(t);
  return {
    show(x, y, s) {
      t.textContent = s; t.hidden = false;
      const w = t.offsetWidth, h = t.offsetHeight;
      t.style.left = Math.max(0, Math.min(el.clientWidth - w, x - w / 2)) + 'px';
      t.style.top = (y - h - 12 < 0 ? y + 16 : y - h - 12) + 'px';
    },
    hide() { t.hidden = true; },
  };
};

function syncUrl() {
  try {
    const params = new URLSearchParams(location.search);
    if (S.crime && S.crime !== 'total') params.set('crime', S.crime);
    else params.delete('crime');
    if (S.div && S.div !== 'All divisions') params.set('division', slug(S.div));
    else params.delete('division');
    const qs = params.toString();
    history.replaceState(null, '', qs ? `${location.pathname}?${qs}${location.hash}` : `${location.pathname}${location.hash}`);
  } catch { /* ignore history restrictions */ }
}

function readUrlState() {
  try {
    const params = new URLSearchParams(location.search);
    const crime = params.get('crime');
    if (crime && crime in S.plural) S.crime = crime;
    const divSlug = params.get('division');
    if (divSlug) {
      const hit = divisions.find(r => slug(r.division) === divSlug);
      if (hit) S.div = hit.division;
    }
  } catch { /* ignore malformed URL params */ }
}

S.pick = (d, updateUrl = true) => {
  S.div = d;
  document.querySelectorAll('[data-prof]').forEach(p => { p.hidden = (p.dataset.prof === 'all') !== (d === 'All divisions'); });
  ['divsel', 'divlink', 'pcell', 'profile', 'dumbbell', 'heat'].forEach(draw);
  if (updateUrl) syncUrl();
};

// Change, share of the island and rank, for every division and crime. Percent change is null when last year had none.
function compare(rows) {
  const out = [];
  for (const crime of Object.keys(S.names)) {
    const list = rows.map(r => ({division: r.division, prev: +r[crime + '_prev'], curr: +r[crime + '_curr']}));
    const all = {division: 'All divisions', prev: sum(list, r => r.prev), curr: sum(list, r => r.curr)};
    for (const r of [all, ...list]) {
      const change = r.curr - r.prev;
      out.push({
        ...r,
        crime,
        change,
        pct: pctRound(change, r.prev),
        share: all.curr ? 100 * r.curr / all.curr : 0,
        rank: r === all ? null : 1 + list.filter(o => o.curr > r.curr).length,
      });
    }
  }
  return out;
}

const staleDays = () => Math.round((new Date(meta.checked + 'T00:00:00Z') - new Date(meta.period_end + 'T00:00:00Z')) / 86400000);

define('prev', el => { el.textContent = meta.prev_year; });
define('curr', el => { el.textContent = meta.curr_year; });
define('period', el => { el.textContent = `${date(meta.period_start)} to ${date(meta.period_end, true)}`; });
define('end', el => { el.textContent = date(meta.period_end); });
define('checked', el => { el.textContent = date(meta.checked, true); });
define('count', el => { el.textContent = divisions.length; });
define('conflictbox', el => { el.hidden = !meta.murder_conflict; });
define('conflict', el => {
  const c = meta.murder_conflict;
  if (c) el.textContent = `The police page gives two figures for murders in ${c.year}: ${S.fmt(c.table)} in its table and ${S.fmt(c.chart)} in its chart. This page uses the table.`;
});
define('stalebox', el => { el.hidden = staleDays() <= 14; });
define('stale', el => {
  const days = staleDays();
  if (days > 14) {
    el.textContent = `The latest report from the police page ends ${date(meta.period_end, true)} (${days} days before our last check on ${date(meta.checked, true)}). We will update as soon as the JCF publishes newer figures.`;
  }
});

define('cell', el => {
  const r = S.get('All divisions', el.dataset.c), f = el.dataset.f;
  if (f === 'dir') {
    if (r.change === 0) { el.textContent = 'unchanged'; return; }
    const word = r.change < 0 ? 'down' : 'up';
    if (r.pct === null) { el.textContent = word; return; }
    const n = document.createElement('span'); n.textContent = Math.abs(r.pct).toFixed(1) + '%';
    el.replaceChildren(`${word} `, n);
  } else {
    el.textContent = S.fmt(r[f]);
  }
});
define('kpi', el => {
  const c = el.closest('[data-crime]').dataset.crime;
  el.textContent = S.fmt(S.get('All divisions', c).curr);
});
define('kchg', el => {
  const c = el.closest('[data-crime]').dataset.crime, r = S.get('All divisions', c);
  const a = document.createElement('span'); a.textContent = S.sign(r.pct, 1); a.className = S.cls(r.pct);
  const b = document.createElement('span'); b.textContent = S.fmt(r.prev);
  el.replaceChildren(a, ' from ', b);
});
define('crimename', el => { el.textContent = S.names[S.crime]; });
define('sum', el => {
  const f = el.dataset.f; el.textContent = direction.find(r => r.crime === S.crime)[f];
});
define('hist', el => {
  const f = el.dataset.f, v = record[f];
  el.textContent = /peak$|last$/.test(f) ? S.fmt(v) : v;
});
define('divsel', el => {
  if (!el.dataset.ready) {
    el.replaceChildren(...['All divisions', ...divisions.map(r => r.division)].map(d => new Option(d, d)));
    el.onchange = () => S.pick(el.value);
    el.dataset.ready = '1';
  }
  el.value = S.div;
});
define('divlink', el => {
  el.hidden = S.div === 'All divisions';
  if (!el.hidden) { el.href = `divisions/${slug(S.div)}/`; el.textContent = `See the full ${S.div} page`; }
});
define('pcell', el => {
  const f = el.dataset.f, r = S.get(S.div, 'total');
  if (r[f] === null) return;
  el.textContent = f === 'share' ? r[f].toFixed(1) : r[f];
});

define('dumbbell', el => {
  const rows = long.filter(r => r.crime === S.crime && r.division !== 'All divisions');
  rows.sort({
    now: (a, b) => b.curr - a.curr,
    up: (a, b) => b.change - a.change,
    down: (a, b) => a.change - b.change,
    name: (a, b) => asc(a.division, b.division),
  }[S.sort]);
  el.replaceChildren();
  const W = el.clientWidth || 320, rh = 30, top = 22, H = top + rh * rows.length;
  const svg = svgEl('svg', {
    width: W,
    height: H,
    role: 'group',
    'aria-label': `${S.names[S.crime]} in each police division, ${meta.prev_year} and ${meta.curr_year}`,
  }, el);
  const bgGroup = svgEl('g', {}, svg);
  const namesGroup = svgEl('g', {}, svg);
  const labels = rows.map((d, i) => {
    const t = svgEl('text', {class: 's', y: top + rh * (i + 0.5), dy: '.35em'}, namesGroup, d.division);
    t.style.fontWeight = d.division === S.div ? '600' : '400';
    return t;
  });
  const L = max(labels, n => n.getComputedTextLength()) + 14;
  const changeLabels = rows.map(d => S.sign(d.change) || '0');
  const R = Math.max(54, max(changeLabels, s => s.length * 8) + 12);
  const x = linearScale([0, max(rows, r => Math.max(r.prev, r.curr))], [L, Math.max(L + 40, W - R - 10)], 4);
  const ticks = x.ticks(W < 460 ? 3 : 5).filter(Number.isInteger);
  const activeIdx = rows.findIndex(r => r.division === S.div);
  if (activeIdx >= 0) {
    const hl = svgEl('rect', {x: -6, width: W + 12, y: top + rh * activeIdx, height: rh, rx: 4}, bgGroup);
    hl.style.fill = 'var(--line)';
    hl.style.opacity = '0.6';
  }
  ticks.forEach(t => {
    const gl = svgEl('line', {x1: x(t), x2: x(t), y1: top - 4, y2: H}, bgGroup);
    gl.style.stroke = 'var(--chart-grid)';
  });
  const axisGroup = svgEl('g', {}, svg);
  ticks.forEach(t => svgEl('text', {x: x(t), y: 10, 'text-anchor': 'middle'}, axisGroup, S.fmt(t)));
  svgEl('text', {x: W, y: 10, 'text-anchor': 'end'}, svg, 'Change');

  const rowsGroup = svgEl('g', {}, svg);
  const tip = S.tip(el);
  rows.forEach((d, i) => {
    const g = svgEl('g', {
      transform: `translate(0,${top + rh * (i + 0.5)})`,
      role: 'button',
      tabindex: '0',
      'aria-pressed': String(d.division === S.div),
      'aria-label': `${d.division}: ${S.fmt(d.prev)} in ${meta.prev_year}, ${S.fmt(d.curr)} in ${meta.curr_year}, change ${S.sign(d.change) || '0'}`,
    }, rowsGroup);
    g.style.cursor = 'pointer';
    const ln = svgEl('line', {x1: x(d.prev), x2: x(d.curr)}, g);
    ln.style.stroke = S.col(d.change);
    ln.style.strokeWidth = '3';
    ln.style.opacity = '0.45';
    const cPrev = svgEl('circle', {cx: x(d.prev), r: 5}, g);
    cPrev.style.fill = 'var(--chart-muted)';
    const cCurr = svgEl('circle', {cx: x(d.curr), r: 6}, g);
    cCurr.style.fill = 'var(--series)';
    cCurr.style.stroke = 'var(--panel)';
    cCurr.style.strokeWidth = '1.5';
    const chg = svgEl('text', {x: W, 'text-anchor': 'end', dy: '.35em'}, g, S.sign(d.change) || '0');
    chg.style.fill = S.col(d.change);
    const hit = svgEl('rect', {x: 0, y: -rh / 2, width: W, height: rh}, g);
    hit.style.fill = 'transparent';
    const toggle = () => S.pick(d.division === S.div ? 'All divisions' : d.division);
    const showTip = e => {
      const [px] = pointerPos(e, el);
      tip.show(px, top + rh * (i + 0.5), `${d.division}\n${meta.prev_year}: ${S.fmt(d.prev)}\n${meta.curr_year}: ${S.fmt(d.curr)}\nChange: ${S.sign(d.change)} (${S.sign(d.pct, 1)})`);
    };
    g.addEventListener('pointerenter', showTip);
    g.addEventListener('pointermove', showTip);
    g.addEventListener('pointerleave', () => tip.hide());
    g.addEventListener('click', toggle);
    g.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); }
    });
  });
});

define('profile', el => {
  const rows = ['murder', 'shooting', 'injured', 'rape', 'robbery', 'breakin'].map(c => S.get(S.div, c));
  el.replaceChildren();
  const W = el.clientWidth || 300, rh = 55, H = rh * rows.length;
  const svg = svgEl('svg', {
    width: W,
    height: H,
    role: 'img',
    'aria-label': `${S.div}: ` + rows.map(r => `${S.names[r.crime]} ${r.prev} in ${meta.prev_year}, ${r.curr} in ${meta.curr_year}`).join('; '),
  }, el);
  // Measure the widest formatted value so large counts never clip past the card edge.
  const probe = svgEl('text', {}, svg, S.fmt(max(rows, r => Math.max(r.prev, r.curr))));
  const padRight = Math.max(48, Math.ceil(probe.getComputedTextLength()) + 14);
  probe.remove();
  const x = linearScale([0, max(rows, r => Math.max(r.prev, r.curr))], [0, Math.max(40, W - padRight)]);
  const tip = S.tip(el);
  rows.forEach((d, i) => {
    const g = svgEl('g', {transform: `translate(0,${rh * i})`}, svg);
    svgEl('text', {class: 's', y: 12}, g, S.names[d.crime]);
    const pct = svgEl('text', {x: W, y: 12, 'text-anchor': 'end'}, g, S.sign(d.pct, 1));
    pct.style.fill = S.col(d.change);
    [['prev', 18, 'var(--chart-muted)'], ['curr', 32, 'var(--series)']].forEach(([k, y, c]) => {
      const bar = svgEl('rect', {y, height: 12, rx: 2, width: Math.max(1, x(d[k]))}, g);
      bar.style.fill = c;
      svgEl('text', {x: x(d[k]) + 6, y: y + 10}, g, S.fmt(d[k]));
    });
    const hit = svgEl('rect', {width: W, height: rh}, g);
    hit.style.fill = 'transparent';
    const showTip = e => {
      const [px, py] = pointerPos(e, el);
      tip.show(px, py, `${S.names[d.crime]}, ${S.div}\n${meta.prev_year}: ${S.fmt(d.prev)}\n${meta.curr_year}: ${S.fmt(d.curr)}\nChange: ${S.sign(d.change)}`);
    };
    hit.addEventListener('pointerenter', showTip);
    hit.addEventListener('pointermove', showTip);
    hit.addEventListener('pointerleave', () => tip.hide());
  });
});

define('heat', el => {
  const cs = ['murder', 'shooting', 'rape', 'robbery', 'breakin', 'total'], m = S.mode;
  const divs = ['All divisions', ...long.filter(r => r.crime === 'total' && r.division !== 'All divisions').sort((a, b) => (a[m] ?? 1e9) - (b[m] ?? 1e9)).map(r => r.division)];
  const cap = m === 'pct' ? 75 : 60;
  el.replaceChildren(...divs.map(d => {
    const tr = document.createElement('tr');
    const selected = d === S.div;
    if (selected) tr.dataset.on = '';
    tr.tabIndex = 0;
    tr.setAttribute('role', 'button');
    tr.setAttribute('aria-pressed', String(selected));
    const toggle = () => S.pick(d === S.div && d !== 'All divisions' ? 'All divisions' : d);
    tr.addEventListener('click', toggle);
    tr.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); }
    });
    const th = document.createElement('th'); th.scope = 'row'; th.textContent = d; tr.append(th);
    for (const c of cs) {
      const r = S.get(d, c), td = document.createElement('td'), v = r[m];
      td.textContent = S.sign(v, m === 'pct') || '0';
      const a = Math.round(8 + 52 * Math.min(1, Math.abs(v) / cap));
      if (v) td.style.background = `color-mix(in srgb, ${S.col(v)} ${a}%, transparent)`;
      tr.append(td);
    }
    return tr;
  }));
});

define('line', el => {
  const rows = murders.map(r => ({y: +r.year, n: +r.murders})).filter(r => r.y >= S.range && r.y < meta.curr_year);
  const now = {y: meta.curr_year, n: S.get('All divisions', 'murder').curr, part: true};
  const pts = [...rows, now];
  el.replaceChildren();
  const W = el.clientWidth || 320, H = 300, L = 42, R = 26, T = 22, B = 26;
  const x = linearScale([rows[0].y, now.y], [L, W - R]);
  const y = linearScale([0, max(pts, r => r.n)], [H - B, T], 5);
  const svg = svgEl('svg', {
    width: W,
    height: H,
    role: 'img',
    'aria-label': `Murders each year from ${rows[0].y} to ${rows.at(-1).y}, and ${now.y} to ${date(meta.period_end)}. ` + pts.map(r => `${r.y}: ${r.n}`).join(', '),
  }, el);
  y.ticks(5).forEach(t => {
    const gl = svgEl('line', {x1: L, x2: W - R, y1: y(t), y2: y(t)}, svg);
    gl.style.stroke = t ? 'var(--chart-grid)' : 'var(--chart-axis)';
    svgEl('text', {x: L - 6, y: y(t), dy: '.35em', 'text-anchor': 'end'}, svg, S.fmt(t));
  });
  x.ticks(W < 500 ? 5 : 9).filter(Number.isInteger).forEach(t => svgEl('text', {x: x(t), y: H - 6, 'text-anchor': 'middle'}, svg, t));
  const pathOf = list => list.map((r, i) => `${i ? 'L' : 'M'}${x(r.y)},${y(r.n)}`).join('');
  const mainLine = svgEl('path', {d: pathOf(rows)}, svg);
  mainLine.style.fill = 'none';
  mainLine.style.stroke = 'var(--series)';
  mainLine.style.strokeWidth = '2.25';
  mainLine.style.strokeLinejoin = 'round';
  const dashLine = svgEl('path', {d: pathOf(pts.slice(-2))}, svg);
  dashLine.style.fill = 'none';
  dashLine.style.stroke = 'var(--series)';
  dashLine.style.strokeWidth = '1.5';
  dashLine.style.strokeDasharray = '3 3';
  const last = rows.at(-1);
  if (now.y - last.y > 1) {
    svgEl('text', {x: (x(last.y) + x(now.y)) / 2, y: (y(last.n) + y(now.n)) / 2 - 10, 'text-anchor': 'middle'}, svg, `No ${last.y + 1} total`);
  }
  const top = greatest(rows, r => r.n);
  const topDot = svgEl('circle', {cx: x(top.y), cy: y(top.n), r: 4}, svg);
  topDot.style.fill = 'var(--series)';
  svgEl('text', {class: 's', x: x(top.y), y: y(top.n) - 9, 'text-anchor': 'middle'}, svg, `${S.fmt(top.n)} in ${top.y}`);
  const nowDot = svgEl('circle', {cx: x(now.y), cy: y(now.n), r: 4.5}, svg);
  nowDot.style.fill = 'var(--panel)';
  nowDot.style.stroke = 'var(--series)';
  nowDot.style.strokeWidth = '2';
  svgEl('text', {class: 's', x: x(now.y), y: y(now.n) + (y(now.n) > H - B - 24 ? -12 : 20), 'text-anchor': 'middle'}, svg, S.fmt(now.n));

  const dot = svgEl('circle', {r: 5}, svg);
  dot.style.fill = 'var(--fg)';
  dot.style.display = 'none';
  const tip = S.tip(el);
  const hit = svgEl('rect', {width: W, height: H}, svg);
  hit.style.fill = 'transparent';
  hit.style.touchAction = 'pan-y';
  const move = e => {
    const yr = x.invert(pointerPos(e, el)[0]);
    const r = least(pts, p => Math.abs(p.y - yr));
    dot.style.display = '';
    dot.setAttribute('cx', x(r.y));
    dot.setAttribute('cy', y(r.n));
    tip.show(x(r.y), y(r.n), `${r.y}${r.part ? ' to ' + date(meta.period_end) : ''}\n${S.fmt(r.n)} murders`);
  };
  hit.addEventListener('pointerdown', move);
  hit.addEventListener('pointermove', move);
  hit.addEventListener('pointerleave', () => { tip.hide(); dot.style.display = 'none'; });
});

// ---- Side-by-side comparison table
define('cmpsel', el => {
  const slot = Number(el.dataset.slot);
  if (!el.dataset.ready) {
    const opts = divisions.map(r => r.division).sort(asc);
    const items = slot === 2 ? [new Option('Add a 3rd division', ''), ...opts.map(d => new Option(d, d))] : opts.map(d => new Option(d, d));
    el.replaceChildren(...items);
    if (!opts.includes(S.cmp[slot]) && slot < 2) S.cmp[slot] = opts[slot] || opts[0];
    el.onchange = () => { S.cmp[slot] = el.value; draw('cmphead'); draw('cmpbody'); };
    el.dataset.ready = '1';
  }
  el.value = S.cmp[slot];
});

define('cmphead', el => {
  const picked = S.cmp.filter(Boolean);
  const tr = document.createElement('tr');
  const first = document.createElement('th'); first.scope = 'col'; first.textContent = 'Measure'; tr.append(first);
  picked.forEach(d => {
    const th = document.createElement('th'); th.scope = 'col';
    const a = document.createElement('a'); a.href = `divisions/${slug(d)}/`; a.textContent = d;
    th.append(a); tr.append(th);
  });
  el.replaceChildren(tr);
});

define('cmpbody', el => {
  const picked = S.cmp.filter(Boolean);
  const rows = [];
  for (const c of ['total', 'murder', 'shooting', 'rape', 'robbery', 'breakin', 'injured']) {
    const tr = document.createElement('tr');
    const th = document.createElement('th'); th.scope = 'row'; th.textContent = S.names[c]; tr.append(th);
    picked.forEach(d => {
      const r = S.get(d, c), td = document.createElement('td');
      const val = document.createElement('strong'); val.textContent = S.fmt(r.curr);
      const sub = document.createElement('small');
      sub.className = S.cls(r.change);
      sub.textContent = ` ${S.sign(r.pct, 1)}`;
      td.append(val, sub);
      tr.append(td);
    });
    rows.push(tr);
  }
  const rateTr = document.createElement('tr');
  const rateTh = document.createElement('th'); rateTh.scope = 'row'; rateTh.textContent = 'Area rate / 100k (all serious)'; rateTr.append(rateTh);
  const allRates = S.rates('total');
  picked.forEach(d => {
    const area = allRates.find(r => !r.island && r.members.includes(d));
    const td = document.createElement('td');
    td.textContent = area ? `${area.rate.toFixed(1)} (${area.area})` : '—';
    rateTr.append(td);
  });
  rows.push(rateTr);
  el.replaceChildren(...rows);
});

const press = (attr, key, val, names, onChange) => document.querySelectorAll(`[${attr}]`).forEach(b => b.addEventListener('click', () => {
  S[key] = val(b.getAttribute(attr));
  document.querySelectorAll(`[${attr}]`).forEach(o => o.setAttribute('aria-pressed', String(o === b)));
  names.forEach(n => draw(n));
  if (onChange) onChange();
}));
press('data-crime', 'crime', String, ['crimename', 'crimeplural', 'sum', 'dumbbell', 'rates'], syncUrl);
press('data-mode', 'mode', String, ['heat']);
press('data-range', 'range', Number, ['line']);
document.querySelectorAll('#sort').forEach(s => s.addEventListener('change', () => { S.sort = s.value; draw('dumbbell'); }));

// ---- Parish map and area finder
S.map = {crime: 'total', by: 'change', parish: null, hover: null};
S.members = parish => divisions.map(r => r.division).filter(d => d === parish || d.startsWith(parish + ' '));
S.parish = parish => {
  const rows = S.members(parish).map(d => S.get(d, S.map.crime));
  const prev = sum(rows, r => r.prev), curr = sum(rows, r => r.curr), change = curr - prev;
  return {prev, curr, change, pct: pctRound(change, prev)};
};
// Rates use whole census areas, because Kingston and St. Andrew divisions cross the parish line.
S.rates = crime => {
  const list = population.map(p => {
    const members = p.divisions.split('|'), curr = sum(members, d => S.get(d, crime).curr);
    return {area: p.area, members, people: +p.population, curr, rate: 1e5 * curr / +p.population};
  });
  const people = sum(list, r => r.people), curr = sum(list, r => r.curr);
  return [...list, {area: 'Jamaica', island: true, people, curr, rate: 1e5 * curr / people}].sort((a, b) => b.rate - a.rate);
};
S.areaOf = parish => { const d = S.members(parish)[0]; return S.rates(S.map.crime).find(r => !r.island && r.members.includes(d)); };
define('crimeplural', el => { const p = S.crime === 'total' ? 'serious crimes' : S.plural[S.crime]; el.textContent = p[0].toUpperCase() + p.slice(1); });
define('rates', el => {
  const rows = S.rates(S.crime), top = rows[0].rate || 1;
  el.replaceChildren(...rows.map(r => {
    const row = document.createElement('div'), name = document.createElement('span'), bar = document.createElement('i'), rate = document.createElement('b'), n = document.createElement('small');
    row.className = r.island ? 'island' : r.curr < 10 ? 'few' : '';
    name.textContent = r.area; rate.textContent = r.rate.toFixed(1); n.textContent = `${S.fmt(r.curr)} recorded`;
    bar.style.setProperty('--w', 100 * r.rate / top + '%');
    row.append(name, bar, rate, n); return row;
  }));
});
function ring(name) {
  // Drawn last so neighbouring parishes can't cover the outline.
  const together = name && S.map.by === 'rate' ? S.areaOf(name).members : [];
  const shapes = [...document.querySelectorAll('.parish')].filter(g => g.dataset.parish === name || S.members(g.dataset.parish).some(d => together.includes(d)));
  document.querySelectorAll('.map .ring').forEach(p => p.setAttribute('d', name ? shapes.map(g => g.querySelector('path').getAttribute('d')).join('') : ''));
}
function paintMap() {
  ring(S.map.parish);
  const byRate = S.map.by === 'rate', highest = byRate ? max(S.rates(S.map.crime), r => r.rate) || 1 : 1;
  document.querySelectorAll('[data-key]').forEach(k => { k.hidden = k.dataset.key !== S.map.by; });
  document.querySelectorAll('.parish').forEach(g => {
    const p = S.parish(g.dataset.parish), area = byRate && S.areaOf(g.dataset.parish);
    g.classList.toggle('byrate', byRate);
    g.classList.toggle('fell', !byRate && p.change < 0);
    g.classList.toggle('rose', !byRate && p.change > 0);
    g.style.setProperty('--k', byRate ? Math.round(100 * area.rate / highest) + '%' : p.change ? Math.round((p.change > 0 ? 70 : 45) + (p.change > 0 ? 30 : 55) * Math.min(1, (Math.abs(p.pct ?? 50)) / 50)) + '%' : '0%');
    g.setAttribute('aria-pressed', String(g.dataset.parish === S.map.parish));
    g.setAttribute('aria-label', byRate ? `${area.area}: ${area.rate.toFixed(1)} ${S.plural[S.map.crime]} per 100,000 people` : `${g.dataset.parish}: ${p.curr} ${S.plural[S.map.crime]}, ${p.prev} in ${meta.prev_year}`);
  });
}
define('readout', el => {
  const name = S.map.hover || S.map.parish;
  if (!name) { el.textContent = 'Tap a parish to see its numbers.'; return; }
  const p = S.parish(name), b = document.createElement('b'), list = S.map.by === 'rate' ? S.areaOf(name).members : S.members(name);
  b.textContent = name;
  const how = p.change ? `${p.change < 0 ? 'down' : 'up'}${p.pct === null ? '' : ` ${Math.abs(p.pct).toFixed(1)}%`} from ${S.fmt(p.prev)}` : `the same as ${meta.prev_year}`;
  const parts = [b, ` ${S.fmt(p.curr)} ${S.plural[S.map.crime]}, ${how}. `];
  if (S.map.by === 'rate') {
    const area = S.areaOf(name), island = S.rates(S.map.crime).find(r => r.island);
    b.textContent = area.area;
    parts[1] = ` ${area.rate.toFixed(1)} ${S.plural[S.map.crime]} per 100,000 people, against ${island.rate.toFixed(1)} for all Jamaica. `;
  }
  list.forEach((d, i) => {
    const a = document.createElement('a'); a.href = `divisions/${slug(d)}/`;
    a.textContent = list.length > 1 ? (S.map.by === 'rate' ? d : d.replace(name + ' ', '')) : 'See the full page';
    if (i) parts.push(', '); else if (list.length > 1) parts.push('Pages: ');
    parts.push(a);
  });
  el.replaceChildren(...parts);
});
function setUpMap() {
  document.querySelectorAll('.parish').forEach(g => {
    const name = g.dataset.parish, choose = () => { S.map.parish = S.map.parish === name ? null : name; S.map.hover = null; paintMap(); draw('readout'); };
    g.addEventListener('click', choose);
    g.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); choose(); } });
    g.addEventListener('focus', () => { if (g.matches(':focus-visible')) ring(name); });
    g.addEventListener('blur', () => ring(S.map.parish));
    g.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse' && !S.map.parish) { S.map.hover = name; draw('readout'); } });
    g.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse' && S.map.hover === name) { S.map.hover = null; draw('readout'); } });
  });
  const crime = document.getElementById('mapcrime');
  if (crime) { S.map.crime = crime.value; crime.addEventListener('change', () => { S.map.crime = crime.value; paintMap(); draw('readout'); }); }
  const by = document.getElementById('mapby');
  if (by) { S.map.by = by.value; by.addEventListener('change', () => { S.map.by = by.value; paintMap(); draw('readout'); }); }
  paintMap();
}
document.getElementById('finder')?.addEventListener('submit', e => {
  e.preventDefault();
  location.href = `divisions/${document.getElementById('area').value}/`;
});

async function start() {
  [meta, divisions, murders, population] = await Promise.all([
    fetchJson('data/meta.json'),
    fetchCsv('data/divisions.csv'),
    fetchCsv('data/murders.csv'),
    fetchCsv('data/population.csv'),
  ]);
  long = compare(divisions);
  readUrlState();
  document.querySelectorAll('[data-crime]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.crime === S.crime)));
  document.querySelectorAll('[data-prof]').forEach(p => { p.hidden = (p.dataset.prof === 'all') !== (S.div === 'All divisions'); });
  direction = Object.keys(S.names).map(crime => {
    const d = long.filter(r => r.crime === crime && r.division !== 'All divisions');
    return {crime, fewer: d.filter(r => r.change < 0).length, more: d.filter(r => r.change > 0).length, same: d.filter(r => r.change === 0).length};
  });
  const m = murders.map(r => ({y: +r.year, n: +r.murders})).filter(r => r.y < meta.curr_year);
  const top = greatest(m, r => r.n), last = m.at(-1), low = m.filter(r => r.y < last.y && r.n <= last.n).pop();
  record = {peakYear: top.y, peak: top.n, lastYear: last.y, last: last.n, since: low ? low.y : m[0].y};
  Object.keys(drawings).forEach(draw);
  setUpMap();
  let width = innerWidth;
  addEventListener('resize', () => { if (innerWidth !== width) { width = innerWidth; ['dumbbell', 'profile', 'line'].forEach(draw); } });
}
start().catch(e => { console.error(e); document.getElementById('error').hidden = false; });
