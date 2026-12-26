// SPDX-License-Identifier: GPL-2.0-or-later
// The theme maker (create.html). The preview is the handheld's own menu built for
// the browser (tools/look-web), drawing the very files "Files for the card" saves.
// Nothing leaves this computer: a picture or a font is only read here.
import { write, part, PARTS, SHOWS, TAKEN } from './create/model.js';
import { TEMPLATES } from './create/templates.js';
import { load } from './looks-live/look.mjs';
import { buildTheme, START_MOST } from './create-lib/theme-script/build.js';
import { knobs, ScriptError } from './create-lib/theme-script/compile.js';

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...inside) => {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) if (k !== 'list' && k in node) node[k] = v; else node.setAttribute(k, v);
  node.append(...inside);
  return node;
};
const START_PATH = '/opt/bird/theme/start.bird', CARD_PATH = '/storage/bird-data/Bird/app-files/plumage/theme.bird';
const KEPT = 'birdos-theme';

// project: the parts. code: the program written by hand, or null while the parts write it.
let project = TEMPLATES.row.make(), code = null, unkept = false;
const pictures = new Map(), fonts = new Map(); // name -> { url, data: ImageData } and name -> { url, data: Uint8Array }
const sounds = new Map(); // press -> { url, data: Uint8Array, a WAV the handheld plays }
// The presses a theme can sound for (themes.py, SOUNDS), and how long each may be, in ms.
const PRESSES = [['move', 'Moving', 150], ['open', 'Opening', 400], ['back', 'Going back', 400], ['value', 'Changing a setting', 400], ['error', 'Unavailable action', 400]];
let chosen = null, menu = null, made = null, pressed = [], timer = 0, building = false, again = false, tab = 'parts';
const undo = [];
let before = null; // what Undo would go back to: the parts and code as text, and the files as they were
const snapshot = () => ({ json: JSON.stringify({ project, code }), pictures: new Map(pictures), fonts: new Map(fonts), sounds: new Map(sounds) });
const same = (a, b) => a.size === b.size && [...a].every(([k, v]) => b.get(k) === v);

// ---- keeping ----
const saved = () => ({ ...project, code, pictures: [...pictures].map(([name, p]) => [name, p.url]), fonts: [...fonts].map(([name, f]) => [name, f.url]), sounds: [...sounds].map(([name, s]) => [name, s.url]) });
const dataUrl = (file) => new Promise((done, fail) => { const r = new FileReader(); r.onload = () => done(r.result); r.onerror = () => fail(r.error); r.readAsDataURL(file); });

