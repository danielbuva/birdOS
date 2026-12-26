// SPDX-License-Identifier: GPL-2.0-or-later
// Paints a theme into a pack, in a browser: its canvas opens the pictures and fonts, inside its
// own closed box. Used by convert.mjs (a browser without a window).
import { openTheme, resolve } from './theme.js';
import { layout, asEsde, W, H } from './layout.js';
import { ROOTS, SYSTEMS, STAND_IN_NAME, pickName } from './systems.js';
import { Pack } from './pack.js';

const LIMIT = { picture: 32 << 20, side: 12000, pixels: 50e6, font: 24 << 20, fonts: 40, pack: 96 << 20, start: 512 << 10 };
const START = 355;
const OP = { pic: 1, text: 2, gamepic: 3, favorite: 4, help: 5, clock: 6, status: 7, list: 8, carousel: 9, grid: 10, fill: 11, itemtext: 12 };
const BIND = { name: 1, fullname: 2, games: 3, gamesnumber: 4, about: 5, developer: 6, publisher: 7, genre: 8, players: 9, year: 10, system: 11, position: 12 };
const CASE = { none: 0, uppercase: 1, lowercase: 2, capitalize: 3 };
const SIDE = { left: 0, top: 0, center: 1, right: 2, bottom: 2 };
export const LETTERS = [...Array(95).keys()].map((i) => i + 32).concat([...Array(96).keys()].map((i) => i + 160), [0x2019, 0x2013, 0x2026, 0x2022]);
const F = 16; // positions that need more than a pixel are in sixteenths

const canvas = (w, h) => { const c = document.createElement('canvas'); c.width = Math.max(1, Math.ceil(w)); c.height = Math.max(1, Math.ceil(h)); return c; };
const css = (c) => `rgba(${c >>> 16 & 255},${c >>> 8 & 255},${c & 255},${(c >>> 24) / 255})`;

// What a picture's own first bytes say its size is, before anything opens it.
export function pictureSize(b) {
  const be = (i) => (b[i] << 24 | b[i + 1] << 16 | b[i + 2] << 8 | b[i + 3]) >>> 0, text = (i, n) => String.fromCharCode(...b.subarray(i, i + n));
  if (text(1, 3) === 'PNG') return [be(16), be(20), 'image/png'];
  if (text(0, 3) === 'GIF') return [b[6] | b[7] << 8, b[8] | b[9] << 8, 'image/gif'];
  if (text(0, 4) === 'RIFF' && text(8, 4) === 'WEBP') {
    const kind = text(12, 4);
    if (kind === 'VP8X') return [1 + (b[24] | b[25] << 8 | b[26] << 16), 1 + (b[27] | b[28] << 8 | b[29] << 16), 'image/webp'];
    if (kind === 'VP8L') { const v = (b[21] | b[22] << 8 | b[23] << 16 | b[24] << 24) >>> 0; return [1 + (v & 16383), 1 + (v >>> 14 & 16383), 'image/webp']; }
    return [(b[26] | b[27] << 8) & 16383, (b[28] | b[29] << 8) & 16383, 'image/webp'];
  }
  if (b[0] === 0xff && b[1] === 0xd8)
    for (let i = 2; i + 9 < b.length;) {
      if (b[i] !== 0xff) { i++; continue; }
      const m = b[i + 1];
      if (m >= 0xc0 && m <= 0xcf && m !== 0xc4 && m !== 0xc8 && m !== 0xcc) return [b[i + 7] << 8 | b[i + 8], b[i + 5] << 8 | b[i + 6], 'image/jpeg'];
      if (m === 0xff || m === 1 || m >= 0xd0 && m <= 0xd9) { i += m === 0xff ? 1 : 2; continue; }
      i += 2 + (b[i + 2] << 8 | b[i + 3]);
    }
  return null;
}

export class Painter {
  constructor(theme, note, fallback) {
    this.theme = theme; this.note = note; this.fallback = fallback; this.added = [];
    this.pictures = new Map(); this.faces = new Map(); this.pack = new Pack(); this.runs = new Map(); this.fontIds = new Map(); this.widths = canvas(4, 4).getContext('2d');
  }
  exists(path) { return !!path && this.theme.files.has(path); }

