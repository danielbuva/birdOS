// SPDX-License-Identifier: GPL-2.0-or-later
// The file our program draws from ("BLK1", docs/ES_THEMES.md): finished pictures, letters and
// lists of numbers. No text of the theme's is read on the handheld. The reader is
// launcher/plumage/pack.h, and both change together.

export const STRIP = 32, OP_WORDS = 28;

// ---- LZ4, block format ----

export function lz4(src) {
  const out = new Uint8Array(src.length + (src.length / 255 | 0) + 32), table = new Int32Array(1 << 15).fill(-1), n = src.length;
  const at4 = (i) => (src[i] | src[i + 1] << 8 | src[i + 2] << 16 | src[i + 3] << 24) >>> 0;
  let o = 0, i = 0, from = 0;
  const run = (left) => { for (; left >= 255; left -= 255) out[o++] = 255; out[o++] = left; };
  const literals = (end, match) => {
    const lit = end - from, token = o++;
    out[token] = Math.min(lit, 15) << 4 | (match < 0 ? 0 : Math.min(match, 15));
    if (lit >= 15) run(lit - 15);
    out.set(src.subarray(from, end), o); o += lit;
  };
  while (i + 12 < n) {
    const v = at4(i), h = Math.imul(v, 2654435761) >>> 17, was = table[h];
    table[h] = i;
    if (was < 0 || i - was > 65535 || at4(was) !== v) { i++; continue; }
    let len = 4;
    while (i + len < n - 5 && src[i + len] === src[was + len]) len++;
    literals(i, len - 4);
    out[o++] = i - was & 255; out[o++] = i - was >> 8;
    if (len - 4 >= 15) run(len - 19);
    i += len; from = i;
  }
  literals(n, -1);
  return out.slice(0, o);
}

// Only for what lz4() above wrote.
export function unlz4(src, size) {
  const out = new Uint8Array(size);
  let i = 0, o = 0;
  const run = (n) => { if (n === 15) { let b; do n += b = src[i++]; while (b === 255); } return n; };
  while (i < src.length) {
    const token = src[i++], lit = run(token >> 4);
    out.set(src.subarray(i, i + lit), o); o += lit; i += lit;
    if (i >= src.length) break;
    const back = src[i] | src[i + 1] << 8; i += 2;
    for (let n = run(token & 15) + 4; n--; o++) out[o] = out[o - back];
  }
  return out;
}

// ---- a picture: rows of 32 with 256 colours each ----

function strip(px, n, palette, index, colours = 256) {
  // px: premultiplied BGRA words. Few colours stay exact.
  const slots = new Int32Array(1024).fill(-1), seen = [];
  let last = -1, lastWord = 0, i = 0;
  for (; i < n; i++) {
    const v = px[i];
    if (last >= 0 && v === lastWord) { index[i] = last; continue; }
    let h = Math.imul(v, 2654435761) >>> 22;
    while (slots[h] >= 0 && seen[slots[h]] !== v) h = h + 1 & 1023;
    if (slots[h] < 0) { if (seen.length === colours) break; slots[h] = seen.length; seen.push(v); }
    last = slots[h]; lastWord = v; index[i] = last;
  }
  if (i === n) { seen.forEach((v, k) => { palette[k] = v; }); return; }
  const size = 1 << 16, key = new Int32Array(size).fill(-1), bin = new Int32Array(n), sum = [];
  let bins = 0;
  const S = new Float64Array(n * 5);
  for (i = 0; i < n; i++) {
    const v = px[i], k = (v >>> 27) << 18 | (v >>> 18 & 63) << 12 | (v >>> 10 & 63) << 6 | (v >>> 2 & 63);
    let h = Math.imul(k, 2654435761) >>> 16;
    while (key[h] >= 0 && sum[key[h]] !== k) h = h + 1 & size - 1;
    if (key[h] < 0) { key[h] = bins; sum[bins++] = k; }
    const b = key[h] * 5; bin[i] = key[h];
    S[b] += v & 255; S[b + 1] += v >>> 8 & 255; S[b + 2] += v >>> 16 & 255; S[b + 3] += v >>> 24; S[b + 4]++;
  }
  const mean = new Float32Array(bins * 4);
  for (i = 0; i < bins; i++) for (let c = 0; c < 4; c++) mean[i * 4 + c] = S[i * 5 + c] / S[i * 5 + 4];
  const measure = (ids) => {
    let count = 0; const m = [0, 0, 0, 0], q = [0, 0, 0, 0];
    for (const id of ids) { const w = S[id * 5 + 4]; count += w; for (let c = 0; c < 4; c++) { const x = mean[id * 4 + c]; m[c] += w * x; q[c] += w * x * x; } }
    let axis = 0, most = -1;
    const weight = [.6, 1.2, .9, 1];
    for (let c = 0; c < 4; c++) { const spread = (q[c] - m[c] * m[c] / count) * weight[c]; if (spread > most) { most = spread; axis = c; } }
    return { ids, axis, most: ids.length > 1 ? most : -1, mid: m[axis] / count, m, count };
  };
  const boxes = [measure(Int32Array.from({ length: bins }, (_, k) => k))];
  while (boxes.length < colours) {
    let worst = 0;
    for (let b = 1; b < boxes.length; b++) if (boxes[b].most > boxes[worst].most) worst = b;
    const box = boxes[worst];
    if (box.most <= 0) break;
    const low = [], high = [];
    for (const id of box.ids) (mean[id * 4 + box.axis] <= box.mid ? low : high).push(id);
    if (!low.length || !high.length) { box.most = -1; continue; }
    boxes[worst] = measure(low); boxes.push(measure(high));
  }
  boxes.sort((a, b) => (a.m[1] + a.m[2] + a.m[0]) / a.count - (b.m[1] + b.m[2] + b.m[0]) / b.count);
  const of = new Uint8Array(bins);
  boxes.forEach((box, b) => {
    const v = box.m.map((x) => Math.min(255, Math.round(x / box.count)));
    palette[b] = (v[3] * 0x1000000 + (v[2] << 16) + (v[1] << 8) + v[0]) >>> 0;
    for (const id of box.ids) of[id] = b;
  });
  for (i = 0; i < n; i++) index[i] = of[bin[i]];
}