async function addPicture(name, url) {
  if (!/^data:image\//.test(url)) throw new Error('not a picture');
  const bitmap = await createImageBitmap(await (await fetch(url)).blob());
  const scale = Math.min(1, 720 / bitmap.width, 480 / bitmap.height);
  const c = new OffscreenCanvas(Math.max(1, Math.round(bitmap.width * scale)), Math.max(1, Math.round(bitmap.height * scale))), ctx = c.getContext('2d');
  ctx.drawImage(bitmap, 0, 0, c.width, c.height);
  // Kept no larger than the screen shows it, so a phone's photo doesn't fill the browser's store.
  if (url.length > 200000) {
    const type = /^data:image\/jpe?g/.test(url) ? 'image/jpeg' : 'image/png';
    const smaller = await dataUrl(await c.convertToBlob({ type, quality: 0.9 }));
    if (smaller.length < url.length) url = smaller;
  }
  pictures.set(name, { url, data: ctx.getImageData(0, 0, c.width, c.height) });
}
async function addFont(name, url) {
  if (!/^data:/.test(url)) throw new Error('not a font');
  const data = new Uint8Array(await (await fetch(url)).arrayBuffer());
  await new FontFace('check', data.slice()).load(); // throws for what is not a font
  fonts.set(name, { url, data });
}

// Any sound the browser reads, made the handheld's kind: 48 kHz, one channel, 16 bit, cut to length.
async function addSound(press, url) {
  const slot = PRESSES.find(([v]) => v === press);
  if (!slot || !/^data:/.test(url)) throw new Error('not a sound');
  const read = await new OfflineAudioContext(1, 1, 48000).decodeAudioData(await (await fetch(url)).arrayBuffer());
  const count = Math.max(1, Math.min(read.length, 48 * slot[2]));
  const data = new Uint8Array(44 + count * 2), view = new DataView(data.buffer);
  const text = (at, t) => { for (let i = 0; i < t.length; i++) data[at + i] = t.charCodeAt(i); };
  text(0, 'RIFF'); view.setUint32(4, 36 + count * 2, true); text(8, 'WAVEfmt ');
  for (const [at, size, v] of [[16, 4, 16], [20, 2, 1], [22, 2, 1], [24, 4, 48000], [28, 4, 96000], [32, 2, 2], [34, 2, 16]]) view[size === 4 ? 'setUint32' : 'setUint16'](at, v, true);
  text(36, 'data'); view.setUint32(40, count * 2, true);
  for (let i = 0; i < count; i++) {
    let v = 0;
    for (let c = 0; c < read.numberOfChannels; c++) v += read.getChannelData(c)[i] / read.numberOfChannels;
    view.setInt16(44 + i * 2, Math.max(-32768, Math.min(32767, Math.round(v * 32767 * Math.min(1, (count - i) / 240)))), true); // no click where it is cut
  }
  sounds.set(press, { url: await dataUrl(new Blob([data], { type: 'audio/wav' })), data });
}
function play(press) {
  const s = sounds.get(press);
  if (s) new Audio(s.url).play().catch(() => {});
}

// A project someone saved, which may be anybody's file: only what we know is taken.
async function open(data) {
  if (data?.bird !== 'theme' || !Array.isArray(data.parts)) throw new Error('that is not a saved theme');
  const text = (v) => typeof v === 'string' || typeof v === 'number' ? v : '';
  const clean = (p) => {
    if (!Object.hasOwn(PARTS, p?.type)) return null;
    const out = part(p.type);
    for (const f of [...PARTS[p.type].fields, { key: 'show' }]) if (p[f.key] !== undefined) out[f.key] = text(p[f.key]);
    if (p.name) out.name = String(p.name).slice(0, 40);
    out.glides = Object.fromEntries(Object.entries(p.glides ?? {}).map(([k, v]) => [k, text(v)]));
    if (out.children) {
      out.children = (p.children ?? []).map(clean).filter((c) => c && c.type !== 'repeat' && c.type !== 'cube');
      out.each = (p.each ?? []).map((v) => ({ id: String(v.id ?? ''), formula: String(v.formula ?? '') }));
    }
    return out;
  };
  project = {
    bird: 'theme', version: 1, name: String(data.name ?? 'My theme').slice(0, 60),
    knobs: (data.knobs ?? []).map((k) => ({ id: String(k.id), kind: k.kind === 'color' ? 'color' : 'int', label: String(k.label ?? k.id), value: text(k.value), min: +k.min || 0, max: +k.max || 0 })),
    values: (data.values ?? []).map((v) => ({ id: String(v.id ?? ''), formula: String(v.formula ?? ''), glide: String(v.glide ?? '') })),
    parts: data.parts.map(clean).filter(Boolean),
  };
  code = typeof data.code === 'string' ? data.code : null;
  pictures.clear(); fonts.clear(); sounds.clear(); chosen = null;
  for (const [name, url] of data.pictures ?? []) await addPicture(String(name), String(url)).catch(() => {});
  for (const [name, url] of data.fonts ?? []) await addFont(String(name), String(url)).catch(() => {});
  for (const [name, url] of data.sounds ?? []) await addSound(String(name), String(url)).catch(() => {});
}

function download(name, bytes, type) {
  const a = el('a', { href: URL.createObjectURL(new Blob([bytes], { type })), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

// A zip without packing: the two files are packed already.
function zip(files) {
  const table = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
  const crc = (b) => { let c = ~0; for (const x of b) c = table[(c ^ x) & 255] ^ (c >>> 8); return ~c >>> 0; };
  const parts = [], central = [];
  let at = 0;
  const head = (size, fields) => { const b = new Uint8Array(size), v = new DataView(b.buffer); let o = 0; for (const [n, x] of fields) { v[n === 4 ? 'setUint32' : 'setUint16'](o, x, true); o += n; } return b; };
  for (const [name, data] of files) {
    const n = new TextEncoder().encode(name), sum = crc(data);
    const same = [[2, 20], [2, 0], [2, 0], [2, 0], [2, 0x21], [4, sum], [4, data.length], [4, data.length], [2, n.length], [2, 0]];
    parts.push(head(30, [[4, 0x04034b50], ...same]), n, data);
    central.push(head(46, [[4, 0x02014b50], [2, 20], ...same, [2, 0], [2, 0], [2, 0], [4, 0], [4, at]]), n);
    at += 30 + n.length + data.length;
  }
  const size = central.reduce((a, b) => a + b.length, 0);
  return new Blob([...parts, ...central, head(22, [[4, 0x06054b50], [2, 0], [2, 0], [2, files.length], [2, files.length], [4, size], [4, at], [2, 0]])]);
}

// ---- making and showing ----
function changed(draw = true) {
  const now = snapshot();
  if (before && (now.json !== before.json || !same(now.pictures, before.pictures) || !same(now.fonts, before.fonts) || !same(now.sounds, before.sounds))) { undo.push(before); if (undo.length > 60) undo.shift(); }
  before = now;
  if (draw) panels();
  frameShow();
  clearTimeout(timer);
  timer = setTimeout(build, 250);
}

function say(text, bad = false) { $('status').textContent = text; $('status').classList.toggle('bad', bad); }

function where(line, from) {
  const p = from?.[line - 1];
  return p ? `In "${describe(p)}": ` : '';
}

async function build() {
  if (building) { again = true; return; }
  building = true;
  let from = null;
  try {
    let source = code;
    if (source === null) ({ source, from } = write(project));
    if (code === null && document.activeElement !== $('code')) $('code').value = source;
    const result = await buildTheme({
      source, title: project.name,
      pictures: new Map([...pictures].map(([n, p]) => [n, p.data])),
      fonts: new Map([...fonts].map(([n, f]) => [n, f.data])),
    });
    made = result;
    const files = [[START_PATH, result.start], [CARD_PATH, result.theme]];
    if (!menu) menu = await load('plumage', $('screen'), { base: new URL('looks-live/', location.href), files, onopen: opened });
    else menu.reload(files);
    for (const key of pressed) press(key);
    const size = `${Math.ceil(result.start.length / 1024)} of ${START_MOST >> 10} KB`;
    if (code === null && !project.parts.length) say('The screen is empty. Add a part below. To show the menu, add "One for each row".');
    else say([result.fits ? `Ready. ${size}.` : `This theme is too big: ${size}. Use smaller pictures or fewer font sizes.`, ...result.notes].join(' '), !result.fits);
    try { localStorage.setItem(KEPT, JSON.stringify(saved())); unkept = false; } catch { unkept = true; say('This theme is too big to save in your browser. Press "Save a copy" before you leave.', true); }
  } catch (error) {
    made = null;
    const message = error instanceof ScriptError && from ? where(error.line, from) + error.message.replace(/^line \d+: /, '') : error.message;
    say(message, true);
  }
  building = false;
  if (again) { again = false; build(); }
}

const press = (key) => { menu?.button(key, true); menu?.button(key, false); };
function key(name) {
  if (['up', 'down', 'left', 'right', 'l1', 'r1'].includes(name)) play('move');
  else if (name === 'a') play('open');
  else if (name === 'b') play('back');
  if (name === 'b' && pressed.at(-1) === 'a') pressed.pop(); else pressed.push(name);
  if (pressed.length > 400) pressed = [];
  press(name);
}
function opened() { pressed.pop(); say('On the handheld, this would open it. The menu returns automatically.'); }

// ---- the panels ----
const describe = (p) => {
  if (p.name) return p.name;
  const what = p.type === 'text' ? SAYS.find(([v]) => v === p.content)?.[1].toLowerCase() === 'my own words' ? p.content : SAYS.find(([v]) => v === p.content)?.[1] ?? String(p.content) : p.type === 'picture' ? p.picture : p.type === 'repeat' ? PARTS.repeat.fields[0].options.find(([v]) => v === p.mode)?.[1] : '';
  return what ? `${PARTS[p.type].label}: ${what}` : PARTS[p.type].label;
};
const listOf = (p) => project.parts.includes(p) ? project.parts : project.parts.find((r) => r.children?.includes(p))?.children;

function tree() {
  const items = [];
  const item = (p, list, inner) => {
    const show = SHOWS.find(([v]) => v === p.show)?.[1] ?? `if ${p.show}`;
    const move = (by) => { const i = list.indexOf(p), j = i + by; if (j < 0 || j >= list.length) return; [list[i], list[j]] = [list[j], list[i]]; changed(); };
    items.push(el('li', { className: `${inner ? 'deep' : ''} ${p === chosen ? 'on' : ''}` },
      el('button', { type: 'button', onclick: () => { chosen = p; panels(); frameShow(); } }, describe(p), el('small', {}, p.show === 'always' ? '' : ` · ${show}`)),
      el('button', { type: 'button', title: 'Draw earlier', onclick: () => move(-1) }, '↑'),
      el('button', { type: 'button', title: 'Draw later', onclick: () => move(1) }, '↓'),
      el('button', { type: 'button', title: 'Copy', onclick: () => { const copy = structuredClone(p); list.splice(list.indexOf(p) + 1, 0, copy); chosen = copy; changed(); } }, '⧉'),
      el('button', { type: 'button', title: 'Remove', onclick: () => { list.splice(list.indexOf(p), 1); if (chosen === p) chosen = null; changed(); } }, '×')));
    for (const c of p.children ?? []) item(c, p.children, true);
  };
  for (const p of project.parts) item(p, project.parts, false);
  if (!items.length) items.push(el('li', {}, el('button', { type: 'button' }, 'No parts yet. Add one below.')));
  $('tree').replaceChildren(...items);
  const on = $('tree').querySelector('li.on'), list = $('tree');
  if (on && (on.offsetTop < list.scrollTop || on.offsetTop + on.offsetHeight > list.scrollTop + list.clientHeight)) list.scrollTop = on.offsetTop - list.clientHeight / 2;
}

const row = (label, ...inside) => el('label', { className: 'field' }, el('span', {}, label), el('span', {}, ...inside));
const select = (options, value, onchange) => {
  const node = el('select', { onchange: () => onchange(node.value) }, ...options.map(([v, label]) => el('option', { value: v }, label)));
  if (!options.some(([v]) => v === String(value))) node.append(el('option', { value }, String(value)));
  node.value = value;
  return node;
};
const input = (value, onchange, props = {}) => {
  const node = el('input', { type: 'text', ...props, value, onchange: () => onchange(node.value) });
  return node;
};

const SAYS = [['"Hello"', 'My own words'], ['name', "Chosen row's name"], ['rowName(i)', "This row's name"], ['rowValue(i)', "This row's setting"], ['title()', "Page's title"], ['position()', 'Which of how many'], ['clock', 'Clock'], ['number(battery())', 'Battery'], ['number(playedAll() / 60)', 'Hours played'], ['number(played(sel) / 60)', 'Hours on the chosen row'], ['detail(MAKER)', "Game's maker"], ['detail(GENRE)', "Game's kind"], ['detail(YEAR)', "Game's year"], ['detail(ABOUT)', 'About the game']];

function control(p, f) {
  const set = (v) => { p[f.key] = v; changed(); };
  const value = p[f.key];
  if (f.kind === 'pick') return [select(f.options, value, set)];
  if (f.kind === 'font') return [select([['Nunito', 'Nunito'], ...[...fonts.keys()].map((n) => [n, n])], value, set)];
  if (f.kind === 'picture') return [select([['', 'choose one'], ['row', "The row's own (named after it)"], ...[...pictures.keys()].map((n) => [n, n])], value, set)];
  if (f.kind === 'content') {
    const own = /^"[^"]*"$/.test(value);
    return [select([...SAYS, ['?', 'A formula']], own ? '"Hello"' : SAYS.some(([v]) => v === value) ? value : '?', (v) => set(v === '?' ? value : v)),
      own ? input(value.slice(1, -1), (v) => set(`"${v.replace(/["\n]/g, '')}"`), { 'aria-label': 'The words' }) : input(value, set, { 'aria-label': 'Formula' })];
  }
  if (f.kind === 'color') {
    const literal = /^#[0-9a-f]{6}$/i.test(value) ? value : project.knobs.find((k) => k.id === value && k.kind === 'color')?.value;
    return [el('input', { type: 'color', value: literal ?? '#888888', title: 'Pick a color', onchange: (e) => set(e.target.value) }), input(value, set, { list: 'colour-names' })];
  }
  const out = [input(value, set, f.kind === 'fixed' ? { type: 'number', min: f.min, max: f.max } : {})];
  const inRepeat = !project.parts.includes(p);
  if (f.kind === 'number' && !inRepeat && p.type !== 'repeat' && p.type !== 'cube' && !['row', 'seed'].includes(f.key))
    out.push(input(p.glides?.[f.key] ?? '', (v) => { (p.glides ??= {})[f.key] = v; changed(); }, { className: 'glide', placeholder: 'glide', title: 'Glide, ms' }));
  return out;
}

function props() {
  const p = chosen && listOf(chosen) ? chosen : null;
  const box = $('props');
  if (!p) { box.replaceChildren(el('p', { className: 'note' }, 'Choose a part above to change it.')); return; }
  const rows = [el('h2', {}, PARTS[p.type].label)];
  const shown = SHOWS.some(([v]) => v === p.show);
  rows.push(row('Shown', select([...SHOWS, ...(p.children === undefined && !project.parts.includes(p) ? [['lit', 'On the chosen row'], ['!lit', 'On the other rows']] : []), ['?', 'When a formula says so']], shown || ['lit', '!lit'].includes(p.show) ? p.show : '?', (v) => { p.show = v === '?' ? '1' : v; changed(); }),
    ...(shown || ['lit', '!lit'].includes(p.show) ? [] : [input(p.show, (v) => { p.show = v; changed(); })])));
  rows.push(row('Its name in the list', input(p.name ?? '', (v) => { p.name = v.slice(0, 40); changed(); }, { placeholder: PARTS[p.type].label })));
  for (const f of PARTS[p.type].fields) rows.push(row(f.label, ...control(p, f)));
  if (p.children) {
    rows.push(el('h2', {}, 'Worked out for each row'));
    for (const v of p.each) rows.push(el('div', { className: 'knob' }, input(v.id, (x) => { v.id = name(x); changed(); }, { 'aria-label': 'Name' }), input(v.formula, (x) => { v.formula = x; changed(); }, { className: 'wide', 'aria-label': 'Formula' }), el('button', { type: 'button', className: 'x', title: 'Remove', onclick: () => { p.each.splice(p.each.indexOf(v), 1); changed(); } }, '×')));
    rows.push(el('p', {}, el('button', { type: 'button', className: 'btn quiet', onclick: () => { p.each.push({ id: `v${p.each.length + 1}`, formula: '0' }); changed(); } }, 'Add')));
    rows.push(el('p', { className: 'note' }, "Parts added now go inside, placed from each row's own corner."));
  }
  box.replaceChildren(...rows);
}

// A name a formula can use.
function name(text) {
  let n = String(text).replace(/\W/g, '').replace(/^(\d)/, '_$1') || 'x';
  while (TAKEN.includes(n)) n += '_';
  return n;
}

function settings() {
  const list = code === null ? project.knobs : null;
  const knob = (k) => {
    const set = (key, v) => { k[key] = v; changed(); };
    const inside = [input(k.id, (v) => set('id', name(v)), { 'aria-label': 'Name' }), input(k.label, (v) => set('label', v), { className: 'wide', 'aria-label': 'What it is' })];
    if (k.kind === 'color') inside.push(el('input', { type: 'color', value: String(k.value).slice(0, 7), onchange: (e) => set('value', e.target.value) }));
    else inside.push(el('input', { type: 'range', min: k.min, max: k.max, value: k.value, onchange: (e) => set('value', +e.target.value) }), input(k.value, (v) => set('value', Math.round(+v) || 0), { type: 'number', 'aria-label': 'Value' }));
    inside.push(el('button', { type: 'button', className: 'x', title: 'Remove', onclick: () => { list.splice(list.indexOf(k), 1); changed(); } }, '×'));
    return el('div', { className: 'knob' }, ...inside);
  };
  $('knob-add').hidden = $('values-box').hidden = code !== null;
  if (code === null) {
    $('knobs').replaceChildren(...list.map(knob));
    $('values').replaceChildren(...project.values.map((v) => el('div', { className: 'knob' },
      input(v.id, (x) => { v.id = name(x); changed(); }, { 'aria-label': 'Name' }), input(v.formula, (x) => { v.formula = x; changed(); }, { className: 'wide', 'aria-label': 'Formula' }),
      input(v.glide ?? '', (x) => { v.glide = x; changed(); }, { className: 'glide', placeholder: 'glide', title: 'Glide, ms' }),
      el('button', { type: 'button', className: 'x', title: 'Remove', onclick: () => { project.values.splice(project.values.indexOf(v), 1); changed(); } }, '×'))));
  } else {
    // By hand: the settings are the program's own "tune" lines.
    let found = [];
    try { found = knobs(code); } catch { /* the code is half typed */ }
    $('knobs').replaceChildren(...found.map((k) => {
      const set = (v) => {
        const lines = code.split('\n');
        lines[k.line - 1] = lines[k.line - 1].replace(/=\s*[^\s\[";]+/, `= ${v}`);
        code = lines.join('\n'); $('code').value = code; changed();
      };
      const colour = `#${((k.value >>> 0) & 0xffffff).toString(16).padStart(6, '0')}`;
      return row(k.label, k.type === 'color' ? el('input', { type: 'color', value: colour, onchange: (e) => set(e.target.value) }) : el('input', { type: 'range', min: k.min ?? 0, max: k.max ?? 720, value: k.value, onchange: (e) => set(e.target.value) }));
    }));
  }
}

function files() {
  const remove = (map, n) => el('button', { type: 'button', className: 'x', title: 'Remove', onclick: () => { map.delete(n); changed(); } }, '×');
  const use = (label, onclick) => el('button', { type: 'button', className: 'btn quiet', onclick }, label);
  $('picture-list').replaceChildren(...[...pictures].map(([n, f]) => el('li', {}, el('img', { src: f.url, alt: '' }),
    input(n, (to) => rename(n, to), { 'aria-label': 'Name of the picture' }),
    use('Show on screen', () => {
      chosen = part('picture', { picture: n, x: 280, y: 160 });
      project.parts.push(chosen);
      code = null; show('parts'); changed();
    }), remove(pictures, n))));
  $('font-list').replaceChildren(...[...fonts].map(([n]) => el('li', {}, el('span', {}, n), use('Use for all words', () => {
    const all = (list) => { for (const p of list) { if ('font' in p) p.font = n; all(p.children ?? []); } };
    all(project.parts); changed();
  }), remove(fonts, n))));
  $('sound-list').replaceChildren(...PRESSES.map(([press, label, ms]) => el('li', {}, el('span', {}, `${label} (up to ${ms} ms)`),
    el('label', { className: 'btn quiet' }, sounds.has(press) ? 'Change' : 'Choose', el('input', { type: 'file', accept: 'audio/*', hidden: true, onchange: async (e) => {
      const file = e.target.files[0];
      e.target.value = '';
      if (!file) return;
      try { await addSound(press, await dataUrl(file)); } catch { say(`This browser can’t read ${file.name} as a sound.`, true); return; }
      play(press); changed();
    } })),
    ...(sounds.has(press) ? [use('Play', () => play(press)), remove(sounds, press)] : []))));
}

// A picture's name is what a part asks for, so the parts follow it.
function rename(from, to) {
  to = to.replace(/["\\\n]/g, '').trim();
  if (!to || to === from) { files(); return; }
  if (pictures.has(to)) { say(`There’s already a picture called ${to}.`, true); files(); return; }
  const entries = [...pictures].map(([n, f]) => [n === from ? to : n, f]);
  pictures.clear();
  for (const [n, f] of entries) pictures.set(n, f);
  const follow = (list) => { for (const p of list) { if (p.picture === from) p.picture = to; follow(p.children ?? []); } };
  follow(project.parts);
  changed();
}

function panels() {
  $('parts-on').hidden = code !== null;
  $('parts-off').hidden = code === null;
  if (code === null) { tree(); props(); }
  settings(); files();
  let names = $('colour-names');
  if (!names) document.body.append(names = el('datalist', { id: 'colour-names' }));
  names.replaceChildren(...project.knobs.filter((k) => k.kind === 'color').map((k) => el('option', { value: k.id })));
}

// ---- moving parts on the screen ----
const fixed = (v) => /^\s*-?\d+\s*$/.test(String(v));
// The room a part takes, when its numbers are plain numbers. Formulas cannot be dragged.
function room(p) {
  if (!p || !project.parts.includes(p) || !fixed(p.x) || !fixed(p.y)) return null;
  const n = (v, d) => fixed(v) ? +v : d, x = +p.x, y = +p.y;
  if (p.type === 'circle') return { x: x - n(p.r, 20), y: y - n(p.r, 20), w: n(p.r, 20) * 2, h: n(p.r, 20) * 2, size: ['r'] };
  if (p.type === 'text') { const w = n(p.w, 200), size = n(p.size, 24), side = { LEFT: 0, CENTER: .5, RIGHT: 1 }[p.align] ?? 0; return { x: x - w * side, y: y - size, w, h: size * 1.3, size: ['w'] }; }
  if (p.type === 'cube') return { x: x - n(p.r, 150), y: y - n(p.r, 150), w: n(p.r, 150) * 2, h: n(p.r, 150) * 2, size: [] };
  if (p.type === 'scatter') return { x: x - n(p.w, 40), y: y - n(p.h, 30), w: n(p.w, 40) * 2, h: n(p.h, 30) * 2, size: ['w', 'h'] };
  if (p.type === 'line' || p.type === 'trail') return { x: Math.min(x, n(p.x1, x)), y: Math.min(y, n(p.y1, y)), w: Math.max(8, Math.abs(n(p.x1, x) - x)), h: Math.max(8, Math.abs(n(p.y1, y) - y)), size: ['x1', 'y1'] };
  if (p.type === 'repeat') {
    // All the rows it shows, so a drag from any of them takes hold.
    const most = n(p.max, 5), dx = Math.abs(n(p.dx, 100)), dy = Math.abs(n(p.dy, 40));
    if (p.mode === 'list') return { x: x - 10, y: y - 10, w: Math.min(720 - x, 420), h: Math.max(30, dy * most), size: [] };
    if (p.mode === 'grid') return { x: x - 4, y: y - 4, w: Math.max(40, dx * n(p.cols, 4)), h: Math.max(30, dy * most), size: [] };
    const w = Math.max(40, dx * (p.mode === 'row' ? most : 6));
    return { x: x - w / 2, y: y - 70, w, h: 170, size: [] };
  }
  return { x, y, w: n(p.w, 40), h: n(p.h, 40), size: fixed(p.w) && fixed(p.h) ? ['w', 'h'] : [] };
}

function frameShow() {
  const r = code === null && tab === 'parts' ? room(chosen) : null, box = $('frame');
  box.hidden = !r;
  if (!r) return;
  const canvas = $('screen'), k = canvas.clientWidth / 720;
  Object.assign(box.style, { left: `${canvas.offsetLeft + r.x * k}px`, top: `${canvas.offsetTop + r.y * k}px`, width: `${r.w * k}px`, height: `${r.h * k}px` });
  box.firstElementChild.hidden = !r.size.length;
}

$('screen').addEventListener('pointerdown', (event) => {
  if (code !== null || tab !== 'parts') return;
  const canvas = $('screen'), k = 720 / canvas.clientWidth, at = (e) => [e.offsetX * k, e.offsetY * k];
  const [x, y] = at(event);
  const inside = (r, margin = 0) => r && x >= r.x - margin && y >= r.y - margin && x <= r.x + r.w + margin && y <= r.y + r.h + margin;
  const now = room(chosen);
  const sizing = now && now.size.length && Math.hypot(x - now.x - now.w, y - now.y - now.h) < 24;
  if (!sizing && !inside(now)) {
    // The topmost one under the pointer, leaving a background for last.
    // Only what this screen shows: the buttons pressed say which screen it is.
    const deep = pressed.filter((k) => k === 'a').length, seen = { home: !deep, inside: deep > 0, games: deep >= 3, lists: deep > 0 && deep < 3 };
    const hit = [...project.parts].reverse().find((p) => { const r = room(p); return r && (seen[p.show] ?? true) && inside(r) && !(r.w >= 720 && r.h >= 180); });
    if (!hit) {
      const up = (e) => { const [x2, y2] = at(e); if (Math.hypot(x2 - x, y2 - y) > 20) say('This part is positioned by a formula. Change its numbers under Parts.'); };
      canvas.addEventListener('pointerup', up, { once: true });
      return;
    }
    chosen = hit; panels(); frameShow();
  }
  const p = chosen, start = { ...p }, size = now?.size ?? [];
  canvas.setPointerCapture(event.pointerId);
  const move = (e) => {
    const [x2, y2] = at(e), dx = Math.round(x2 - x), dy = Math.round(y2 - y);
    if (sizing) {
      if (p.type === 'circle') p.r = Math.max(2, +start.r + dx);
      else for (const key of size) p[key] = key === 'w' || key === 'h' ? Math.max(4, +start[key] + dx * (key === 'w') + dy * (key === 'h')) : +start[key] + (key === 'x1' ? dx : dy);
    } else {
      p.x = +start.x + dx; p.y = +start.y + dy;
      if ((p.type === 'line' || p.type === 'trail') && fixed(start.x1) && fixed(start.y1)) { p.x1 = +start.x1 + dx; p.y1 = +start.y1 + dy; }
    }
    frameShow();
  };
  const up = () => { canvas.removeEventListener('pointermove', move); canvas.removeEventListener('pointerup', up); changed(); };
  canvas.addEventListener('pointermove', move);
  canvas.addEventListener('pointerup', up);
});

// ---- wiring ----
function show(which) {
  tab = which;
  for (const b of document.querySelectorAll('[data-tab]')) b.setAttribute('aria-selected', b.dataset.tab === which);
  for (const p of document.querySelectorAll('[data-pane]')) p.hidden = p.dataset.pane !== which;
  frameShow();
}
// The handheld is played, not read (site.css). Safari can start a selection beside it, so none starts while it is held.
let holding = false;
for (const part of document.querySelectorAll('.stage, .mk-view .base')) {
  part.addEventListener('pointerdown', () => { holding = true; });
  part.addEventListener('contextmenu', (e) => e.preventDefault());
}
for (const n of ['pointerup', 'pointercancel']) addEventListener(n, () => { holding = false; }, true);
document.addEventListener('selectstart', (e) => { if (holding) e.preventDefault(); });
for (const b of document.querySelectorAll('[data-tab]')) b.addEventListener('click', () => show(b.dataset.tab));
// The D-pad and the face buttons answer as they go down (pad.js). The keyboard only clicks them.
for (const c of document.querySelectorAll('.mk-view .dpad, .mk-view .faces'))
  birdPad(c, (name, down) => { if (down) key(name); }, (name) => ['up', 'down', 'left', 'right'].includes(name));
for (const b of document.querySelectorAll('[data-key]')) b.addEventListener('click', (e) => { if (!e.detail || b.closest('.more-keys')) key(b.dataset.key); });
for (const b of document.querySelectorAll('[data-go]')) b.addEventListener('click', () => { pressed = b.dataset.go ? b.dataset.go.split(',') : []; build(); });
const KEYS = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', Enter: 'a', Backspace: 'b', x: 'x', y: 'y' };
$('screen').addEventListener('keydown', (e) => { if (KEYS[e.key]) { e.preventDefault(); key(KEYS[e.key]); } });
addEventListener('resize', frameShow);

$('start').append(el('option', { value: '' }, 'choose…'), ...Object.entries(TEMPLATES).map(([id, t]) => el('option', { value: id }, t.label)));
$('start').addEventListener('change', () => {
  const t = TEMPLATES[$('start').value];
  $('start').value = '';
  if (!t) return;
  project = t.make(); code = null; chosen = null; pressed = [];
  $('name').value = project.name;
  changed(); // Undo brings back what was there
});
$('add-type').append(...Object.entries(PARTS).map(([id, p]) => el('option', { value: id }, p.label)));
$('add').addEventListener('click', () => {
  const type = $('add-type').value, p = part(type);
  const holder = chosen?.children ? chosen : project.parts.find((r) => r.children?.includes(chosen));
  if (holder && type !== 'repeat' && type !== 'cube') {
    for (const k of ['x', 'y', 'x1', 'y1', 'x2', 'y2', 'x3', 'y3']) if (k in p) p[k] = Math.round(p[k] / 6);
    if (type === 'text') p.content = 'rowName(i)';
    holder.children.push(p);
  } else project.parts.push(p);
  if (type === 'picture' && pictures.size === 1) p.picture = [...pictures.keys()][0];
  chosen = p;
  changed();
});
for (const b of document.querySelectorAll('[data-add-knob]')) b.addEventListener('click', () => {
  const color = b.dataset.addKnob === 'color', id = `${color ? 'color' : 'number'}${project.knobs.length + 1}`;
  project.knobs.push(color ? { id, kind: 'color', label: 'A color', value: '#e0563f' } : { id, kind: 'int', label: 'A number', value: 100, min: 0, max: 720 });
  changed();
});
$('add-value').addEventListener('click', () => { project.values.push({ id: `value${project.values.length + 1}`, formula: '0', glide: '' }); changed(); });
$('code').addEventListener('input', () => {
  code = $('code').value;
  panels();
  clearTimeout(timer);
  timer = setTimeout(() => changed(false), 600); // a pause makes a step Undo can go back to
});
$('back-to-parts').addEventListener('click', () => { code = null; changed(); });
$('undo').addEventListener('click', () => {
  const last = undo.pop();
  if (!last) return;
  ({ project, code } = JSON.parse(last.json));
  for (const [map, was] of [[pictures, last.pictures], [fonts, last.fonts], [sounds, last.sounds]]) { map.clear(); for (const [k, v] of was) map.set(k, v); }
  before = last; chosen = null; $('name').value = project.name;
  if (code !== null) $('code').value = code;
  panels(); frameShow(); build();
});
$('pictures').addEventListener('change', async (e) => {
  let wrong = '';
  for (const file of e.target.files) {
    try { await addPicture(file.name.replace(/\.[^.]*$/, '').replace(/["\\]/g, ''), await dataUrl(file)); } catch { wrong = `${file.name} is not a picture this browser reads.`; }
  }
  e.target.value = '';
  changed();
  if (wrong) setTimeout(() => say(wrong, true), 700);
});
$('fonts').addEventListener('change', async (e) => {
  let wrong = '';
  for (const file of e.target.files) {
    try { await addFont(file.name.replace(/\.[^.]*$/, '').replace(/["\\]/g, ''), await dataUrl(file)); } catch { wrong = `${file.name} is not a font this browser reads.`; }
  }
  e.target.value = '';
  changed();
  if (wrong) setTimeout(() => say(wrong, true), 700);
});
$('save').addEventListener('click', () => download(`${project.name.replace(/[^\w -]/g, '') || 'theme'}.json`, JSON.stringify(saved()), 'application/json'));
$('open').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  try { await open(JSON.parse(await file.text())); } catch { say(`${file.name} isn’t a theme file from this page.`, true); return; }
  pressed = []; $('code').value = code ?? ''; $('name').value = project.name;
  changed();
});
$('card').addEventListener('click', () => {
  if (!made?.fits) { say('Fix the problem shown here first.', true); return; }
  download('theme-for-the-card.zip', zip([['Bird/app-files/wren/theme.bird', made.theme], ['Bird/app-files/wren/start.bird', made.start], ...[...sounds].map(([press, s]) => [`Bird/app-files/wren/sounds/${press}.wav`, s.data])]), 'application/zip');
  $('card-help').showModal();
});
$('name').addEventListener('change', () => { project.name = $('name').value.slice(0, 60) || 'My theme'; changed(); });
addEventListener('beforeunload', (e) => { if (unkept) e.preventDefault(); });
$('soon-close').addEventListener('click', () => { $('soon').hidden = true; try { localStorage.setItem('birdos-soon', 'closed'); } catch { /* no storage */ } });
try { $('soon').hidden = localStorage.getItem('birdos-soon') === 'closed'; } catch { /* no storage */ }

await document.fonts.load('20px plumage-own');
try {
  const kept = localStorage.getItem(KEPT);
  if (kept) await open(JSON.parse(kept));
} catch { /* start afresh */ }
if (code !== null) $('code').value = code;
before = snapshot();
$('name').value = project.name;
show('parts');
panels();
build();
