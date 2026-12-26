// SPDX-License-Identifier: GPL-2.0-or-later
// Turns a theme written as a small program into the numbers our machine runs
// (launcher/plumage/script.h, docs/THEME_EDITOR.md). Runs in a page and in Node.
// What it writes is data: the machine checks every word again when it loads it.

const OP = Object.fromEntries(['PUSH', 'WIDE', 'LOADG', 'STOREG', 'LOADL', 'STOREL', 'LOADX', 'STOREX', 'ADD', 'SUB', 'MUL', 'DIV', 'MOD', 'NEG', 'NOT', 'INV', 'AND', 'OR', 'XOR', 'SHL', 'SHR', 'EQ', 'NE', 'LT', 'LE', 'GT', 'GE', 'JMP', 'JZ', 'CALL', 'ENTER', 'RET', 'POP', 'SYS'].map((n, i) => [n, i + 1]));

// name, arguments, the values left out calls get. The order is script.h's enum.
export const BUILTINS = [
  ['fill', 'x y w h color radius', [0]], ['gradient', 'x y w h top bottom'], ['circle', 'x y r color'], ['triangle', 'x0 y0 x1 y1 x2 y2 color'],
  ['quad', 'x0 y0 x1 y1 x2 y2 x3 y3 color'], ['line', 'x0 y0 x1 y1 width color'], ['picture', 'pic x y alpha', [256]], ['pictureSized', 'pic x y w h alpha', [256]],
  ['pictureWidth', 'pic'], ['pictureHeight', 'pic'], ['text', 'font string x y color width align', [0, 0]], ['textWidth', 'font string'], ['number', 'n'],
  ['gamePicture', 'row x y w h fit radius alpha', [0, 0, 256]], ['count', ''], ['selected', ''], ['kind', ''], ['depth', ''], ['atHome', ''],
  ['rowName', 'row'], ['rowValue', 'row'], ['rowFavorite', 'row'], ['rowPicture', 'row'], ['rowGames', 'row'], ['title', ''], ['root', ''], ['detail', 'what'], ['position', ''],
  ['ease', 'slot target ms'], ['snap', 'slot value'], ['wake', 'ms'], ['age', ''], ['time', ''], ['direction', ''], ['place', ''],
  ['hour', ''], ['minute', ''], ['month', ''], ['day', ''], ['weekday', ''], ['battery', ''], ['charging', ''],
  ['sin', 'angle'], ['cos', 'angle'], ['sqrt', 'n'], ['random', 'seed'], ['abs', 'n'], ['min', 'a b'], ['max', 'a b'], ['clamp', 'v low high'], ['mix', 'a b share'],
  ['alpha', 'color share'], ['dots', 'char line'], ['charAt', 'string i'], ['length', 'string'], ['charOf', 'string i'], ['inSystems', ''],
  ['turn', 'x y angle wide high', [256, 256]], ['pictureCorners', 'pic x0 y0 x1 y1 x2 y2 x3 y3 alpha', [256]], ['gameCorners', 'row wide high x0 y0 x1 y1 x2 y2 x3 y3 alpha', [256]], ['cloud', 'font x y halfwide halfhigh count chars seed color color2 share2 color3 share3'], ['played', 'row'], ['playedAll', ''], ['ripple', 'y high far every along'], ['mirror', 'y high strength'],
].map(([name, args, rest = []], id) => ({ name, id, args: args ? args.split(' ') : [], rest }));
const builtin = new Map(BUILTINS.map((b) => [b.name, b]));
const NAMED = { LEFT: 0, CENTER: 1, RIGHT: 2, CONTAIN: 0, COVER: 1, STRETCH: 2, SYSTEMS: 0, GAMES: 1, LIST: 2, MAKER: 0, PUBLISHER: 1, GENRE: 2, YEAR: 3, PLAYERS: 4, ABOUT: 5, W: 720, H: 480, true: 1, false: 0 };

export const LIMITS = { source: 256 << 10, words: 24000, globals: 4096, strings: 4000, text: 24 << 10, locals: 200 };