const hash = (bytes) => { let a = 2166136261, b = 5381; for (let i = 0; i < bytes.length; i++) { a = Math.imul(a ^ bytes[i], 16777619); b = Math.imul(b, 33) + bytes[i] | 0; } return `${a >>> 0}.${b >>> 0}.${bytes.length}`; };
export const nameHash = (text) => { let a = 2166136261; for (const b of new TextEncoder().encode(text)) a = Math.imul(a ^ b, 16777619); return a >>> 0; };

export class Pack {
  constructor() { this.pics = []; this.same = new Map(); this.fonts = []; this.places = []; }

  // image: { data, width, height } as a canvas gives it. Only the part that shows is kept.
  picture(image, opaque = false, flags = 0) {
    const { data, width: w, height: h } = image;
    let x0 = 0, y0 = 0, x1 = w, y1 = h;
    if (!opaque) {
      x0 = w; y0 = h; x1 = 0; y1 = 0;
      for (let y = 0; y < h; y++) for (let x = 0, a = y * w * 4 + 3; x < w; x++, a += 4) if (data[a]) { if (x < x0) x0 = x; if (x >= x1) x1 = x + 1; if (y < y0) y0 = y; if (y >= y1) y1 = y + 1; }
      if (x1 <= x0) return -1;
    }
    const pw = x1 - x0, ph = y1 - y0, strips = Math.ceil(ph / STRIP), raw = new Uint8Array(strips * 1024 + pw * ph);
    const px = new Uint32Array(pw * STRIP);
    let solid = true;
    for (let s = 0; s < strips; s++) {
      const rows = Math.min(STRIP, ph - s * STRIP);
      for (let y = 0, o = 0; y < rows; y++) for (let x = 0, i = ((y0 + s * STRIP + y) * w + x0) * 4; x < pw; x++, i += 4, o++) {
        const a = opaque ? 255 : data[i + 3];
        if (a === 255) px[o] = (0xff000000 + (data[i] << 16) + (data[i + 1] << 8) + data[i + 2]) >>> 0;
        else { solid = false; px[o] = a ? (a * 0x1000000 + (Math.round(data[i] * a / 255) << 16) + (Math.round(data[i + 1] * a / 255) << 8) + Math.round(data[i + 2] * a / 255)) >>> 0 : 0; }
      }
      const palette = new Uint32Array(raw.buffer, s * 1024, 256);
      strip(px, pw * rows, palette, raw.subarray(strips * 1024 + s * STRIP * pw, strips * 1024 + (s * STRIP + rows) * pw));
    }
    const key = `${hash(raw)} ${pw}x${ph} ${x0} ${y0} ${flags}`;
    if (this.same.has(key)) return this.same.get(key);
    const packed = lz4(raw), id = this.pics.length;
    this.pics.push({ data: packed.length < raw.length ? packed : raw, raw: raw.length, w: pw, h: ph, x: x0, y: y0, flags: flags | (solid ? 1 : 0) });
    this.same.set(key, id);
    return id;
  }

