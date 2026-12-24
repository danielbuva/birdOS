#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-or-later
// The converter's parts, on made-up themes. usage: test.mjs OUT [COUNT]
// Writes OUT/good (a small finished pack) and OUT/bad-N (damaged ones) for the
// program that draws them (test-plumage.sh).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { folderFiles } from './node-files.mjs';
import { Pack, OP_WORDS, lz4 } from './pack.js';
import { openTheme, resolve, inside, evaluate } from './theme.js';
import { LIMITS, parseXml } from './xml.js';
import { pictureSize } from './convert.js';

const [,, out, count = '40'] = process.argv;

// ---- XML ----
assert.equal(parseXml('<a x="1"><b>t &amp; u</b></a>').kids[0].kids[0].text, 't & u');
for (const bad of ['<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a>&x;</a>', '<a><b></a>', '<a', '<a x=1/>', `<a>${'<b>'.repeat(LIMITS.depth + 1)}`, `<a>${' '.repeat(LIMITS.xmlBytes)}</a>`])
  assert.throws(() => parseXml(bad), undefined, bad.slice(0, 40));

// ---- paths never leave the theme ----
for (const path of ['../../etc/passwd', '/etc/passwd', '~/x', './a/../../../b']) assert.ok(!inside('theme.xml', path)?.includes('..') && !inside('theme.xml', path)?.startsWith('/'), path);

// ---- expressions are ours, not JavaScript ----
for (const code of ['process.exit(1)', 'constructor.constructor("return 1")()', '(()=>1)()', 'a'.repeat(100000)])
  try { assert.notEqual(evaluate(code, {}), 1); } catch (e) { assert.ok(!(e instanceof assert.AssertionError)); }

// ---- a theme that includes itself, and one with a link out ----
const tmp = path.join(out, 'theme');
fs.mkdirSync(tmp, { recursive: true });
fs.writeFileSync(path.join(tmp, 'capabilities.xml'), '<themeCapabilities><variant name="one"><label>One</label><selectable>true</selectable></variant></themeCapabilities>');
fs.writeFileSync(path.join(tmp, 'theme.xml'), `<theme><variables><tone>102030</tone></variables><include>./more.xml</include>
<view name="system"><image name="back"><pos>0 0</pos><size>1 1</size><path>../../../../etc/hostname</path></image>
<carousel name="row"><type>horizontal</type><pos>0 0.4</pos><size>1 0.2</size><itemSize>0.2 0.2</itemSize><maxItemCount>3</maxItemCount></carousel></view></theme>`);
fs.writeFileSync(path.join(tmp, 'more.xml'), `<theme><view name="gamelist"><textlist name="gamelist"><pos>0.1 0.2</pos><size>0.4 0.6</size><fontSize>0.05</fontSize><primaryColor>\${tone}</primaryColor></textlist>
<image name="art"><pos>0.6 0.2</pos><size>0.3 0.5</size><imageType>cover</imageType></image></view></theme>`);
try { fs.symlinkSync('/etc/hostname', path.join(tmp, 'link.png')); } catch { /* there from the run before */ }
const files = folderFiles(tmp);
assert.ok(!files.has('link.png'));
const round = { ...files, text: (p) => files.text(p).replace('./more.xml', './theme.xml') };
assert.throws(() => resolve(openTheme(round), { name: 'snes', theme: 'snes', fullName: 'SNES' }, {}), /includes/);
const theme = openTheme(files), seen = (view) => { const r = resolve(theme, { name: 'snes', theme: 'snes', fullName: 'SNES' }, {}); return r.views?.[view] ?? r[view]; };
assert.equal(theme.kind, 'es-de');
assert.ok(JSON.stringify(seen('gamelist')).includes('102030'));

// ---- names a stranger may choose that JavaScript knows ----
const named = { ...files, text: (p) => files.text(p).replace('<view name="gamelist">', '<view name="constructor,__proto__,gamelist">') };
assert.ok(resolve(openTheme(named), { name: 'snes', theme: 'snes', fullName: 'SNES' }, {}).gamelist.length);

// ---- picture sizes are read before a picture is opened ----
const png = (w, h) => { const b = Buffer.alloc(33); b.set([0x89, 0x50, 0x4e, 0x47, 13, 10, 26, 10, 0, 0, 0, 13, 0x49, 0x48, 0x44, 0x52]); b.writeUInt32BE(w, 16); b.writeUInt32BE(h, 20); return b; };
assert.deepEqual([...Object.values(pictureSize(png(720, 480)))].slice(0, 2), [720, 480]);

