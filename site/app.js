// Loads the CSV files the scraper writes and draws the page. Needs d3 v7.
const S = {crime: 'total', div: 'All divisions', mode: 'pct', sort: 'now', range: 1962};
S.names = {total: 'All serious crimes', murder: 'Murder', shooting: 'Shooting', injured: 'People injured', rape: 'Rape', robbery: 'Robbery', breakin: 'Break-in'};
S.sign = (v, p) => v === null ? 'n/a' : (v > 0 ? '+' : v < 0 ? '−' : '') + (p ? Math.abs(v).toFixed(1) + '%' : S.fmt(Math.abs(v)));
S.cls = v => v < 0 ? 'jc-good' : v > 0 ? 'jc-bad' : '';
S.col = v => v < 0 ? 'var(--ok)' : v > 0 ? 'var(--bad)' : 'var(--text-secondary)';

// Each data-draw="name" element is filled by the function registered under that name.
const drawings = {};
const define = (name, fn) => { drawings[name] = fn; };
const draw = name => document.querySelectorAll(`[data-draw="${name}"]`).forEach(drawings[name]);

let meta, divisions, murders, population, long, direction, record;
const date = (iso, year) => d3.utcFormat(year ? '%B %-d, %Y' : '%B %-d')(new Date(iso + 'T00:00:00Z'));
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
S.pick = d => {
  S.div = d;
  document.querySelectorAll('[data-prof]').forEach(p => { p.hidden = (p.dataset.prof === 'all') !== (d === 'All divisions'); });
  ['divsel', 'divlink', 'pcell', 'profile', 'dumbbell', 'heat'].forEach(draw);
};

// Change, share of the island and rank, for every division and crime. Percent change is null when last year had none.
function compare(rows) {
  const out = [], pct = (a, b) => b ? Math.sign(a) * Math.round(1000 * Math.abs(a) / b) / 10 : a ? null : 0;
  for (const crime of Object.keys(S.names)) {
    const list = rows.map(r => ({division: r.division, prev: +r[crime + '_prev'], curr: +r[crime + '_curr']}));
    const all = {division: 'All divisions', prev: d3.sum(list, r => r.prev), curr: d3.sum(list, r => r.curr)};
    for (const r of [all, ...list]) {
      const change = r.curr - r.prev;
      out.push({...r, crime, change, pct: pct(change, r.prev), share: all.curr ? 100 * r.curr / all.curr : 0,
        rank: r === all ? null : 1 + list.filter(o => o.curr > r.curr).length});
    }
  }
  return out;
}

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

