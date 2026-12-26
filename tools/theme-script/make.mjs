#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-or-later
// usage: make.mjs PROGRAM OUT [PICTURE.png...]
// PROGRAM is a program (.theme), a project the editor saved (.json), or the name of
// one the editor starts from (site/create/templates.js).
// Film it with BIRD_LOOK_FLAGS=-DPL_PROGRAMS=1.
// Writes OUT/theme.bird and OUT/start.bird as the editor in the page does, with a
// browser without a window painting the letters. Then tools/plumage/demo.py OUT films it.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const [,, program, out, ...pictures] = process.argv;
if (!program || !out) { console.error('usage: make.mjs PROGRAM OUT [PICTURE.png...]'); process.exit(2); }
const tools = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
async function read(what) {
  if (what.endsWith('.theme')) return fs.readFileSync(what, 'utf8');
  const site = path.join(tools, '../site/create');
  const { write } = await import(path.join(site, 'model.js'));
  if (what.endsWith('.json')) return write(JSON.parse(fs.readFileSync(what, 'utf8'))).source;
  const { TEMPLATES } = await import(path.join(site, 'templates.js'));
  return write(TEMPLATES[what].make()).source;
}
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT || 'playwright');
const browser = await chromium.launch();
try {
  const page = await (await browser.newContext({ offline: true })).newPage();
  page.on('pageerror', (e) => console.error(String(e)));
  await page.route('**/*', (route) => {
    const at = new URL(route.request().url()).pathname;
    if (at === '/') return route.fulfill({ contentType: 'text/html', body: '<!doctype html><meta charset=utf-8><style>@font-face{font-family:plumage-own;src:url(/own.ttf)}</style><p style="font-family:plumage-own">a</p>' });
    if (at === '/own.ttf') return route.fulfill({ contentType: 'font/ttf', body: fs.readFileSync(path.join(tools, 'pigeonholes/Nunito.ttf')) });
    const m = /^\/(es-theme|theme-script)\/([a-z]+\.js)$/.exec(at);
    if (m) return route.fulfill({ contentType: 'text/javascript', body: fs.readFileSync(path.join(tools, m[1], m[2])) });
    const p = /^\/pic\/(\d+)$/.exec(at);
    if (p) return route.fulfill({ contentType: 'image/png', body: fs.readFileSync(pictures[+p[1]]) });
    return route.fulfill({ status: 404 });
  });
  await page.goto('http://theme.invalid/');
  const made = await page.evaluate(async ({ source, names }) => {
    await document.fonts.load('20px plumage-own');
    const { buildTheme } = await import('/theme-script/build.js');
    const map = new Map();
    for (let i = 0; i < names.length; i++) {
      const bitmap = await createImageBitmap(await (await fetch('/pic/' + i)).blob());
      const c = new OffscreenCanvas(bitmap.width, bitmap.height), ctx = c.getContext('2d');
      ctx.drawImage(bitmap, 0, 0);
      map.set(names[i], ctx.getImageData(0, 0, bitmap.width, bitmap.height));
    }
    const made = await buildTheme({ source, pictures: map });
    let s = '';
    for (let i = 0; i < made.theme.length; i += 32768) s += String.fromCharCode(...made.theme.subarray(i, i + 32768));
    let t = '';
    for (let i = 0; i < made.start.length; i += 32768) t += String.fromCharCode(...made.start.subarray(i, i + 32768));
    return { ...made, theme: btoa(s), start: btoa(t) };
  }, { source: await read(program), names: pictures.map((p) => path.basename(p)) });
  fs.mkdirSync(out, { recursive: true });
  const bytes = Buffer.from(made.theme, 'base64');
  fs.writeFileSync(path.join(out, 'theme.bird'), bytes);
  fs.writeFileSync(path.join(out, 'start.bird'), Buffer.from(made.start, 'base64'));
  console.log(`${bytes.length} bytes, start ${Buffer.from(made.start, 'base64').length}, ${made.gzip} gzip; program ${made.program} bytes, ${made.words} words, ${made.fonts} letter sizes${made.fits ? '' : ', TOO BIG for a start'}`);
  for (const note of made.notes) console.log(`  note: ${note}`);
} finally { await browser.close(); }