// ---- a pack ----
const pack = new Pack(), paint = (w, h, f) => { const data = new Uint8ClampedArray(w * h * 4); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) data.set(f(x, y), (y * w + x) * 4); return { data, width: w, height: h }; };
const back = pack.picture(paint(720, 480, (x, y) => [x >> 2, y >> 1, 90, 255]), true), sign = pack.picture(paint(120, 60, (x, y) => [250, 200, x * 2, y < 8 || x < 8 ? 0 : 200]));
assert.equal(pack.picture(paint(720, 480, (x, y) => [x >> 2, y >> 1, 90, 255]), true), back); // the same one once
const letters = 195, head = new Uint8Array(letters * 12 + 48).fill(200), view = new DataView(head.buffer);
for (let i = 0; i < letters; i++) { view.setUint32(i * 12, 0, true); head[i * 12 + 4] = 6; head[i * 12 + 5] = 8; view.setInt16(i * 12 + 6, 0, true); view.setInt16(i * 12 + 8, -8, true); view.setUint16(i * 12 + 10, 128, true); }
pack.fonts.push({ data: lz4(head), raw: head.length, line: 16, cap: 11, count: letters });
const op = (o) => { const w = new Array(OP_WORDS).fill(0); for (const k in o) w[k] = o[k]; return w; }, white = 0xffffffff | 0, bk = op({ 0: 1, 6: back });
const list = op({ 0: 8, 2: 60, 3: 90, 4: 300, 5: 300, 7: white, 8: white, 10: 0xff40ffff | 0, 12: 30 * 16, 13: 10, 14: 8, 15: sign, 18: 28 });
const say = (bind, x, y, w, h) => op({ 0: 2, 1: bind, 2: x, 3: y, 4: w, 5: h, 7: white, 8: 20, 12: 0x80000000 | 0, 15: 5 });
const row = (kind, more) => op({ 0: kind, 2: 0, 3: 160, 4: 720, 5: 120, 7: white, 8: white, 9: 120 * 16, 10: 60 * 16, 12: 320, 13: 128, 14: 160 * 16, 15: 1, ...more });
const bars = [op({ 0: 5, 2: 20, 3: 440, 7: white, 8: white, 10: 16, 18: 9, 19: 5 }), op({ 0: 6, 2: 20, 3: 10, 7: white, 10: 16 }), op({ 0: 7, 2: 600, 3: 10, 7: white, 10: 16, 18: 4 })];
const games = [bk, op({ 0: 3, 1: 1, 2: 440, 3: 90, 4: 200, 5: 200, 6: 12, 7: 255, 16: 128, 17: 128 }), say(5, 440, 300, 240, 80), say(10, 440, 390, 0, 20), list, op({ 0: 4, 2: 5, 3: 5, 6: sign }), ...bars];
const grid = row(10, { 3: 60, 5: 300, 14: 16 * 16, 15: 16 * 16, 18: 4, 19: 512, 20: sign, 22: 120, 23: 60, 24: 6, 25: 1, 26: 0x40ffffff });
for (const key of ['root:play', 'any', 'sys:GB', 'sys:SNES'])
  pack.places.push({ key, screens: [[bk, key === 'any' ? grid : row(9, key === 'sys:GB' ? { 1: 1, 4: 200, 5: 480 } : {}), say(2, 200, 40, 300, 40), ...bars], key === 'sys:GB' ? [bk, grid, ...bars] : games, [bk, list, say(2, 60, 40, 300, 30), ...bars]], item: [sign, sign], flags: 1 });

const save = (name, make) => { const to = path.join(out, name); fs.mkdirSync(to, { recursive: true }); const bytes = make(); fs.writeFileSync(path.join(to, 'theme.bird'), bytes); fs.writeFileSync(path.join(to, 'start.bird'), bytes); };
save('good', () => pack.write('test'));

// ---- damaged and hostile ones: the index is changed before it is packed ----
let seed = 7;
const any = (n) => { seed = Math.imul(seed ^ seed >>> 15, 0x2c1b3c6d) + 0x9e3779b9 | 0; return ((seed ^ seed >>> 13) >>> 0) % n; };
const odd = [0, 1, -1, 2147483647, -2147483648, 65535, 32767, -32768, 4096, 720, 255];
for (let n = 0; n < +count; n++) save(`bad-${n}`, () => {
  const file = Buffer.from(pack.write('test'));
  if (n % 4 === 0) { for (let k = 1 + any(20); k--;) file[any(n % 8 ? 200 : file.length)] = any(256); return file; }
  if (n % 16 === 1) return file.subarray(0, any(file.length));
  return pack.write('test', undefined, pack.places, (index) => {
    const ops = index[7], tables = 10;
    for (let k = 1 + any(6); k--;) index[n % 4 === 1 ? any(tables) : n % 4 === 2 ? tables + any(ops - tables) : ops + any(index.length - ops)] = any(3) ? odd[any(odd.length)] : any(4) ? any(2000) - 500 : any(2 ** 32) | 0;
  });
});
// ---- as much work as a file can ask for ----
const heavy = (screen) => { const p = Object.assign(new Pack(), { pics: pack.pics, fonts: pack.fonts }); for (const { key } of pack.places) p.places.push({ key, screens: [screen, screen, screen], item: [back, back], flags: 1 }); return p.write('test'); };
const many = (o) => Array.from({ length: 64 }, () => op(o));
const large = { 2: 0, 3: 0, 4: 720, 5: 480, 7: white, 8: white, 9: 720 * 16, 10: 480 * 16, 12: 256, 13: 255, 24: 100, 25: 1, 26: 0x40ffffff };
save('heavy-grids', () => heavy(many({ 0: 10, ...large, 14: -719 * 16, 15: -479 * 16, 18: 31, 19: 127 * 256 + 1, 20: back, 21: 2 })));
save('heavy-rows', () => heavy(many({ 0: 9, ...large, 13: 100, 14: 1, 23: 15 })));
save('heavy-lists', () => heavy(many({ ...list, 5: 480, 12: 65, 13: 63, 15: back, 19: 0x40ffffff, 18: 480, 22: 240 })));
save('heavy-far', () => heavy(many({ 0: 10, ...large, 2: 30000, 14: 32767, 15: 1, 18: 31, 19: 127 * 256 + 1 })));
save('heavy-pictures', () => { const p = Object.assign(new Pack(), { fonts: pack.fonts }); const ids = Array.from({ length: 64 }, (_, n) => p.picture(paint(720, 480, () => [n, n, n, 255]), true)); for (const { key } of pack.places) p.places.push({ key, screens: Array(3).fill(ids.map((id) => op({ 0: 1, 6: id }))), item: [-1, -1], flags: 1 }); return p.write('test'); });
console.log('es-theme: ok');