define('cell', el => {
  const r = S.get('All divisions', el.dataset.c), f = el.dataset.f;
  if (f === 'dir') {
    const n = document.createElement('span'); n.textContent = S.sign(r.pct && Math.abs(r.pct), 1).replace('+', '');
    el.replaceChildren(r.change < 0 ? 'down ' : 'up ', n);
  } else { el.textContent = S.fmt(r[f]); }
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
  el.replaceChildren(...['All divisions', ...divisions.map(r => r.division)].map(d => new Option(d, d)));
  el.value = S.div; el.onchange = () => S.pick(el.value);
});
// Must match slug() in build.py.
const slug = d => d.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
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
  rows.sort({now: (a, b) => b.curr - a.curr, up: (a, b) => b.change - a.change, down: (a, b) => a.change - b.change, name: (a, b) => d3.ascending(a.division, b.division)}[S.sort]);
  el.replaceChildren();
  const W = el.clientWidth, rh = 30, top = 22, H = top + rh * rows.length;
  const svg = d3.select(el).append('svg').attr('width', W).attr('height', H).attr('role', 'img')
    .attr('aria-label', S.names[S.crime] + ' in each police division, ' + meta.prev_year + ' and ' + meta.curr_year + '. ' + rows.map(r => `${r.division} ${r.prev} to ${r.curr}`).join(', '));
  const names = svg.append('g').selectAll('text').data(rows).join('text').attr('class', 's').attr('y', (d, i) => top + rh * (i + .5)).attr('dy', '.35em').text(d => d.division)
    .style('font-weight', d => d.division === S.div ? 600 : 400);
  const L = d3.max(names.nodes(), n => n.getComputedTextLength()) + 14, R = 54;
  const x = d3.scaleLinear([0, d3.max(rows, r => Math.max(r.prev, r.curr))], [L, W - R - 10]).nice(4);
  const ticks = x.ticks(W < 460 ? 3 : 5).filter(Number.isInteger);
  const g = svg.insert('g', 'g');
  g.selectAll('rect').data(rows.filter(r => r.division === S.div)).join('rect').attr('x', -6).attr('width', W + 12).attr('y', d => top + rh * rows.indexOf(d)).attr('height', rh).attr('rx', 4).style('fill', 'var(--line)').style('opacity', .6);
  g.selectAll('line').data(ticks).join('line').attr('x1', x).attr('x2', x).attr('y1', top - 4).attr('y2', H).style('stroke', 'var(--chart-grid)');
  svg.append('g').selectAll('text').data(ticks).join('text').attr('x', x).attr('y', 10).attr('text-anchor', 'middle').text(S.fmt);
  svg.append('text').attr('x', W).attr('y', 10).attr('text-anchor', 'end').text('Change');
  const row = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (d, i) => `translate(0,${top + rh * (i + .5)})`).style('cursor', 'pointer');
  row.append('line').attr('x1', d => x(d.prev)).attr('x2', d => x(d.curr)).style('stroke', d => S.col(d.change)).style('stroke-width', 3).style('opacity', .45);
  row.append('circle').attr('cx', d => x(d.prev)).attr('r', 5).style('fill', 'var(--chart-muted)');
  row.append('circle').attr('cx', d => x(d.curr)).attr('r', 6).style('fill', 'var(--series)').style('stroke', 'var(--panel)').style('stroke-width', 1.5);
  row.append('text').attr('x', W).attr('text-anchor', 'end').attr('dy', '.35em').style('fill', d => S.col(d.change)).text(d => S.sign(d.change) || '0');
  const tip = S.tip(el);
  row.append('rect').attr('x', 0).attr('y', -rh / 2).attr('width', W).attr('height', rh).style('fill', 'transparent')
    .on('pointerenter pointermove', (e, d) => { const [px] = d3.pointer(e, el); tip.show(px, top + rh * (rows.indexOf(d) + .5), `${d.division}\n${meta.prev_year}: ${S.fmt(d.prev)}\n${meta.curr_year}: ${S.fmt(d.curr)}\nChange: ${S.sign(d.change)} (${S.sign(d.pct, 1)})`); })
    .on('pointerleave', () => tip.hide()).on('click', (e, d) => S.pick(d.division === S.div ? 'All divisions' : d.division));
});

define('profile', el => {
  const rows = ['murder', 'shooting', 'injured', 'rape', 'robbery', 'breakin'].map(c => S.get(S.div, c));
  el.replaceChildren();
  const W = el.clientWidth, rh = 55, H = rh * rows.length, x = d3.scaleLinear([0, d3.max(rows, r => Math.max(r.prev, r.curr))], [0, W - 48]);
  const svg = d3.select(el).append('svg').attr('width', W).attr('height', H).attr('role', 'img')
    .attr('aria-label', S.div + ': ' + rows.map(r => `${S.names[r.crime]} ${r.prev} in ${meta.prev_year}, ${r.curr} in ${meta.curr_year}`).join('; '));
  const g = svg.selectAll('g').data(rows).join('g').attr('transform', (d, i) => `translate(0,${rh * i})`);
  g.append('text').attr('class', 's').attr('y', 12).text(d => S.names[d.crime]);
  g.append('text').attr('x', W).attr('y', 12).attr('text-anchor', 'end').style('fill', d => S.col(d.change)).text(d => S.sign(d.pct, 1));
  [['prev', 18, 'var(--chart-muted)'], ['curr', 32, 'var(--series)']].forEach(([k, y, c]) => {
    g.append('rect').attr('y', y).attr('height', 12).attr('rx', 2).attr('width', d => Math.max(1, x(d[k]))).style('fill', c);
    g.append('text').attr('x', d => x(d[k]) + 6).attr('y', y + 10).text(d => S.fmt(d[k]));
  });
  const tip = S.tip(el);
  g.append('rect').attr('width', W).attr('height', rh).style('fill', 'transparent')
    .on('pointerenter pointermove', (e, d) => { const [px, py] = d3.pointer(e, el); tip.show(px, py, `${S.names[d.crime]}, ${S.div}\n${meta.prev_year}: ${S.fmt(d.prev)}\n${meta.curr_year}: ${S.fmt(d.curr)}\nChange: ${S.sign(d.change)}`); }).on('pointerleave', () => tip.hide());
});