export class ScriptError extends Error {
  constructor(message, line) { super(`line ${line}: ${message}`); this.line = line; }
}

function lex(source) {
  if (source.length > LIMITS.source) throw new ScriptError('the program is too long', 1);
  const all = [], token = /(\s+|\/\/[^\n]*|\/\*[^]*?\*\/)|(0x[0-9a-fA-F]+|\d+)|#([0-9a-fA-F]{8}|[0-9a-fA-F]{6})\b|"((?:\\.|[^"\\\n])*)"|([A-Za-z_]\w*)|(\+\+|--|\+=|-=|\*=|\/=|==|!=|<=|>=|<<|>>|&&|\|\||[-+*/%&|^~!<>=(){}\[\],;?:])/y;
  let line = 1, m;
  while (token.lastIndex < source.length) {
    const at = token.lastIndex;
    if (!(m = token.exec(source))) throw new ScriptError(`cannot read "${source.slice(at, at + 12)}"`, line);
    if (m[2] !== undefined) all.push({ number: Number(m[2]) | 0, line });
    else if (m[3] !== undefined) all.push({ number: (m[3].length === 8 ? parseInt(m[3].slice(6), 16) * 0x1000000 + parseInt(m[3].slice(0, 6), 16) : 0xff000000 + parseInt(m[3], 16)) | 0, colour: true, line });
    else if (m[4] !== undefined) all.push({ string: m[4].replace(/\\(.)/g, '$1'), line });
    else if (m[5] !== undefined) all.push({ name: m[5], line });
    else if (m[6] !== undefined) all.push({ op: m[6], line });
    line += m[0].split('\n').length - 1;
  }
  all.push({ end: true, line });
  return all;
}

// The knobs a theme offers, for the editor: tune color sea = #123456 "Sea";  tune int size = 4 [1, 9] "Size";
export function knobs(source) {
  const t = lex(source), out = [];
  for (let i = 0; i + 4 < t.length; i++) {
    if (t[i].name !== 'tune') continue;
    const type = t[i + 1].name, name = t[i + 2].name;
    let j = i + 4, sign = 1;
    if (t[j]?.op === '-') { sign = -1; j++; }
    const value = sign * (t[j]?.number ?? NAMED[t[j]?.name] ?? 0);
    const knob = { type, name, value, label: name, line: t[i].line };
    j++;
    if (t[j]?.op === '[') {
      const read = () => { j++; let s = 1; if (t[j].op === '-') { s = -1; j++; } const v = s * t[j].number; j++; return v; };
      knob.min = read(); knob.max = read(); j++;
    }
    if (t[j]?.string !== undefined) knob.label = t[j].string;
    out.push(knob);
  }
  return out;
}

const BINARY = [['||'], ['&&'], ['|'], ['^'], ['&'], ['==', '!='], ['<', '<=', '>', '>='], ['<<', '>>'], ['+', '-'], ['*', '/', '%']];
const CODE = { '|': 'OR', '^': 'XOR', '&': 'AND', '==': 'EQ', '!=': 'NE', '<': 'LT', '<=': 'LE', '>': 'GT', '>=': 'GE', '<<': 'SHL', '>>': 'SHR', '+': 'ADD', '-': 'SUB', '*': 'MUL', '/': 'DIV', '%': 'MOD' };

