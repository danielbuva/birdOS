// SPDX-License-Identifier: GPL-2.0-or-later
// A theme made in the editor is a list of parts. This writes such a list out as the
// small program the menu runs (tools/theme-script/compile.js). It has no imports, so
// the page and Node both use it. Every number in a part may be a formula.

export const SHOWS = [['always', 'Always'], ['home', 'On the first screen'], ['inside', 'After opening something'], ['lists', 'In lists without games'], ['games', 'In game lists']];
const WHEN = { always: '', home: 'home', inside: '!home', lists: '!home && !games', games: 'games' };

// Names the written program uses itself, which a colour or a value cannot take.
export const TAKEN = ['n', 'sel', 'home', 'games', 'name', 'arrived', 'i', 'lit', 'cx', 'cy', 'W', 'H', 'columns', 'frame', 'init'];

const F = (key, label, value, kind = 'number', more = {}) => ({ key, label, value, kind, ...more });
const place = (x, y, w, h) => [F('x', 'Left', x), F('y', 'Top', y), F('w', 'Width', w), F('h', 'Height', h)];
const turned = () => F('angle', 'Turned, degrees', 0);
const leaning = () => F('tilt', 'Leans back on one side, points', 0);
const letters = (size) => [F('font', 'Letters', 'Nunito', 'font'), F('size', 'Size', size, 'fixed', { min: 6, max: 120 })];

// What each part offers. kind: number (may be a formula), color, content, font, fixed, pick, words.
export const PARTS = {
  box: { label: 'Box', fields: [...place(60, 60, 200, 100), F('color', 'Colour', '#ffffff', 'color'), F('radius', 'Round corners', 16), turned()] },
  gradient: { label: 'Fading colour', fields: [...place(0, 0, 720, 480), F('color', 'Top colour', '#20304a', 'color'), F('color2', 'Bottom colour', '#0a0d14', 'color')] },
  circle: { label: 'Circle', fields: [F('x', 'Middle, across', 360), F('y', 'Middle, down', 240), F('r', 'Radius', 40), F('color', 'Colour', '#ffd34d', 'color')] },
  line: { label: 'Line', fields: [F('x', 'From, across', 60), F('y', 'From, down', 240), F('x1', 'To, across', 660), F('y1', 'To, down', 240), F('width', 'Thickness', 3), F('color', 'Colour', '#ffffff', 'color')] },
  shape: { label: 'Four corners', fields: [F('x', 'Corner 1, across', 300), F('y', 'Corner 1, down', 100), F('x1', 'Corner 2, across', 420), F('y1', 'Corner 2, down', 120), F('x2', 'Corner 3, across', 440), F('y2', 'Corner 3, down', 220), F('x3', 'Corner 4, across', 280), F('y3', 'Corner 4, down', 200), F('color', 'Colour', '#6b4fd8', 'color')] },
  text: { label: 'Words', fields: [F('content', 'Says', '"Hello"', 'content'), F('x', 'Across', 360), F('y', 'Line it stands on', 80), F('w', 'Widest', 400), ...letters(28), F('align', 'Lined up', 'CENTER', 'pick', { options: [['LEFT', 'From the left'], ['CENTER', 'Middle'], ['RIGHT', 'To the right']] }), F('color', 'Colour', '#ffffff', 'color'), turned()] },
  picture: { label: 'Your picture', fields: [F('picture', 'Picture', '', 'picture'), ...place(280, 160, 160, 160), F('alpha', 'Solid, 0 to 256', 256), turned(), leaning()] },
  cover: { label: "Game's picture", fields: [...place(470, 100, 210, 260), F('row', 'Of which row', 'sel'), F('fit', 'Fit', 'CONTAIN', 'pick', { options: [['CONTAIN', 'All of it'], ['COVER', 'Fill the space'], ['STRETCH', 'Stretched']] }), F('radius', 'Round corners', 12), turned(), leaning()] },
  cube: { label: 'Turning cube', fields: [F('x', 'Middle, across', 360), F('y', 'Middle, down', 228), F('r', 'Size', 150), F('turn', 'Turning time, ms', 300), F('sway', 'Idle sway', 40), F('color', 'Glass', '#6b4fd8', 'color'), F('color2', 'Edges', '#c9bcff', 'color'), F('color3', 'Letters', '#ffffff', 'color')] },
  trail: { label: 'Stroke of characters', fields: [F('x', 'From, across', 360), F('y', 'From, down', 420), F('x1', 'To, across', 360), F('y1', 'To, down', 140), F('chars', 'Characters (empty: follow the slope)', '', 'words'), F('grown', 'Drawn so far, 0 to 256', 256), ...letters(18), F('color', 'Colour', '#b08050', 'color')] },
  scatter: { label: 'Cloud of characters', fields: [F('x', 'Middle, across', 360), F('y', 'Middle, down', 150), F('w', 'Half as wide', 60), F('h', 'Half as high', 30), F('count', 'How many', 60), F('chars', 'Characters', '@&', 'words'), F('seed', 'Which scatter', 1), ...letters(18), F('color', 'Colour', '#5fbf5f', 'color'), F('color2', 'Second colour', '#b8e06a', 'color'), F('share2', 'Second, in 100', 30), F('color3', 'Third colour', '#ff9ac0', 'color'), F('share3', 'Third, in 100', 8)] },
  repeat: {
    label: 'One for each row (the menu)', children: true, fields: [
      F('mode', 'Laid out', 'list', 'pick', { options: [['list', 'Downwards, scrolling'], ['row', 'Across, chosen one stays put'], ['spread', 'Across, all of them, centred'], ['grid', 'Grid with pages'], ['times', 'A set number (decoration, or placed by formula)']] }),
      F('x', 'Across', 60), F('y', 'Down', 90), F('dx', 'Step across', 140), F('dy', 'Step down', 48), F('max', 'Most on screen', 7), F('cols', 'Grid columns', 4),
      F('times', 'How many (set number only)', 'n'), F('glide', 'Scrolling time, ms', 0),
      F('buttons', 'D-pad', 'auto', 'pick', { options: [['auto', 'As laid out'], ['updown', 'Up and Down'], ['leftright', 'Left and Right'], ['none', 'Does not move the choice']] }),
    ],
  },
};