define('heat', el => {
  const cs = ['murder', 'shooting', 'rape', 'robbery', 'breakin', 'total'], all = long, m = S.mode;
  const divs = ['All divisions', ...all.filter(r => r.crime === 'total' && r.division !== 'All divisions').sort((a, b) => (a[m] ?? 1e9) - (b[m] ?? 1e9)).map(r => r.division)];
  const cap = m === 'pct' ? 75 : 60;
  el.replaceChildren(...divs.map(d => {
    const tr = document.createElement('tr'); if (d === S.div) tr.dataset.on = ''; tr.onclick = () => S.pick(d);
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
  const now = {y: meta.curr_year, n: S.get('All divisions', 'murder').curr, part: true}, pts = [...rows, now];
  el.replaceChildren();
  const W = el.clientWidth, H = 300, L = 42, R = 26, T = 22, B = 26;
  const x = d3.scaleLinear([rows[0].y, now.y], [L, W - R]), y = d3.scaleLinear([0, d3.max(rows, r => r.n)], [H - B, T]).nice();
  const svg = d3.select(el).append('svg').attr('width', W).attr('height', H).attr('role', 'img').attr('aria-label', `Murders each year from ${rows[0].y} to ${rows.at(-1).y}, and ${now.y} to ${date(meta.period_end)}. ` + pts.map(r => `${r.y}: ${r.n}`).join(', '));
  y.ticks(5).forEach(t => { svg.append('line').attr('x1', L).attr('x2', W - R).attr('y1', y(t)).attr('y2', y(t)).style('stroke', t ? 'var(--chart-grid)' : 'var(--chart-axis)'); svg.append('text').attr('x', L - 6).attr('y', y(t)).attr('dy', '.35em').attr('text-anchor', 'end').text(S.fmt(t)); });
  x.ticks(W < 500 ? 5 : 9).filter(Number.isInteger).forEach(t => svg.append('text').attr('x', x(t)).attr('y', H - 6).attr('text-anchor', 'middle').text(t));
  const ln = d3.line(r => x(r.y), r => y(r.n));
  svg.append('path').attr('d', ln(rows)).style('fill', 'none').style('stroke', 'var(--series)').style('stroke-width', 2.25).style('stroke-linejoin', 'round');
  svg.append('path').attr('d', ln(pts.slice(-2))).style('fill', 'none').style('stroke', 'var(--series)').style('stroke-width', 1.5).style('stroke-dasharray', '3 3');
  const top = rows.reduce((a, b) => b.n > a.n ? b : a);
  svg.append('circle').attr('cx', x(top.y)).attr('cy', y(top.n)).attr('r', 4).style('fill', 'var(--series)');
  svg.append('text').attr('class', 's').attr('x', x(top.y)).attr('y', y(top.n) - 9).attr('text-anchor', 'middle').text(`${S.fmt(top.n)} in ${top.y}`);
  svg.append('circle').attr('cx', x(now.y)).attr('cy', y(now.n)).attr('r', 4.5).style('fill', 'var(--panel)').style('stroke', 'var(--series)').style('stroke-width', 2);
  svg.append('text').attr('class', 's').attr('x', x(now.y)).attr('y', y(now.n) + (y(now.n) > H - B - 24 ? -12 : 20)).attr('text-anchor', 'middle').text(S.fmt(now.n));
  const dot = svg.append('circle').attr('r', 5).style('fill', 'var(--fg)').style('display', 'none'), tip = S.tip(el);
  svg.append('rect').attr('width', W).attr('height', H).style('fill', 'transparent').style('touch-action', 'pan-y')
    .on('pointerdown pointermove', e => { const yr = x.invert(d3.pointer(e, el)[0]), r = d3.least(pts, p => Math.abs(p.y - yr));
      dot.style('display', null).attr('cx', x(r.y)).attr('cy', y(r.n)); tip.show(x(r.y), y(r.n), `${r.y}${r.part ? ' to ' + date(meta.period_end) : ''}\n${S.fmt(r.n)} murders`); })
    .on('pointerleave', () => { tip.hide(); dot.style('display', 'none'); });
});

const press = (attr, key, val, names) => document.querySelectorAll(`[${attr}]`).forEach(b => b.addEventListener('click', () => {
  S[key] = val(b.getAttribute(attr));
  document.querySelectorAll(`[${attr}]`).forEach(o => o.setAttribute('aria-pressed', String(o === b)));
  names.forEach(n => draw(n));
}));
press('data-crime', 'crime', String, ['crimename', 'crimeplural', 'sum', 'dumbbell', 'rates']);
press('data-mode', 'mode', String, ['heat']);
press('data-range', 'range', Number, ['line']);
document.querySelectorAll('#sort').forEach(s => s.addEventListener('change', () => { S.sort = s.value; draw('dumbbell'); }));

// ---- Parish map and area finder
S.map = {crime: 'total', by: 'change', parish: null, hover: null};
S.plural = {total: 'serious crimes', murder: 'murders', shooting: 'shootings', rape: 'rapes', robbery: 'robberies', breakin: 'break-ins'};
S.members = parish => divisions.map(r => r.division).filter(d => d === parish || d.startsWith(parish + ' '));
S.parish = parish => {
  const rows = S.members(parish).map(d => S.get(d, S.map.crime));
  const prev = d3.sum(rows, r => r.prev), curr = d3.sum(rows, r => r.curr), change = curr - prev;
  return {prev, curr, change, pct: prev ? Math.round(1000 * Math.abs(change) / prev) / 10 : null};
};
// Rates use whole census areas, because Kingston and St. Andrew divisions cross the parish line.
S.rates = crime => {
  const list = population.map(p => {
    const members = p.divisions.split('|'), curr = d3.sum(members, d => S.get(d, crime).curr);
    return {area: p.area, members, people: +p.population, curr, rate: 1e5 * curr / p.population};
  });
  const people = d3.sum(list, r => r.people), curr = d3.sum(list, r => r.curr);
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
  const byRate = S.map.by === 'rate', highest = byRate ? d3.max(S.rates(S.map.crime), r => r.rate) || 1 : 1;
  document.querySelectorAll('[data-key]').forEach(k => { k.hidden = k.dataset.key !== S.map.by; });
  document.querySelectorAll('.parish').forEach(g => {
    const p = S.parish(g.dataset.parish), area = byRate && S.areaOf(g.dataset.parish);
    g.classList.toggle('byrate', byRate);
    g.classList.toggle('fell', !byRate && p.change < 0);
    g.classList.toggle('rose', !byRate && p.change > 0);
    g.style.setProperty('--k', byRate ? Math.round(100 * area.rate / highest) + '%' : p.change ? Math.round((p.change > 0 ? 70 : 45) + (p.change > 0 ? 30 : 55) * Math.min(1, (p.pct ?? 50) / 50)) + '%' : '0%');
    g.setAttribute('aria-pressed', String(g.dataset.parish === S.map.parish));
    g.setAttribute('aria-label', byRate ? `${area.area}: ${area.rate.toFixed(1)} ${S.plural[S.map.crime]} per 100,000 people` : `${g.dataset.parish}: ${p.curr} ${S.plural[S.map.crime]}, ${p.prev} in ${meta.prev_year}`);
  });
}
define('readout', el => {
  const name = S.map.hover || S.map.parish;
  if (!name) { el.textContent = 'Tap a parish to see its numbers.'; return; }
  const p = S.parish(name), b = document.createElement('b'), list = S.map.by === 'rate' ? S.areaOf(name).members : S.members(name);
  b.textContent = name;
  const how = p.change ? `${p.change < 0 ? 'down' : 'up'}${p.pct === null ? '' : ` ${p.pct.toFixed(1)}%`} from ${S.fmt(p.prev)}` : `the same as ${meta.prev_year}`;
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
  S.fmt = d3.format(',');
  const opt = {cache: 'no-cache'};
  [meta, divisions, murders, population] = await Promise.all([d3.json('data/meta.json', opt), d3.csv('data/divisions.csv', opt), d3.csv('data/murders.csv', opt), d3.csv('data/population.csv', opt)]);
  long = compare(divisions);
  direction = Object.keys(S.names).map(crime => {
    const d = long.filter(r => r.crime === crime && r.division !== 'All divisions');
    return {crime, fewer: d.filter(r => r.change < 0).length, more: d.filter(r => r.change > 0).length, same: d.filter(r => r.change === 0).length};
  });
  const m = murders.map(r => ({y: +r.year, n: +r.murders})).filter(r => r.y < meta.curr_year);
  const top = d3.greatest(m, r => r.n), last = m.at(-1), low = m.filter(r => r.y < last.y && r.n <= last.n).pop();
  record = {peakYear: top.y, peak: top.n, lastYear: last.y, last: last.n, since: low ? low.y : m[0].y};
  Object.keys(drawings).forEach(draw);
  setUpMap();
  let width = innerWidth;
  addEventListener('resize', () => { if (innerWidth !== width) { width = innerWidth; ['dumbbell', 'profile', 'line'].forEach(draw); } });
}
start().catch(e => { console.error(e); document.getElementById('error').hidden = false; });