  // An opened picture: { w, h, draw, svg }. null: it can't be used.
  async open(path) {
    if (!this.exists(path)) return null;
    if (!this.pictures.has(path)) {
      if (this.pictures.size > 48) { const [old, was] = this.pictures.entries().next().value; was?.draw?.close?.(); this.pictures.delete(old); }
      this.pictures.set(path, await this.load(path).catch((e) => { this.note(`picture not usable: ${path} (${e.message})`); return null; }));
    }
    return this.pictures.get(path);
  }
  async load(path) {
    if (this.theme.files.size(path) > LIMIT.picture) throw new Error('too big');
    const bytes = await this.theme.files.bytes(path);
    if (/\.svg$/i.test(path)) {
      // As an <img> a drawing runs no script and loads nothing.
      const text = new TextDecoder().decode(bytes);
      if (/<!ENTITY/i.test(text) && text.length > 1 << 20) throw new Error('not taken');
      const img = new Image(), url = URL.createObjectURL(new Blob([text], { type: 'image/svg+xml' }));
      const box = /viewBox\s*=\s*["']\s*([-\d.e]+)[\s,]+([-\d.e]+)[\s,]+([\d.e]+)[\s,]+([\d.e]+)/i.exec(text);
      try { img.src = url; await img.decode(); } finally { URL.revokeObjectURL(url); }
      const own = /<svg[^>]*\swidth\s*=\s*["']([\d.]+)(px)?["'][^>]*>/i.exec(text) && /<svg[^>]*\sheight\s*=\s*["']([\d.]+)(px)?["'][^>]*>/i.exec(text);
      const w = own ? img.naturalWidth : box ? +box[3] : img.naturalWidth, h = own ? img.naturalHeight : box ? +box[4] : img.naturalHeight;
      if (!(w > 0 && h > 0)) throw new Error('no size');
      return { w, h, draw: img, svg: true };
    }
    const size = pictureSize(bytes);
    if (!size) throw new Error('not a picture');
    if (size[0] > LIMIT.side || size[1] > LIMIT.side || size[0] * size[1] > LIMIT.pixels) throw new Error('too many pixels');
    const draw = await createImageBitmap(new Blob([bytes], { type: size[2] }));
    return { w: draw.width, h: draw.height, draw };
  }

  async face(path) {
    if (!this.faces.has(path)) {
      let name = 'plumage-own';
      if (path !== '' && this.exists(path) && this.faces.size < LIMIT.fonts && this.theme.files.size(path) <= LIMIT.font)
        try {
          name = `theme-${this.faces.size}`;
          const one = new FontFace(name, await this.theme.files.bytes(path));
          await one.load(); document.fonts.add(one); this.added.push(one);
        } catch { this.note(`font not usable: ${path}`); name = 'plumage-own'; }
      else if (path) this.note(`font not found: ${path}`);
      this.faces.set(path, name);
    }
    return this.faces.get(path);
  }

  // Colours over a finished picture: multiply, saturation, brightness.
  tint(ctx, w, h, o) {
    const plain = (c) => c === undefined || c === 0xffffffff, sat = o.saturation ?? 1, bright = o.brightness || 0, dim = o.dimming ?? 1, end = o.colorEnd ?? o.color;
    if (plain(o.color) && plain(end) && sat === 1 && !bright && dim === 1) return;
    const image = ctx.getImageData(0, 0, w, h), d = image.data, a = o.color ?? 0xffffffff, b = end ?? a, same = a === b;
    const part = (c) => [(c >>> 16 & 255) / 255 * dim, (c >>> 8 & 255) / 255 * dim, (c & 255) / 255 * dim, (c >>> 24) / 255], A = part(a), B = part(b);
    let m = A;
    for (let y = 0, i = 0; y < h; y++) {
      if (!same && o.vertical) { const t = h > 1 ? y / (h - 1) : 0; m = A.map((v, k) => v + (B[k] - v) * t); }
      for (let x = 0; x < w; x++, i += 4) {
        if (!d[i + 3]) continue;
        if (!same && !o.vertical) { const t = w > 1 ? x / (w - 1) : 0; m = [A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t, A[2] + (B[2] - A[2]) * t, A[3] + (B[3] - A[3]) * t]; }
        let r = d[i], g = d[i + 1], u = d[i + 2];
        if (sat !== 1) { const l = r * .299 + g * .587 + u * .114; r = l + (r - l) * sat; g = l + (g - l) * sat; u = l + (u - l) * sat; }
        if (bright) { r += bright * 85; g += bright * 85; u += bright * 85; }
        d[i] = r * m[0]; d[i + 1] = g * m[1]; d[i + 2] = u * m[2]; d[i + 3] *= m[3];
      }
    }
    ctx.putImageData(image, 0, 0);
  }

  // A picture at a size, coloured and with round corners, on a canvas of its own.
  shape(pic, w, h, o) {
    const cw = Math.min(Math.max(1, Math.round(w)), 2160), ch = Math.min(Math.max(1, Math.round(h)), 1440), c = canvas(cw, ch), ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.imageSmoothingQuality = 'high';
    // Pixel art stays sharp when it grows; everything else is smooth.
    ctx.imageSmoothingEnabled = !!o.smooth || !!pic.svg || pic.w > cw / 2;
    if (o.radius > 0) { ctx.beginPath(); ctx.roundRect(0, 0, cw, ch, Math.min(o.radius, cw / 2, ch / 2)); ctx.clip(); }
    if (o.flipX || o.flipY) { ctx.translate(o.flipX ? cw : 0, o.flipY ? ch : 0); ctx.scale(o.flipX ? -1 : 1, o.flipY ? -1 : 1); }
    if (o.crop) ctx.drawImage(pic.draw, o.crop[0], o.crop[1], o.crop[2], o.crop[3], 0, 0, cw, ch);
    else ctx.drawImage(pic.draw, 0, 0, cw, ch);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    this.tint(ctx, cw, ch, o);
    return c;
  }

  async image(ctx, d) {
    const pic = await this.open(d.file);
    if (!pic) return;
    let [w, h] = d.area, crop = null;
    const ratio = pic.w / pic.h;
    if (d.tile && w > 0 && h > 0) {
      let [tw, th] = d.tileSize;
      if (!tw && !th) { tw = pic.w; th = pic.h; } else if (!tw) tw = th * ratio; else if (!th) th = tw / ratio;
      tw = Math.max(1, Math.min(tw, 4096)); th = Math.max(1, Math.min(th, 4096));
      const c = canvas(Math.min(w, 2160), Math.min(h, 1440)), t = c.getContext('2d', { willReadFrequently: true });
      const one = this.shape(pic, tw, th, { smooth: d.smooth });
      t.fillStyle = t.createPattern(one, 'repeat');
      const down = d.tileTop ? 0 : c.height % one.height;
      t.translate(0, down); t.fillRect(0, -down, c.width, c.height); t.setTransform(1, 0, 0, 1, 0, 0);
      this.tint(t, c.width, c.height, d);
      ctx.globalAlpha = d.opacity; ctx.drawImage(c, d.px - d.ox * w, d.py - d.oy * h); ctx.globalAlpha = 1;
      return;
    }
    if (d.mode === 'own') { w = pic.w; h = pic.h; }
    else if (d.mode === 'contain') { const s = Math.min(w ? w / pic.w : Infinity, h ? h / pic.h : Infinity); w = pic.w * s; h = pic.h * s; }
    else if (d.mode === 'cover') {
      if (!w) w = h * ratio; if (!h) h = w / ratio;
      const s = Math.max(w / pic.w, h / pic.h), cw = w / s, ch = h / s;
      crop = [(pic.w - cw) * d.cropPos[0], (pic.h - ch) * d.cropPos[1], cw, ch];
    } else if (!w) w = h * ratio; else if (!h) h = w / ratio;
    if (!(w > .3 && h > .3) || w > 4096 || h > 4096) { if (w > 4096 || h > 4096) { const s = 4096 / Math.max(w, h); w *= s; h *= s; } else return; }
    const c = this.shape(pic, w, h, { ...d, crop }), x = d.px - d.ox * w, y = d.py - d.oy * h;
    ctx.save(); ctx.globalAlpha = Math.min(1, d.opacity); ctx.imageSmoothingQuality = 'high';
    if (d.rotation) { ctx.translate(x + w * d.turn[0], y + h * d.turn[1]); ctx.rotate(d.rotation * Math.PI / 180); ctx.translate(-w * d.turn[0], -h * d.turn[1]); ctx.drawImage(c, 0, 0, w, h); }
    else if (c.width === Math.round(w) && c.height === Math.round(h)) ctx.drawImage(c, Math.round(x), Math.round(y));
    else ctx.drawImage(c, x, y, w, h);
    ctx.restore();
  }

  cap(ctx) { return ctx.measureText('S').actualBoundingBoxAscent; }
  cased(text, letters) { return letters === 'uppercase' ? text.toUpperCase() : letters === 'lowercase' ? text.toLowerCase() : letters === 'capitalize' ? text.toLowerCase().replace(/(^|\s)\S/g, (c) => c.toUpperCase()) : text; }
  async text(ctx, d) {
    ctx.save();
    ctx.font = `${d.px}px "${await this.face(d.font)}"`;
    const words = this.cased(d.text, d.letters), room = d.w > 0 ? d.w : Infinity, lines = [];
    for (const part of words.split('\n')) {
      let line = '';
      if (d.wrap === false || (d.h > 0 && d.h < d.line * 1.6)) { line = part; while (line.length > 1 && ctx.measureText(line).width > room) line = line.slice(0, line.endsWith('…') ? -2 : -1).trimEnd() + '…'; lines.push(line); continue; }
      for (const word of part.split(/\s+/)) { const next = line ? `${line} ${word}` : word; if (line && ctx.measureText(next).width > room) { lines.push(line); line = word; } else line = next; }
      lines.push(line);
    }
    const wide = Math.max(...lines.map((l) => ctx.measureText(l).width)), w = d.w > 0 ? d.w : wide, h = d.h > 0 ? d.h : d.line * lines.length;
    let x = d.x - d.ox * w, y = d.y - d.oy * h;
    if (d.rotation) { ctx.translate(x + w / 2, y + h / 2); ctx.rotate(d.rotation * Math.PI / 180); x = -w / 2; y = -h / 2; }
    if (d.back >>> 24) { ctx.fillStyle = css(d.back); ctx.beginPath(); ctx.roundRect(x - d.margins[0], y, w + d.margins[0] + d.margins[1], h, d.radius); ctx.fill(); }
    ctx.beginPath(); ctx.rect(x - 2, y - 2, w + 4, h + 4); ctx.clip();
    const show = Math.min(lines.length, Math.max(1, Math.floor(h / d.line + .3))), tall = show * d.line, cap = this.cap(ctx);
    let top = y + (d.valign === 'top' ? 0 : d.valign === 'bottom' ? h - tall : (h - tall) / 2);
    ctx.fillStyle = css(d.color);
    if (d.glow && d.glow.color >>> 24) { ctx.shadowColor = css(d.glow.color); ctx.shadowBlur = d.glow.size * 2; }
    for (const line of lines.slice(0, show)) {
      const lw = ctx.measureText(line).width;
      ctx.fillText(line, x + (d.align === 'center' ? (w - lw) / 2 : d.align === 'right' ? w - lw : 0), top + (d.line + cap) / 2);
      top += d.line;
    }
    ctx.restore();
  }

  fill(ctx, d) {
    let style = css(d.color);
    if (d.colorEnd !== undefined && d.colorEnd !== d.color) { const g = d.vertical ? ctx.createLinearGradient(0, d.y, 0, d.y + d.h) : ctx.createLinearGradient(d.x, 0, d.x + d.w, 0); g.addColorStop(0, style); g.addColorStop(1, css(d.colorEnd)); style = g; }
    ctx.fillStyle = style; ctx.beginPath();
    if (d.radius) ctx.roundRect(d.x, d.y, d.w, d.h, Math.min(d.radius, d.w / 2, d.h / 2)); else ctx.rect(d.x, d.y, d.w, d.h);
    ctx.fill();
  }

  // Things that never change on this screen, as one picture. bottom: it covers everything.
  async run(list, bottom) {
    const key = `${bottom} ${JSON.stringify(list)}`;
    if (!this.runs.has(key)) {
      const c = canvas(W, H), ctx = c.getContext('2d', { willReadFrequently: true });
      if (bottom) { ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H); }
      for (const d of list) await (d.draw === 'image' ? this.image(ctx, d) : d.draw === 'text' ? this.text(ctx, d) : this.fill(ctx, d));
      const image = ctx.getImageData(0, 0, W, H);
      this.runs.set(key, { id: this.pack.picture(image, bottom), light: this.lightness(image) });
    }
    return this.runs.get(key);
  }
  lightness(image) { return (x, y, w, h) => { let sum = 0, n = 0; for (let j = Math.max(0, y | 0); j < Math.min(H, y + h); j += 7) for (let i = Math.max(0, x | 0); i < Math.min(W, x + w); i += 7) { const at = (j * W + i) * 4; sum += image.data[at] * .3 + image.data[at + 1] * .6 + image.data[at + 2] * .1; n++; } return n ? sum / n : 0; }; }

  // Letters of one font at one size, ready to be put down in any colour.
  async font(path, px) {
    px = Math.round(Math.min(px, 120) * 4) / 4;
    const name = await this.face(path), key = `${name} ${px}`;
    if (this.fontIds.has(key)) return this.fontIds.get(key);
    if (this.pack.fonts.length >= 24) { this.note('more than 24 letter sizes'); return 0; }
    const c = canvas(px * 3 + 8, px * 3 + 8), ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.font = `${px}px "${name}"`; ctx.fillStyle = '#fff';
    const cap = this.cap(ctx), head = new Uint8Array(LETTERS.length * 12), view = new DataView(head.buffer), bits = [];
    const x0 = Math.ceil(px * .75), y0 = Math.ceil(px * 1.75);
    let at = 0;
    LETTERS.forEach((code, i) => {
      const letter = String.fromCodePoint(code), adv = ctx.measureText(letter).width;
      ctx.clearRect(0, 0, c.width, c.height); ctx.fillText(letter, x0, y0);
      const im = ctx.getImageData(0, 0, c.width, c.height).data;
      let l = c.width, r = 0, t = c.height, b = 0;
      for (let y = 0, a = 3; y < c.height; y++) for (let x = 0; x < c.width; x++, a += 4) if (im[a] > 7) { if (x < l) l = x; if (x >= r) r = x + 1; if (y < t) t = y; if (y >= b) b = y + 1; }
      const w = Math.min(255, Math.max(0, r - l)), h = Math.min(255, Math.max(0, b - t));
      view.setUint32(i * 12, at, true); head[i * 12 + 4] = w; head[i * 12 + 5] = h;
      if (w && h) { view.setInt16(i * 12 + 6, l - x0, true); view.setInt16(i * 12 + 8, t - y0, true); }
      view.setUint16(i * 12 + 10, Math.round(adv * 16), true);
      const one = new Uint8Array(w * h);
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) one[y * w + x] = im[((t + y) * c.width + l + x) * 4 + 3];
      bits.push(one); at += one.length;
    });
    const raw = new Uint8Array(head.length + at); raw.set(head);
    let o = head.length; for (const b of bits) { raw.set(b, o); o += b.length; }
    const { lz4 } = await import('./pack.js'), packed = lz4(raw), id = this.pack.fonts.length;
    this.pack.fonts.push({ data: packed.length < raw.length ? packed : raw, raw: raw.length, line: Math.round(px), cap: Math.round(cap), count: LETTERS.length });
    this.fontIds.set(key, id);
    return id;
  }