export function part(type, props = {}) {
  const base = { type, show: 'always' };
  for (const f of PARTS[type].fields) base[f.key] = f.value;
  if (PARTS[type].children) { base.children = []; base.each = []; }
  return { ...base, ...props };
}

const quoted = (s) => `"${String(s).replace(/["\\\n]/g, '')}"`;

const HELPERS = {
  glyph: `fn glyph(f, s, x, y, color) { text(f, s, x, y, color, 80, CENTER); }`,
  trail: `fn trail(f, x0, y0, x1, y1, shown, color, chars) {
  var steps = max(abs(x1 - x0) / 10, abs(y1 - y0) / 14) + 1;
  for (var i = 0; i <= steps * clamp(shown, 0, 256) / 256; i++) {
    var x = x0 + (x1 - x0) * i / steps, y = y0 + (y1 - y0) * i / steps;
    var c = "|";
    if (length(chars)) c = charOf(chars, i % length(chars));
    else if (abs(x1 - x0) > abs(y1 - y0) * 2) c = "~";
    else if (abs(x1 - x0) * 2 > abs(y1 - y0)) c = x1 > x0 == y1 < y0 ? "/" : "\\\\";
    glyph(f, c, x + random(i * 31 + x1) % 5 - 2, y, color);
  }
}`,
  scatter: `fn scatter(f, cx, cy, rx, ry, many, chars, seed, c1, c2, s2, c3, s3) {
  var k = length(chars);
  if (k == 0 || rx <= 0 || ry <= 0) return 0;
  for (var i = 0; i < min(many, 400); i++) {
    var r = random(seed * 977 + i), q = random(seed * 331 + i * 7);
    var x = r % (rx * 2 + 1) - rx, y = q % (ry * 2 + 1) - ry;
    var ex = x * 64 / rx, ey = y * 64 / ry;
    if (ex * ex + ey * ey > 4096) continue;
    var share = (r >> 7) % 100;
    var color = share < s3 ? c3 : share < s3 + s2 ? c2 : c1;
    glyph(f, charOf(chars, (r >> 3) % k), cx + x, cy + y, color);
  }
}`,
  cube: `var cb_x[8], cb_y[8];
fn cb_turn(mx, my, size, yaw, pitch) {
  var sa = sin(yaw), ca = cos(yaw), sb = sin(pitch), cb = cos(pitch);
  for (var i = 0; i < 8; i++) {
    var x = (i & 1) ? size : -size;
    var y = (i & 2) ? size : -size;
    var z = (i & 4) ? size : -size;
    var x2 = (x * ca + z * sa) / 1024, z2 = (z * ca - x * sa) / 1024;
    var y2 = (y * cb - z2 * sb) / 1024, z3 = (z2 * cb + y * sb) / 1024;
    var far = max(100, 700 + z3);
    cb_x[i] = mx + x2 * 620 / far;
    cb_y[i] = my + y2 * 620 / far;
  }
}
fn cb_atx(a, b, c, d, u, v) {
  var top = cb_x[a] + (cb_x[b] - cb_x[a]) * u / 256, low = cb_x[c] + (cb_x[d] - cb_x[c]) * u / 256;
  return top + (low - top) * v / 256;
}
fn cb_aty(a, b, c, d, u, v) {
  var top = cb_y[a] + (cb_y[b] - cb_y[a]) * u / 256, low = cb_y[c] + (cb_y[d] - cb_y[c]) * u / 256;
  return top + (low - top) * v / 256;
}
fn cb_word(a, b, c, d, word, ink) {
  var n = min(length(word), 9);
  if (n == 0) return 0;
  var cell = min(220 / (n * 6), 9);
  var x0 = 128 - n * 6 * cell / 2, y0 = 128 - 7 * cell / 2;
  for (var i = 0; i < n; i++) {
    var ch = charAt(word, i);
    for (var row = 0; row < 7; row++) {
      var bits = dots(ch, row);
      for (var col = 0; col < 5; col++) {
        if (bits & (16 >> col)) {
          var u = x0 + (i * 6 + col) * cell, v = y0 + row * cell, s = cell - 1;
          quad(cb_atx(a,b,c,d,u,v), cb_aty(a,b,c,d,u,v), cb_atx(a,b,c,d,u+s,v), cb_aty(a,b,c,d,u+s,v),
               cb_atx(a,b,c,d,u+s,v+s), cb_aty(a,b,c,d,u+s,v+s), cb_atx(a,b,c,d,u,v+s), cb_aty(a,b,c,d,u,v+s), ink);
        }
      }
    }
  }
}
fn cb_face(a, b, c, d, row, glass, edge, ink) {
  var turned = (cb_x[b] - cb_x[a]) * (cb_y[c] - cb_y[a]) - (cb_y[b] - cb_y[a]) * (cb_x[c] - cb_x[a]);
  if (turned <= 0) return 0;
  quad(cb_x[a], cb_y[a], cb_x[b], cb_y[b], cb_x[d], cb_y[d], cb_x[c], cb_y[c], alpha(glass, clamp(70 + turned / 700, 70, 190)));
  line(cb_x[a], cb_y[a], cb_x[b], cb_y[b], 3, edge);
  line(cb_x[b], cb_y[b], cb_x[d], cb_y[d], 3, edge);
  line(cb_x[d], cb_y[d], cb_x[c], cb_y[c], 3, edge);
  line(cb_x[c], cb_y[c], cb_x[a], cb_y[a], 3, edge);
  if (row >= 0) cb_word(a, b, c, d, rowName(row), ink);
}`,
};

