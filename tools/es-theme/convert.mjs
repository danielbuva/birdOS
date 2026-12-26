#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-or-later
// usage: convert.mjs THEME OUT [key=value ...]
// THEME is a theme's folder. Writes OUT/theme.bird (the card), OUT/start.bird (the start) and
// OUT/report.json. Keys: variant scheme fontSize view list title only early subset.NAME
// A browser without a window does the painting. It gets no page from the network, only these
// files, and nothing of the theme's is run (docs/ES_THEMES.md).
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { folderFiles } from './node-files.mjs';

const [,, dir, out, ...rest] = process.argv;
if (!dir || !out) { console.error('usage: convert.mjs THEME OUT [key=value ...]'); process.exit(2); }
const options = { subsets: {} };
for (const word of rest) {
  const [, key, value] = /^([^=]+)=(.*)$/.exec(word) || [];
  if (!key) { console.error(`not key=value: ${word}`); process.exit(2); }
  if (key.startsWith('subset.')) options.subsets[key.slice(7)] = value;
  else options[key] = key === 'only' ? value.split(',') : key === 'early' ? +value : value;
}
const here = path.dirname(fileURLToPath(import.meta.url)), files = folderFiles(dir);
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT || 'playwright');
const browser = await chromium.launch();
const page = await (await browser.newContext({ offline: true })).newPage();
page.on('pageerror', (e) => console.error(String(e)));
await page.route('**/*', async (route) => {
  const url = new URL(route.request().url()), at = decodeURIComponent(url.pathname);
  const send = (body, contentType) => route.fulfill({ body, contentType, headers: { 'content-security-policy': "default-src 'self' blob: data: 'unsafe-inline'; connect-src 'self'" } });
  if (url.origin !== 'http://plumage.invalid') return route.abort();
  if (at === '/') return send('<!doctype html><meta charset=utf-8><style>@font-face{font-family:plumage-own;src:url(/own.ttf)}</style><p style="font-family:plumage-own">a</p>', 'text/html');
  if (at === '/own.ttf') return send(fs.readFileSync(path.join(here, '../pigeonholes/Nunito.ttf')), 'font/ttf');
  if (/^\/js\/[a-z]+\.js$/.test(at)) return send(fs.readFileSync(path.join(here, at.slice(4))), 'text/javascript');
  if (at === '/list') return send(JSON.stringify(files.list().map((p) => [p, files.size(p), /\.xml$/i.test(p) ? files.text(p) : 0])), 'application/json');
  if (at.startsWith('/f/') && files.has(at.slice(3))) return send(Buffer.from(files.bytes(at.slice(3))), 'application/octet-stream');
  return route.fulfill({ status: 404 });
});
fs.mkdirSync(out, { recursive: true });
let done = 0;
await page.exposeFunction('tell', (what) => { if (process.stderr.isTTY) process.stderr.write(`\r${++done} ${what}\x1b[K`); });
await page.goto('http://plumage.invalid/');
try {
  const result = await page.evaluate(async (options) => {
    await document.fonts.load('20px plumage-own'); await document.fonts.ready;
    const all = new Map((await (await fetch('/list')).json()).map(([p, size, text]) => [p, { size, text }]));
    const files = { list: () => [...all.keys()], has: (p) => all.has(p), size: (p) => all.get(p).size, text: (p) => all.get(p).text,
      bytes: async (p) => new Uint8Array(await (await fetch('/f/' + p.split('/').map(encodeURIComponent).join('/'))).arrayBuffer()) };
    const { convert } = await import('/js/convert.js');
    const made = await convert(files, options, window.tell);
    window.made = made;
    return made.report;
  }, options);
  for (const [name, key] of [['theme.bird', 'full'], ['start.bird', 'start']]) {
    const parts = [];
    for (let at = 0; at < result[key]; at += 4 << 20)
      parts.push(Buffer.from(await page.evaluate(([key, at]) => { const b = window.made[key].subarray(at, at + (4 << 20)); let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768)); return btoa(s); }, [key, at]), 'base64'));
    fs.writeFileSync(path.join(out, name), Buffer.concat(parts));
  }
  fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(result, null, 1));
  console.log(`${result.title}: ${result.pictures} pictures, ${result.fonts} letter sizes, ${(result.full / 1048576).toFixed(1)} MB on the card, ${(result.packed / 1024).toFixed(0)} KB packed in the start${result.fewer ? `, where Home's picture has ${result.fewer} colours a strip` : ''}`);
  for (const [what] of result.missing) console.log(`  missing: ${what}`);
  for (const [what] of result.problems.slice(0, 20)) console.log(`  note: ${what}`);
  console.log('To use it, copy start.bird and theme.bird to Bird/app-files/plumage/ on the card (BIRD-DATA) and open Settings > Appearance > Themes > PLUMAGE');
} finally { await browser.close(); }