  // One entry of a row, as large as it gets. lit: as the chosen one.
  async item(d, op, title, lit) {
    const big = Math.max(op.scale, 1), size = lit ? op.scale : 1, bw = op.itemW * big, bh = op.itemH * big;
    // Both are kept at the size they are shown at; the program scales only on the way.
    const w = op.itemW * size, h = op.itemH * size;
    if (!(w >= 1 && h >= 1) || bw * bh > W * H * 4) return -1;
    const file = !d.wordy && (this.exists(d.file) ? d.file : this.exists(d.fallback) ? d.fallback : ''), key = `item ${lit} ${JSON.stringify([d, w, h, file || title])}`;
    if (this.runs.has(key)) return this.runs.get(key);
    const c = canvas(w, h), ctx = c.getContext('2d', { willReadFrequently: true });
    if (d.backImage && this.exists(d.backImage)) await this.image(ctx, { file: d.backImage, mode: 'size', area: [w * d.backRelative, h * d.backRelative], px: w / 2, py: h / 2, ox: .5, oy: .5, opacity: 1, color: d.backColor, radius: d.backRadius, cropPos: [.5, .5] });
    else if (d.backColor >>> 24) this.fill(ctx, { x: 0, y: 0, w, h, color: d.backColor, radius: d.backRadius * size });
    const pic = file && await this.open(file);
    let flags = 0;
    if (pic) {
      const look = { color: lit ? d.selected : d.color, colorEnd: lit ? d.selectedEnd : d.colorEnd, vertical: d.vertical, saturation: lit ? d.selectedSaturation : d.saturation, brightness: d.brightness, dimming: lit ? 1 : d.dimming };
      const draw = { file, mode: d.fit === 'fill' ? 'size' : d.fit === 'cover' ? 'cover' : 'contain', area: [w * d.relative, h * d.relative], px: w / 2, py: h / 2, ox: .5, oy: .5, opacity: 1, cropPos: d.cropPos, radius: d.radius * size, smooth: true, ...look };
      if (d.shadow) await this.image(ctx, { ...draw, color: 0x50000000, colorEnd: undefined, px: w / 2 + 4, py: h / 2 + 4 });
      await this.image(ctx, draw);
    } else {
      flags = 2;
      const back = lit ? d.textBackSelected : d.textBack;
      let px = d.px * size;
      ctx.font = `${px}px "${await this.face(d.font)}"`;
      const words = this.cased(d.text && !d.wordy ? d.text : title, d.letters), longest = Math.max(...words.split(/\s+/).map((v) => ctx.measureText(v).width), 1);
      if (longest > w * .96) px *= w * .96 / longest;
      await this.text(ctx, { text: words, x: w / 2, y: h / 2, ox: .5, oy: .5, w: w * d.textScale, h, font: d.font, px, line: px * 1.15, color: lit ? d.textSelected : d.textColor, back: back >>> 24 ? back : 0, margins: [0, 0], radius: d.textRadius, align: 'center', valign: 'center', letters: 'none' });
    }
    const id = this.pack.picture(ctx.getImageData(0, 0, c.width, c.height), false, flags);
    this.runs.set(key, id);
    return id;
  }
}