// The program for a project, and for each of its lines the part it came from.
export function write(project) {
  const out = [], from = [], uses = new Set();
  let slot = 0, at = null;
  const line = (text) => { for (const l of text.split('\n')) { out.push(l); from.push(at); } };
  const gliding = (expr, ms) => {
    if (!ms || ms === '0') return `(${expr})`;
    if (slot >= 64) throw new Error('more than 64 things glide at once');
    return `ease(${slot++}, ${expr}, ${ms})`;
  };

  // One part. dx and dy are the corner of the cell it is in, or empty.
  function emit(p, pad, cell) {
    at = p;
    const kind = PARTS[p.type];
    if (!kind) return;
    const v = (key) => { const text = String(p[key] ?? '').trim(); return text === '' ? '0' : text; };
    const num = (key) => cell ? `(${v(key)})` : gliding(v(key), p.glides?.[key]);
    const X = (key) => cell ? `cx + ${num(key)}` : num(key);
    const Y = (key) => cell ? `cy + ${num(key)}` : num(key);
    const face = () => `font(${quoted(p.font || 'Nunito')}, ${Math.max(6, Math.min(120, parseInt(p.size, 10) || 18))})`;
    const when = WHEN[p.show] ?? p.show;
    if (when) { line(`${pad}if (${when}) {`); pad += '  '; }
    // Turned or leaning, it is drawn from its corners: named once, so a gliding number stays one.
    const angle = PARTS[p.type].fields.some((f) => f.key === 'angle') ? v('angle') : '0';
    const lean = PARTS[p.type].fields.some((f) => f.key === 'tilt') ? v('tilt') : '0';
    const placed = angle !== '0' || lean !== '0';
    let bx, by, bw, bh;
    if (placed) {
      line(`${pad}{`);
      pad += '  ';
      line(`${pad}var bx = ${X('x')}, by = ${Y('y')};`);
      bx = 'bx', by = 'by';
      if (p.type !== 'text') {
        line(`${pad}var bw = ${num('w')}, bh = ${num('h')};`);
        bw = 'bw', bh = 'bh';
        if (angle !== '0') line(`${pad}turn(bx + bw / 2, by + bh / 2, (${angle}) * 1024 / 360);`);
      } else if (angle !== '0') line(`${pad}turn(bx, by, (${angle}) * 1024 / 360);`);
    }
    const left = () => bx ?? X('x'), top = () => by ?? Y('y'), wide = () => bw ?? num('w'), high = () => bh ?? num('h');
    let corners = '';
    if (lean !== '0') {
      line(`${pad}var far = max(${lean}, 0), near = max(-(${lean}), 0);`);
      corners = 'bx, by + near, bx + bw, by + far, bx + bw, by + bh - far, bx, by + bh - near';
    }
    switch (p.type) {
      case 'box': line(`${pad}fill(${left()}, ${top()}, ${wide()}, ${high()}, ${v('color')}, ${num('radius')});`); break;
      case 'gradient': line(`${pad}gradient(${X('x')}, ${Y('y')}, ${num('w')}, ${num('h')}, ${v('color')}, ${v('color2')});`); break;
      case 'circle': line(`${pad}circle(${X('x')}, ${Y('y')}, ${num('r')}, ${v('color')});`); break;
      case 'line': line(`${pad}line(${X('x')}, ${Y('y')}, ${X('x1')}, ${Y('y1')}, ${num('width')}, ${v('color')});`); break;
      case 'shape': line(`${pad}quad(${X('x')}, ${Y('y')}, ${X('x1')}, ${Y('y1')}, ${X('x2')}, ${Y('y2')}, ${X('x3')}, ${Y('y3')}, ${v('color')});`); break;
      case 'text': {
        const content = v('content');
        if (content === 'clock') {
          line(`${pad}{`);
          line(`${pad}  var tf = ${face()}, tm = minute(), tw = textWidth(tf, "00:00");`);
          line(`${pad}  var tx = ${left()} - tw * ${v('align')} / 2;`);
          line(`${pad}  text(tf, number(hour()), tx + tw * 2 / 5, ${top()}, ${v('color')}, 200, RIGHT);`);
          line(`${pad}  text(tf, ":", tx + tw / 2, ${top()}, ${v('color')}, 40, CENTER);`);
          line(`${pad}  text(tf, number(tm / 10), tx + tw * 3 / 5, ${top()}, ${v('color')}, 40, LEFT);`);
          line(`${pad}  text(tf, number(tm % 10), tx + tw * 4 / 5, ${top()}, ${v('color')}, 40, LEFT);`);
          line(`${pad}}`);
        } else line(`${pad}text(${face()}, ${content}, ${left()}, ${top()}, ${v('color')}, ${num('w')}, ${v('align')});`);
      } break;
      case 'picture': if (p.picture) {
        const which = p.picture === 'row' ? `rowPicture(${cell ? 'i' : 'sel'})` : `pic(${quoted(p.picture)})`;
        if (corners) line(`${pad}pictureCorners(${which}, ${corners}, ${v('alpha')});`);
        else line(`${pad}pictureSized(${which}, ${left()}, ${top()}, ${wide()}, ${high()}, ${v('alpha')});`);
      } break;
      case 'cover':
        if (corners) line(`${pad}gameCorners(${v('row')}, ${wide()}, ${high()}, ${corners});`);
        else line(`${pad}gamePicture(${v('row')}, ${left()}, ${top()}, ${wide()}, ${high()}, ${v('fit')}, ${num('radius')});`);
        break;
      case 'trail':
        uses.add('glyph').add('trail');
        line(`${pad}trail(${face()}, ${X('x')}, ${Y('y')}, ${X('x1')}, ${Y('y1')}, ${num('grown')}, ${v('color')}, ${quoted(p.chars)});`);
        break;
      case 'scatter':
        uses.add('glyph').add('scatter');
        line(`${pad}scatter(${face()}, ${X('x')}, ${Y('y')}, ${num('w')}, ${num('h')}, ${num('count')}, ${quoted(p.chars)}, ${v('seed')}, ${v('color')}, ${v('color2')}, ${v('share2')}, ${v('color3')}, ${v('share3')});`);
        break;
      case 'cube': {
        uses.add('cube');
        const colors = `${v('color')}, ${v('color2')}, ${v('color3')}`;
        line(`${pad}if (n) {`);
        line(`${pad}  columns = 1;`);
        line(`${pad}  var yaw = ${gliding('sel * 256', v('turn'))};`);
        line(`${pad}  wake(33);`);
        line(`${pad}  cb_turn(${X('x')}, ${Y('y')}, ${num('r')}, sin(time() / 6) * ${v('sway')} / 1024 - yaw, -70 + sin(time() / 9) * ${v('sway')} / 2048);`);
        line(`${pad}  var near = (yaw + 128) >> 8;`);
        line(`${pad}  for (var k = -1; k <= 2; k++) {`);
        line(`${pad}    var side = (near + k) & 3, row = ((near + k) % n + n) % n;`);
        line(`${pad}    if (side == 0) cb_face(0, 1, 2, 3, row, ${colors});`);
        line(`${pad}    if (side == 1) cb_face(1, 5, 3, 7, row, ${colors});`);
        line(`${pad}    if (side == 2) cb_face(5, 4, 7, 6, row, ${colors});`);
        line(`${pad}    if (side == 3) cb_face(4, 0, 6, 2, row, ${colors});`);
        line(`${pad}  }`);
        line(`${pad}  cb_face(4, 5, 0, 1, -1, ${colors});`);
        line(`${pad}}`);
      } break;
      case 'repeat': repeat(p, pad, v); break;
      default: break;
    }
    if (placed) {
      if (angle !== '0') line(`${pad}turn(0, 0, 0);`);
      pad = pad.slice(2);
      line(`${pad}}`);
    }
    at = p;
    if (when) line(`${pad.slice(2)}}`);
  }

  function repeat(p, pad, v) {
    const mode = p.mode, buttons = p.buttons === 'auto' ? { list: 'updown', row: 'leftright', spread: 'leftright', grid: 'grid', times: 'none' }[mode] : p.buttons;
    const max = `max(1, ${v('max')})`, cols = `max(1, ${v('cols')})`, ms = v('glide');
    if (buttons !== 'none') line(`${pad}columns = ${buttons === 'updown' ? 0 : buttons === 'leftright' ? 1 : cols};`);
    line(`${pad}{`);
    const inner = `${pad}  `;
    let head, cx, cy;
    if (mode === 'list') {
      line(`${inner}var most = ${max}, first = clamp(sel - most / 2, 0, max(0, n - most));`);
      line(`${inner}var scroll = ${gliding('first * 256', ms)};`);
      head = 'for (var i = scroll >> 8; i < min(n, ((scroll + 255) >> 8) + most); i++)';
      cx = v('x'); cy = `${v('y')} + (i * 256 - scroll) * ${v('dy')} / 256`;
    } else if (mode === 'row') {
      line(`${inner}var most = ${max}, scroll = ${gliding('sel * 256', ms)};`);
      head = 'for (var i = max(0, sel - most); i < min(n, sel + most + 1); i++)';
      cx = `${v('x')} + (i * 256 - scroll) * ${v('dx')} / 256`; cy = v('y');
    } else if (mode === 'spread') {
      line(`${inner}var left = ${v('x')} - (n - 1) * ${v('dx')} / 2;`);
      head = 'for (var i = 0; i < n; i++)';
      cx = `left + i * ${v('dx')}`; cy = v('y');
    } else if (mode === 'grid') {
      line(`${inner}var cols = ${cols}, many = cols * ${max}, first = sel - sel % many;`);
      head = 'for (var i = first; i < min(n, first + many); i++)';
      cx = `${v('x')} + (i - first) % cols * ${v('dx')}`; cy = `${v('y')} + (i - first) / cols * ${v('dy')}`;
    } else {
      head = `for (var i = 0; i < min(400, ${v('times')}); i++)`;
      cx = `${v('x')} + i * ${v('dx')}`; cy = `${v('y')} + i * ${v('dy')}`;
    }
    line(`${inner}${head} {`);
    line(`${inner}  var lit = i == sel, cx = ${cx}, cy = ${cy};`);
    for (const value of p.each ?? []) if (value.id) line(`${inner}  var ${value.id} = ${value.formula || 0};`);
    for (const child of p.children ?? []) if (child.type !== 'repeat' && child.type !== 'cube') emit(child, `${inner}  `, true);
    at = p;
    line(`${inner}}`);
    line(`${pad}}`);
  }

  at = null;
  const body = [], bodyFrom = [];
  // The parts first: they say which helpers the program needs.
  for (const p of project.parts) emit(p, '  ', false);
  body.push(...out.splice(0)); bodyFrom.push(...from.splice(0));

  at = null;
  line(`// ${String(project.name || 'My theme').replace(/[\r\n]/g, ' ')}`);
  for (const k of project.knobs ?? []) {
    if (k.kind === 'color') line(`tune color ${k.id} = ${k.value} ${quoted(k.label || k.id)};`);
    else line(`tune int ${k.id} = ${k.value | 0} [${k.min | 0}, ${k.max | 0}] ${quoted(k.label || k.id)};`);
  }
  line('var since, last;');
  for (const h of ['glyph', 'trail', 'scatter', 'cube']) if (uses.has(h)) line(HELPERS[h]);
  line('fn frame() {');
  line('  var n = count(), sel = selected(), home = atHome(), games = kind() == GAMES, name = rowName(sel);');
  line('  if (place() != last) { last = place(); since = time(); }');
  line('  var arrived = time() - since;');
  // What moves by the clock asks to be drawn again.
  const asked = JSON.stringify(project.parts) + JSON.stringify(project.values ?? []);
  if (/\barrived\b/.test(asked)) line('  if (arrived < 2000) wake(16);');
  if (/\btime\(/.test(asked)) line('  wake(33);');
  for (const value of project.values ?? []) if (value.id) line(`  var ${value.id} = ${gliding(value.formula || '0', value.glide)};`);
  for (let i = 0; i < body.length; i++) { out.push(body[i]); from.push(bodyFrom[i]); }
  at = null;
  line('}');
  return { source: out.join('\n') + '\n', from };
}