// options: { tunes: { name: value }, font(name, px) -> id, pic(name) -> id or -1 }
export function compile(source, options = {}) {
  const tokens = lex(source);
  let at = 0, depth = 0;
  const peek = () => tokens[at];
  const fail = (message) => { throw new ScriptError(message, tokens[Math.min(at, tokens.length - 1)].line); };
  const is = (op) => peek().op === op;
  const eat = (op) => (is(op) ? (at++, true) : false);
  const need = (op) => eat(op) || fail(`"${op}" expected`);
  const name = () => tokens[at].name !== undefined ? tokens[at++].name : fail('a name expected');

  const code = [], strings = [], stringIds = new Map(), constants = new Map(Object.entries(NAMED));
  const globals = new Map([['columns', { at: 0 }]]), functions = new Map(), calls = [];
  let globalCount = 1, locals = null, loops = [];
  const emit = (op, arg = 0) => { if (code.length >= LIMITS.words) fail('the program is too big'); code.push((OP[op] | (arg << 8)) >>> 0); return code.length - 1; };
  const word = (value) => code.push(value >>> 0);
  const push = (value) => { if (value >= -0x800000 && value < 0x800000) emit('PUSH', value); else { emit('WIDE'); word(value); } };
  const patch = (where, target = code.length) => { code[where] = ((code[where] & 255) | (target << 8)) >>> 0; };
  const stringId = (text) => {
    if (!stringIds.has(text)) { if (strings.length >= LIMITS.strings) fail('too many strings'); stringIds.set(text, strings.length); strings.push(text); }
    return 0x40000000 | stringIds.get(text);
  };

  // A number that is known now: a literal, a constant, or sums of them.
  function constant() {
    const value = () => {
      if (++depth > 100) fail('too deep');
      let v;
      if (eat('-')) v = -value() | 0;
      else if (eat('(')) { v = constant(); need(')'); }
      else if (peek().number !== undefined) v = tokens[at++].number;
      else if (constants.has(peek().name)) v = constants.get(tokens[at++].name);
      else fail('a fixed number expected');
      depth--;
      return v;
    };
    const times = () => { let v = value(); for (;;) { if (eat('*')) v = Math.imul(v, value()); else if (eat('/')) { const b = value(); v = b ? (v / b) | 0 : 0; } else return v; } };
    let v = times();
    for (;;) { if (eat('+')) v = (v + times()) | 0; else if (eat('-')) v = (v - times()) | 0; else return v; }
  }

  function call(fn) {
    need('(');
    if (fn === 'font' || fn === 'pic') {
      if (peek().string === undefined) fail(`${fn}() takes a name in quotes`);
      const what = tokens[at++].string;
      if (fn === 'pic') { need(')'); push(options.pic ? options.pic(what) : -1); return; }
      need(',');
      const px = constant();
      need(')');
      if (px < 6 || px > 120) fail('letters are 6 to 120 high');
      push(options.font ? options.font(what, px) : 0);
      return;
    }
    const b = builtin.get(fn), own = functions.get(fn);
    let n = 0;
    if (!is(')')) do { expression(); n++; } while (eat(','));
    need(')');
    if (b) {
      for (let left = b.args.length - n; n < b.args.length && left <= b.rest.length; left--) { push(b.rest[b.rest.length - left]); n++; }
      if (n !== b.args.length) fail(`${fn}(${b.args.join(', ')}) takes ${b.args.length}`);
      emit('SYS', b.id | (n << 8));
      return;
    }
    calls.push({ name: fn, where: emit('CALL'), args: n, line: tokens[at - 1].line, known: own });
  }

  function primary() {
    const t = peek();
    if (t.number !== undefined) { at++; push(t.number); return; }
    if (t.string !== undefined) { at++; push(stringId(t.string)); return; }
    if (eat('(')) { expression(); need(')'); return; }
    const id = name();
    if (is('(')) return call(id);
    if (locals?.has(id)) return void emit('LOADL', locals.get(id));
    const g = globals.get(id);
    if (g) {
      if (g.size) { need('['); expression(); need(']'); emit('LOADX', g.at); word(g.size); }
      else emit('LOADG', g.at);
      return;
    }
    if (constants.has(id)) return void push(constants.get(id));
    at--;
    fail(`"${id}" is not known`);
  }
  function unary() {
    if (++depth > 100) fail('too deep');
    if (eat('-')) { unary(); emit('NEG'); }
    else if (eat('!')) { unary(); emit('NOT'); }
    else if (eat('~')) { unary(); emit('INV'); }
    else primary();
    depth--;
  }
  function binary(level) {
    if (level === BINARY.length) return unary();
    binary(level + 1);
    for (let op; BINARY[level].includes(op = peek().op);) {
      at++;
      if (op === '&&' || op === '||') { // the second only when the first leaves it open
        if (op === '||') emit('NOT');
        const skip = emit('JZ');
        binary(level + 1);
        emit('NOT'); emit('NOT');
        const done = emit('JMP');
        patch(skip);
        push(op === '||' ? 1 : 0);
        patch(done);
      } else { binary(level + 1); emit(CODE[op]); }
    }
  }
  function expression() {
    if (++depth > 100) fail('too deep');
    binary(0);
    if (eat('?')) {
      const other = emit('JZ');
      expression();
      const done = emit('JMP');
      patch(other);
      need(':');
      expression();
      patch(done);
    }
    depth--;
  }

  function local(id) {
    if (!locals.has(id)) { if (locals.size >= LIMITS.locals) fail('too many names in one function'); locals.set(id, locals.size); }
    return locals.get(id);
  }
  // An assignment or a call, without its semicolon.
  function simple() {
    if (peek().name === 'var') {
      at++;
      do {
        const id = name();
        if (eat('=')) expression(); else push(0);
        emit('STOREL', local(id));
      } while (eat(','));
      return;
    }
    const start = at, id = name();
    if (is('(')) { at = start; expression(); emit('POP'); return; }
    const l = locals.has(id) ? locals.get(id) : null, g = globals.get(id);
    if (l === null && !g) { at = start; fail(`"${id}" is not known`); }
    let index = null;
    if (l === null && g.size) { need('['); index = at; expression(); need(']'); }
    const op = peek().op;
    if (!['=', '+=', '-=', '*=', '/=', '++', '--'].includes(op)) fail('"=" expected');
    at++;
    const load = () => {
      if (l !== null) emit('LOADL', l);
      else if (g.size) { const after = at; at = index; expression(); at = after; emit('LOADX', g.at); word(g.size); }
      else emit('LOADG', g.at);
    };
    if (op !== '=') load();
    if (op === '++' || op === '--') push(1); else expression();
    if (op !== '=') emit(op === '+=' || op === '++' ? 'ADD' : op === '-=' || op === '--' ? 'SUB' : op === '*=' ? 'MUL' : 'DIV');
    if (l !== null) emit('STOREL', l);
    else if (g.size) { emit('STOREX', g.at); word(g.size); }
    else emit('STOREG', g.at);
  }
  function block() {
    if (++depth > 100) fail('too deep');
    if (eat('{')) { while (!eat('}')) statement(); }
    else statement();
    depth--;
  }
  function statement() {
    const t = peek();
    if (is('{')) return block();
    if (eat(';')) return;
    if (t.name === 'if') {
      at++; need('('); expression(); need(')');
      const other = emit('JZ');
      block();
      if (peek().name === 'else') { at++; const done = emit('JMP'); patch(other); block(); patch(done); }
      else patch(other);
      return;
    }
    if (t.name === 'while' || t.name === 'for') {
      at++; need('(');
      if (t.name === 'for' && !is(';')) simple();
      if (t.name === 'for') need(';');
      const top = code.length;
      if (!is(';') && !is(')')) expression(); else push(1);
      const out = emit('JZ');
      let step = null;
      if (t.name === 'for') {
        need(';');
        step = at;
        for (let open = 0; !(is(')') && !open); at++) { if (is('(') || is('[')) open++; if (is(')') || is(']')) open--; if (peek().end) fail('")" expected'); }
      }
      need(')');
      loops.push({ breaks: [], continues: [] });
      block();
      const loop = loops.pop(), again = code.length;
      if (step !== null) { const after = at; at = step; if (!is(')')) simple(); at = after; }
      emit('JMP', top);
      patch(out);
      for (const where of loop.breaks) patch(where);
      for (const where of loop.continues) patch(where, again);
      return;
    }
    if (t.name === 'break' || t.name === 'continue') {
      at++;
      if (!loops.length) fail(`"${t.name}" outside a loop`);
      loops.at(-1)[t.name === 'break' ? 'breaks' : 'continues'].push(emit('JMP'));
      need(';');
      return;
    }
    if (t.name === 'return') {
      at++;
      if (is(';')) push(0); else expression();
      need(';');
      emit('RET');
      return;
    }
    simple();
    need(';');
  }

  // ---- the top of the file ----
  while (!peek().end) {
    const what = name();
    if (what === 'tune') {
      const type = name();
      if (!['color', 'int'].includes(type)) fail('tune color or tune int');
      const id = name();
      need('=');
      let value = constant();
      if (eat('[')) { constant(); need(','); constant(); need(']'); }
      if (peek().string !== undefined) at++;
      need(';');
      if (options.tunes && Object.hasOwn(options.tunes, id)) value = options.tunes[id] | 0;
      constants.set(id, value);
    } else if (what === 'const') {
      const id = name();
      need('='); constants.set(id, constant()); need(';');
    } else if (what === 'var') {
      do {
        const id = name();
        if (id === 'columns') { if (eat('=')) constant(); continue; }
        if (globals.has(id)) fail(`"${id}" is there twice`);
        let size = 0;
        if (eat('[')) { size = constant(); need(']'); if (size < 1) fail('an array has a size'); }
        globals.set(id, { at: globalCount, size });
        globalCount += size || 1;
        if (globalCount > LIMITS.globals) fail('too many variables');
      } while (eat(','));
      need(';');
    } else if (what === 'fn') {
      const id = name();
      if (builtin.has(id) || functions.has(id) || id === 'font' || id === 'pic') fail(`"${id}" is taken`);
      need('(');
      locals = new Map();
      if (!is(')')) do local(name()); while (eat(','));
      need(')');
      const args = locals.size, enter = emit('ENTER');
      functions.set(id, { at: enter, args });
      if (!is('{')) fail('"{" expected');
      block();
      push(0); emit('RET');
      patch(enter, args | ((locals.size - args) << 12));
      locals = null;
    } else { at--; fail('tune, const, var or fn expected'); }
  }
  const frame = functions.get('frame');
  if (!frame || frame.args) fail('a theme needs fn frame()');
  for (const c of calls) {
    const f = functions.get(c.name);
    if (!f) throw new ScriptError(`there is no "${c.name}"`, c.line);
    if (f.args !== c.args) throw new ScriptError(`${c.name}() takes ${f.args}`, c.line);
    patch(c.where, f.at);
  }
  let init = functions.get('init');
  if (!init) { init = { at: code.length }; push(0); emit('RET'); }
  return { code, strings, globals: globalCount, entry: frame.at, init: init.at };
}

export const nameHash = (text) => { let a = 2166136261; for (const b of new TextEncoder().encode(text)) a = Math.imul(a ^ b, 16777619); return a >>> 0; };

// The blob a pack carries. names: [[row's name, picture id]] for rowPicture().
export function assemble(program, names = []) {
  const bytes = new TextEncoder(), parts = program.strings.map((s) => bytes.encode(`${s}\0`));
  const textBytes = Math.max(1, parts.reduce((a, p) => a + p.length, 0));
  if (textBytes > LIMITS.text) throw new ScriptError('too much text', 1);
  const out = new Uint8Array(36 + program.code.length * 4 + parts.length * 4 + names.length * 8 + textBytes), view = new DataView(out.buffer);
  [0x3153524d, 1, program.code.length, parts.length, textBytes, program.globals, names.length, program.entry, program.init].forEach((v, i) => view.setUint32(i * 4, v, true));
  let at = 36, text = 0;
  for (const w of program.code) { view.setUint32(at, w, true); at += 4; }
  for (const p of parts) { view.setUint32(at, text, true); at += 4; text += p.length; }
  for (const [key, id] of names) { view.setUint32(at, nameHash(key), true); view.setInt32(at + 4, id, true); at += 8; }
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
}