  // The same picture in fewer colours, which packs smaller.
  coarser(id, colours) {
    const p = this.pics[id], strips = Math.ceil(p.h / STRIP), was = p.data.length < p.raw ? unlz4(p.data, p.raw) : p.data;
    const from = new Uint32Array(was.slice(0, strips * 1024).buffer), raw = new Uint8Array(p.raw), px = new Uint32Array(p.w * STRIP);
    for (let s = 0, at = strips * 1024; s < strips; s++) {
      const n = Math.min(STRIP, p.h - s * STRIP) * p.w;
      for (let i = 0; i < n; i++) px[i] = from[s * 256 + was[at + i]];
      strip(px, n, new Uint32Array(raw.buffer, s * 1024, 256), raw.subarray(at, at + n), colours);
      at += n;
    }
    const packed = lz4(raw);
    return { ...p, data: packed.length < raw.length ? packed : raw };
  }

  // The same letters without the shapes of those that keep() refuses. They take their room.
  lighter(font, letters, keep) {
    const was = font.data.length < font.raw ? unlz4(font.data, font.raw) : font.data, head = letters.length * 12;
    const out = was.slice(), view = new DataView(out.buffer);
    let o = head;
    letters.forEach((code, i) => {
      const from = head + view.getUint32(i * 12, true), n = out[i * 12 + 4] * out[i * 12 + 5];
      view.setUint32(i * 12, o - head, true);
      if (keep(code)) { out.set(was.subarray(from, from + n), o); o += n; } else out[i * 12 + 4] = out[i * 12 + 5] = 0;
    });
    const raw = out.slice(0, o), packed = lz4(raw);
    return { ...font, data: packed.length < raw.length ? packed : raw, raw: raw.length };
  }

  // keep: which pictures go in, or all of them; where it is a Map, what goes in for each.
  // places: which places.
  // spoil: changes the index before it is packed, for the tests.
  write(title, keep, places = this.places, spoil = () => {}, fonts = this.fonts) {
    const pics = keep ? this.pics.map((p, i) => keep.has(i) ? keep.get?.(i) || p : null) : this.pics;
    const ops = [], place = [];
    const known = new Map();
    const list = (screen) => {
      if (!screen) return [0, 0];
      const key = JSON.stringify(screen);
      if (!known.has(key)) { known.set(key, ops.length); ops.push(...screen); }
      return [known.get(key), screen.length];
    };
    for (const p of places) place.push([nameHash(p.key), ...list(p.screens[0]), ...list(p.screens[1]), ...list(p.screens[2]), p.item[0], p.item[1], p.flags || 0]);
    const words = 10 + pics.length * 7 + fonts.length * 6 + place.length * 10 + ops.length * OP_WORDS;
    const index = new Int32Array(words);
    const offPics = 10, offFonts = offPics + pics.length * 7, offPlaces = offFonts + fonts.length * 6, offOps = offPlaces + place.length * 10;
    index.set([pics.length, offPics, fonts.length, offFonts, place.length, offPlaces, ops.length, offOps, OP_WORDS, this.plain || 0]);
    place.flat().forEach((v, i) => { index[offPlaces + i] = v; });
    ops.forEach((op, i) => index.set(op, offOps + i * OP_WORDS));
    // The index is packed after it is known where everything lies, so it takes a second round.
    const blobs = [];
    let at = 0;
    pics.forEach((p, i) => {
      if (!p) { index.set([0, 0, 0, 0, 0, 0, 0], offPics + i * 7); return; }
      index.set([at, p.data.length, p.raw, p.w | p.h << 16, (p.x & 0xffff) | p.y << 16, p.flags, 0], offPics + i * 7);
      blobs.push(p.data); at += p.data.length;
    });
    fonts.forEach((f, i) => { index.set([at, f.data.length, f.raw, f.line, f.cap, f.count], offFonts + i * 6); blobs.push(f.data); at += f.data.length; });
    spoil(index);
    const packed = lz4(new Uint8Array(index.buffer)), head = new Uint32Array(16);
    const base = 64 + packed.length + 3 & ~3;
    head.set([0x314b4c42, 1, packed.length, index.byteLength, base, base + at]);
    const file = new Uint8Array(base + at), name = new TextEncoder().encode(title).slice(0, 39);
    file.set(new Uint8Array(head.buffer)); file.set(name, 24); file[63] = 0;
    file.set(packed, 64);
    let o = base;
    for (const b of blobs) { file.set(b, o); o += b.length; }
    return file;
  }
}