const words = (o) => { const a = new Array(28).fill(0); for (const [i, v] of Object.entries(o)) a[i] = Math.round(Number(v) || 0) | 0; return a; };

async function screen(paint, ops, place, note) {
  const out = [], made = { light: () => 0, early: [] };
  let run = [], first = true;
  const flush = async () => {
    if (!run.length && !first) return;
    const got = await paint.run(run.map(({ z, order, op, ...d }) => d), first);
    if (first) made.light = got.light;
    if (got.id >= 0) { const p = paint.pack.pics[got.id]; out.push(words({ 0: OP.pic, 1: 0, 2: p.x, 3: p.y, 4: p.w, 5: p.h, 6: got.id })); }
    first = false; run = [];
  };
  for (const o of ops) {
    if (o.op === 'still') { run.push(o); continue; }
    await flush();
    const at = { 2: o.x, 3: o.y, 4: o.w, 5: o.h };
    if (o.op === 'text') out.push(words({ 0: OP.text, 1: BIND[o.bind], ...at, 6: await paint.font(o.font, o.px), 7: o.color, 8: o.line, 9: SIDE[o.align], 10: SIDE[o.valign], 11: CASE[o.letters] || 0, 12: o.back, 13: o.margins[0], 14: o.margins[1], 15: o.radius, 16: o.ox * 256, 17: o.oy * 256, 18: o.wrap === false ? 1 : 0 }));
    else if (o.op === 'gamepic') out.push(words({ 0: OP.gamepic, 1: { contain: 0, cover: 1, size: 2 }[o.mode], 2: o.x, 3: o.y, 4: o.w, 5: o.h, 6: o.radius, 7: o.opacity * 255, 16: o.ox * 256, 17: o.oy * 256 }));
    else if (o.op === 'favorite') {
      const c = canvas(o.w, o.h), ctx = c.getContext('2d', { willReadFrequently: true });
      if (paint.exists(o.file)) await paint.image(ctx, { file: o.file, mode: 'contain', area: [o.w, o.h], px: o.w / 2, py: o.h / 2, ox: .5, oy: .5, opacity: 1, color: o.color, cropPos: [.5, .5] });
      else { ctx.fillStyle = css(o.color); ctx.beginPath(); for (let i = 0; i < 10; i++) { const r = (i & 1 ? .2 : .48) * o.w, a = i * Math.PI / 5 - Math.PI / 2; ctx.lineTo(o.w / 2 + r * Math.cos(a), o.h / 2 + r * Math.sin(a)); } ctx.fill(); }
      const id = paint.pack.picture(ctx.getImageData(0, 0, c.width, c.height));
      if (id >= 0) { const p = paint.pack.pics[id]; out.push(words({ 0: OP.favorite, 2: Math.round(o.x) + p.x, 3: Math.round(o.y) + p.y, 4: p.w, 5: p.h, 6: id })); }
    } else if (o.op === 'help' || o.op === 'clock' || o.op === 'status')
      out.push(words({ 0: OP[o.op], ...at, 6: await paint.font(o.font, o.px), 7: o.color, 8: o.icon ?? 0, 9: SIDE[o.align] || 0, 10: o.high || o.px, 11: CASE[o.letters] || 0, 12: o.back, 13: o.pad[0], 14: o.pad[1], 15: o.radius, 16: o.ox * 256, 17: o.oy * 256, 18: Math.max(o.gap || 0, o.op === 'help' ? 7 : 3), 19: Math.max(o.between || 0, 4), 20: o.padV[0], 21: o.padV[1] }));
    else if (o.op === 'list') {
      let sel = -1;
      if (o.selectorImage && paint.exists(o.selectorImage)) {
        const c = canvas(o.selW, o.selH), ctx = c.getContext('2d', { willReadFrequently: true });
        await paint.image(ctx, { file: o.selectorImage, mode: 'size', area: [c.width, c.height], px: 0, py: 0, ox: 0, oy: 0, opacity: 1, color: o.selector, colorEnd: o.selectorEnd, vertical: o.selectorVertical, tile: o.selectorTile, tileSize: [0, 0], cropPos: [.5, .5] });
        sel = paint.pack.picture(ctx.getImageData(0, 0, c.width, c.height));
      } else if (o.selector >>> 24 || o.selectorEnd >>> 24) {
        const c = canvas(o.selW, o.selH), ctx = c.getContext('2d', { willReadFrequently: true });
        paint.fill(ctx, { x: 0, y: 0, w: c.width, h: c.height, color: o.selector, colorEnd: o.selectorEnd, vertical: o.selectorVertical });
        sel = paint.pack.picture(ctx.getImageData(0, 0, c.width, c.height));
      }
      if (o.auto) { // A list the theme doesn't have: letters that show on what is behind.
        const light = made.light(o.x, o.y, o.w, o.h) > 140;
        o.color = light ? 0xb0101010 : 0xb0ffffff; o.second = o.color; o.selected = o.selectedSecond = light ? 0xffffffff : 0xff101010; o.hug = light ? 0xe0202020 : 0xe8f0f0f0;
      }
      out.push(words({ 0: OP.list, ...at, 6: await paint.font(o.font, o.px), 7: o.color, 8: o.second, 9: SIDE[o.align], 10: o.selected, 11: CASE[o.letters] || 0, 12: o.entry * F, 13: o.rows, 14: o.margin, 15: sel, 16: o.selX, 17: o.selY, 18: o.selH, 19: o.hug, 20: o.hugLeft, 21: o.hugRight, 22: o.hugRadius, 23: o.selectedSecond, 24: o.selW }));
    } else if (o.op === 'carousel' || o.op === 'grid') {
      const d = o.items, common = { 0: OP[o.op], ...at, 1: o.vertical ? 1 : 0, 6: await paint.font(d.font, d.px), 7: d.textColor, 8: d.textSelected, 9: o.itemW * F, 10: o.itemH * F, 11: CASE[d.letters] || 0, 12: o.scale * 256, 13: o.dim * 256 };
      if (o.op === 'carousel') out.push(words({ ...common, 14: o.step * F, 15: o.cross, 16: o.shiftX * F, 17: o.shiftY * F, 18: o.offX * F, 19: o.offY * F, 20: o.before * F, 21: o.after * F, 22: o.stacking, 23: Math.min(15, Math.ceil(o.count / 2) + 1 + Math.ceil(Math.abs(o.vertical ? o.shiftY : o.shiftX) / o.step)), 24: d.radius, 25: { contain: 0, cover: 1, fill: 2 }[d.fit] || 0, 26: d.backColor, 27: d.game ? 1 : 0 }));
      else {
        let sel = -1; const sw = o.itemW * Math.max(1, o.scale) * o.selectorScale, sh = o.itemH * Math.max(1, o.scale) * o.selectorScale;
        if (o.selectorColor >>> 24 && sw * sh < W * H * 2) {
          const c = canvas(sw, sh), ctx = c.getContext('2d', { willReadFrequently: true });
          if (paint.exists(o.selector)) await paint.image(ctx, { file: o.selector, mode: 'size', area: [c.width, c.height], px: 0, py: 0, ox: 0, oy: 0, opacity: 1, color: o.selectorColor, cropPos: [.5, .5], smooth: true, radius: o.selectorRadius });
          else paint.fill(ctx, { x: 0, y: 0, w: c.width, h: c.height, color: o.selectorColor, radius: o.selectorRadius });
          sel = paint.pack.picture(ctx.getImageData(0, 0, c.width, c.height));
        }
        out.push(words({ ...common, 14: o.gapX * F, 15: o.gapY * F, 16: o.edgeX * F, 17: o.edgeY * F, 18: o.columns, 19: o.rows * 256, 20: sel, 21: { bottom: 0, middle: 1, top: 2 }[o.selectorLayer] ?? 2, 22: Math.round(sw), 23: Math.round(sh), 24: d.radius, 25: { contain: 0, cover: 1, fill: 2 }[d.fit] || 0, 26: d.backColor, 27: d.game ? 1 : 0 }));
      }
      made.primary = o;
    }
  }
  await flush();
  return { ops: out, ...made };
}

// options: { variant, scheme, fontSize, subsets, view, list (the variant or view for plain lists), title, only: [system names], early }
export async function convert(files, options = {}, tell = () => {}) {
  const problems = new Map(), note = (what) => problems.set(what, (problems.get(what) || 0) + 1);
  const theme = openTheme(files), missing = new Map(), paint = new Painter(theme, note);
  const pick = { variant: options.variant, scheme: options.scheme, fontSize: options.fontSize, subsets: options.subsets, view: options.view };
  const esde = theme.kind === 'es-de', unknown = '_plumage';

  function elements(name, title, view, chosen, collection, words_) {
    const system = { theme: name || unknown, name: name || unknown, fullName: title, collection: collection ? 'auto' : '' };
    const result = resolve(theme, system, chosen), ctx = { missing: words_ ? new Map() : missing, title, theme: system.theme, exists: (p) => !!p && files.has(p) };
    return { list: esde ? result[view] : asEsde(result, view, ctx), ctx, result };
  }
  const primaryOf = (list) => list.filter((e) => ['carousel', 'grid', 'textlist'].includes(e.type) && !/^(false|0)$/.test(e.props.visible || '')).at(-1)?.type;

  // The plain list that our menu's pages need: a choice of the theme that has one.
  let listPick = pick, listFound = primaryOf(elements('snes', 'SNES', 'gamelist', pick, false, true).list) === 'textlist';
  if (options.list) { listPick = esde ? { ...pick, variant: options.list } : { ...pick, view: options.list }; listFound = true; }
  else if (!listFound) {
    const tries = esde ? theme.variants.map((v) => ({ ...pick, variant: v.name })) : (theme.views || []).map((v) => ({ ...pick, view: v.name }));
    let best = null;
    for (const t of tries) {
      const { list } = elements('snes', 'SNES', 'gamelist', t, false, true);
      if (primaryOf(list) !== 'textlist') continue;
      const media = list.filter((e) => (e.type === 'video' || e.props.imageType || e.props.metadata) && e.props.visible !== 'false').length;
      if (!best || media < best.media) best = { t, media };
    }
    if (best) { listPick = best.t; listFound = true; }
  }

  const lettering = (path) => !!path && new RegExp(`(^|/)[^/]*(logo|wheel|marquee|title|name|clearlogo)[^/]*(/|$)`, 'i').test(path);
  // On our own pages: the theme's words about the system whose art stands in are not true there.
  const plainWords = new Map();
  function ownWords(list, view, chosen, title, plain) {
    const key = `${view} ${JSON.stringify(chosen)}`;
    if (!plainWords.has(key)) plainWords.set(key, new Map(elements('snes', 'SNES', view, chosen, false, true).list.map((e) => [`${e.type} ${e.name}`, e.props.text || ''])));
    const there = plainWords.get(key);
    const isName = (e, text) => { const other = there.get(`${e.type} ${e.name}`) || ''; return text === title || STAND_IN_NAME.test(text) || other !== text && other.length < 45 && /nintendo|snes/i.test(other); };
    // The largest of them is the title.
    const heading = list.filter((e) => e.type === 'text' && !e.props.metadata && !e.props.systemdata && !/^(false|0)$/.test(e.props.visible || '') && isName(e, (e.props.text || '').trim()) && (e.props.text || '').trim())
      .sort((a, b) => parseFloat(b.props.fontSize || .045) - parseFloat(a.props.fontSize || .045))[0];
    return list.map((e) => {
      const text = (e.props.text || '').trim();
      if (e.type !== 'text' || e.props.metadata || e.props.systemdata || !text) return e;
      const other = there.get(`${e.type} ${e.name}`) || '';
      if (e === heading) return { ...e, props: { ...e.props, text: title } };
      if (isName(e, text)) return { ...e, props: { ...e.props, text: '' } };
      return other === text && !plain ? e : { ...e, props: { ...e.props, text: '' } };
    });
  }

  // How the theme paints the entries of a row: 'none' in words, 'sign' as a cut-out logo, 'card' to the corners.
  let entryKind = null;
  async function entries() {
    if (entryKind) return entryKind;
    const { list, ctx } = elements('snes', 'SNES', 'system', pick, false, true), { primary } = layout(list, 'system', ctx);
    const file = primary?.items?.file, pic = file && files.has(file) ? await paint.open(file) : null;
    if (!pic) return entryKind = 'none';
    const c = paint.shape(pic, 64, 64, { smooth: true }), d = c.getContext('2d').getImageData(0, 0, 64, 64).data;
    let clear = 0;
    for (let i = 3; i < d.length; i += 4) if (d[i] < 32) clear++;
    return entryKind = clear > d.length / 4 * .3 ? 'sign' : 'card';
  }

  let plainFont;
  async function place(key, title, name, root, exact) {
    const auto = root && /^auto-|collection|allgames|lastplayed|favorites/.test(name), at = { key, screens: [null, null, null], item: [-1, -1], flags: root ? 1 : 0 };
    const one = async (view, chosen, plain) => {
      let { list, ctx } = elements(name, title, view, chosen, auto);
      if (root) list = ownWords(list, view, chosen, title, plain);
      // A theme's logo for "all games" says so. Our root says its own name, in the theme's letters.
      const textFont = list.find((e) => e.props.fontPath && (e.type === 'carousel' || e.type === 'textlist'))?.props.fontPath || list.find((e) => e.props.fontPath)?.props.fontPath || '';
      ctx.live = root; ctx.font = textFont; ctx.standIn = root || !name; ctx.plain = root && plain;
      const { ops, primary } = layout(list, view, ctx);
      let named = false;
      if (root || !name) for (const o of ops) {
        if (o.op !== 'still' || o.draw !== 'image' || !lettering(o.file)) continue;
        if (named) { o.lost = true; continue; }
        named = true;
        const bw = o.area[0] || o.area[1] * 3, bh = o.area[1] || o.area[0] / 3;
        const size = Math.min(bh * .62, bw / Math.max(4, title.length) * 1.5, 110);
        Object.assign(o, { op: 'text', bind: 'fullname', x: o.px, y: o.py, w: bw, h: bh, font: textFont, px: size, line: size * 1.2, color: o.color === 0xffffffff ? 0 : o.color, back: 0, margins: [0, 0], radius: 0, align: o.ox < .3 && bw < W * .9 ? 'left' : o.ox > .7 ? 'right' : 'center', valign: 'center', letters: 'none', wrap: false, tone: o.color, lost: false });
      }
      for (let i = ops.length; i--;) if (ops[i].lost) ops.splice(i, 1);
      if (primary && primary.op !== 'list' && view === 'system') {
        const d = primary.items;
        const signs = lettering(d.file) || /(^|\/)[^/]*(logo|wheel|marquee)/i.test(d.file || d.fallback), tile = primary.itemH < H * .6;
        d.wordy = (root && (signs || (tile && (!exact || !files.has(d.file))))) || (!name && lettering(d.fallback));
        if (root) d.text = '';
        if (d.wordy && tile && await entries() === 'card') { d.textColor = 0xffc8c8c8; d.textSelected = 0xffffffff; d.textBack = 0xff2a2a30; d.textBackSelected = 0xff3c3c46; d.textRadius = Math.max(d.radius, 6); d.px = Math.max(d.px, 18); d.textScale = .94; }
        if (!d.font) d.font = textFont;
      }
      if (view === 'gamelist' && plain && primary?.op !== 'list') {
        // No list in this theme: one of our own, where its games stand.
        const box = primary && primary.w > W * .3 && primary.h > H * .3 ? primary : { x: W * .1, y: H * .2, w: W * .8, h: H * .66 };
        const own = { op: 'list', auto: true, x: box.x + 12, y: Math.max(box.y, 40), w: box.w - 24, h: Math.min(box.h, 420 - Math.max(box.y, 40)), font: textFont, px: 20, entry: 36, align: 'left', margin: 10, letters: 'none', selector: 0, selectorEnd: 0, selX: 0, selY: 0, selW: 1, selH: 30, hugLeft: 10, hugRight: 10, hugRadius: 6 };
        own.rows = Math.max(1, Math.floor(own.h / own.entry)); own.h = own.rows * own.entry;
        if (primary) ops.splice(ops.indexOf(primary), 1, own); else ops.push(own);
      }
      for (const o of ops) if (o.tone !== undefined && !(o.tone >>> 24 === 0) && o.color === 0) o.color = o.tone;
      return screen(paint, ops, at, note);
    };
    const sys = await one('system', pick, false);
    at.screens[0] = sys.ops;
    if (sys.primary) for (const lit of [0, 1]) at.item[lit] = await paint.item(sys.primary.items, sys.primary, title, !!lit);
    if (!root || key === 'root:play') at.screens[1] = (await one('gamelist', pick, false)).ops;
    const lines = await one('gamelist', listPick, true);
    at.screens[2] = lines.ops;
    if (lines.primary?.op === 'list') plainFont ??= lines.primary.font;
    if (!at.screens[1]) at.screens[1] = at.screens[2];
    paint.pack.places.push(at);
    tell(title);
    return at;
  }

  const early = [];
  for (const [id, title, same, near] of ROOTS) { const exact = pickName(theme, same); early.push(await place(`root:${id}`, title, exact || pickName(theme, near), true, !!exact)); }
  early.push(await place('any', ' ', '', true));
  for (const [name, title, names] of SYSTEMS) {
    if (options.only && !options.only.includes(name)) continue;
    await place(`sys:${name}`, title, pickName(theme, names), false);
  }

  // Search, "Add to" and the Start page: the letters of the plain lists, never a font of icons.
  paint.pack.plain = await paint.font(plainFont, 20);

  // ---- what goes into the start: Home, first Play, then as much as fits ----
  // START is what this file may add to the start, packed: with the program (246 KB) it
  // stays under our own menu's 605 KB, so a converted theme starts no later. What did not
  // fit is read once applications are ready.
  const title = options.title || theme.title || 'theme', room = (options.early ?? START) * 1024;
  const picsOf = (ops) => { const all = []; for (const o of ops || []) { if ([OP.pic, OP.favorite].includes(o[0])) all.push(o[6]); if (o[0] === OP.list) all.push(o[15]); if (o[0] === OP.grid) all.push(o[20]); } return all; };
  let letters = paint.pack.fonts;
  const write = (keep) => paint.pack.write(title, keep, early, undefined, letters);
  const packed = async (keep) => { const b = write(keep); return b.length > LIMIT.start ? Infinity : (await new Response(new Blob([b]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer()).byteLength; };
  const first = [...new Set(picsOf(early[0].screens[0]).filter((id) => id >= 0))];
  let keep = new Map(first.map((id) => [id, null])), fewer = 0;
  // Large letters leave their accents to the card first: nothing in English shows it.
  if (await packed(keep) > room) letters = letters.map((f) => f.line < 28 ? f : paint.pack.lighter(f, LETTERS, (code) => code < 0xc0 || code > 0x24f));
  // Home's own page always goes in, in fewer colours if it has to. The card brings all of them.
  for (const colours of [192, 144, 112, 88, 64, 48, 32, 20, 12]) {
    if (await packed(keep) <= room) break;
    fewer = colours;
    keep = new Map(first.map((id) => [id, paint.pack.coarser(id, colours)]));
  }
  if (await packed(keep) > room) { keep = new Map(); note('Home\'s first picture is too big for the start and comes with the card'); }
  const more = [...new Set([...early.slice(0, 9).flatMap((p) => p.item), ...picsOf(early[0].screens[2]), ...early.slice(1, 9).flatMap((p) => picsOf(p.screens[0])), ...early.flatMap((p) => picsOf(p.screens[2]))])].filter((id) => id >= 0 && !keep.has(id));
  let left = room - await packed(keep);
  for (const id of more) { const n = paint.pack.pics[id].data.length; if (n <= left) { keep.set(id, null); left -= n; } }
  // What going from one system to the next reads: its own pictures, not those it shares.
  const steps = [];
  let before = new Set();
  for (const p of paint.pack.places.filter((q) => q.key.startsWith('sys:'))) {
    const now = new Set([...picsOf(p.screens[0]), p.item[1]].filter((id) => id >= 0)), fresh = [...now].filter((id) => !before.has(id));
    steps.push([fresh.reduce((a, id) => a + paint.pack.pics[id].data.length, 0), fresh.reduce((a, id) => a + paint.pack.pics[id].raw, 0)]);
    before = now;
  }
  steps.sort((a, b) => a[0] - b[0]);
  const step = { usual: steps[steps.length >> 1] || [0, 0], most: steps[steps.length - 1] || [0, 0] };
  const full = paint.pack.write(title), start = write(keep);
  for (const face of paint.added) document.fonts.delete(face);
  if (full.length > LIMIT.pack) throw new Error('the finished pack is too big');
  return { full, start, report: { title, kind: theme.kind, ratio: theme.ratio, variants: theme.variants, schemes: theme.schemes, subsets: theme.subsets, views: theme.views, pick, list: listFound ? (esde ? listPick.variant : listPick.view) || 'default' : 'our own list',
    pictures: paint.pack.pics.length, fonts: paint.pack.fonts.length, places: paint.pack.places.length, full: full.length, start: start.length, packed: await packed(keep), fewer, light: letters !== paint.pack.fonts, step, rawPictures: paint.pack.pics.reduce((a, p) => a + p.raw, 0),
    missing: [...missing].sort((a, b) => b[1] - a[1]), problems: [...problems, ...theme.problems] } };
}
