// Reads a ZIP a piece at a time, straight from the file on this computer, and
// writes a plain one for the copy of all saves. The browser itself inflates.
"use strict";
class ZipError extends Error {}

async function zipEntries(file) {
  const tail = new Uint8Array(await file.slice(Math.max(0, file.size - 66000)).arrayBuffer());
  const base = file.size - tail.length, view = new DataView(tail.buffer);
  let end = tail.length - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new ZipError("not a ZIP");
  let count = view.getUint16(end + 10, true), size = view.getUint32(end + 12, true), start = view.getUint32(end + 16, true);
  if (end >= 20 && view.getUint32(end - 20, true) === 0x07064b50) {
    const at = Number(view.getBigUint64(end - 12, true));
    const big = new DataView(await file.slice(at, at + 56).arrayBuffer());
    if (big.byteLength < 56 || big.getUint32(0, true) !== 0x06064b50) throw new ZipError("damaged ZIP");
    count = Number(big.getBigUint64(32, true));
    size = Number(big.getBigUint64(40, true));
    start = Number(big.getBigUint64(48, true));
  }
  if (start + size > base + end) throw new ZipError("damaged ZIP");
  const list = new Uint8Array(await file.slice(start, start + size).arrayBuffer()), look = new DataView(list.buffer), entries = [];
  for (let at = 0, i = 0; i < count; i++) {
    if (at + 46 > list.length || look.getUint32(at, true) !== 0x02014b50) throw new ZipError("damaged ZIP");
    const flags = look.getUint16(at + 8, true), method = look.getUint16(at + 10, true);
    const nameSize = look.getUint16(at + 28, true), extraSize = look.getUint16(at + 30, true);
    let packed = look.getUint32(at + 20, true), whole = look.getUint32(at + 24, true), offset = look.getUint32(at + 42, true);
    const rawName = list.subarray(at + 46, at + 46 + nameSize);
    for (let x = at + 46 + nameSize, stop = x + extraSize; x + 4 <= stop;) {
      const id = look.getUint16(x, true), n = look.getUint16(x + 2, true);
      if (id === 1) {
        let y = x + 4;
        const next = () => { const value = Number(look.getBigUint64(y, true)); y += 8; return value; };
        if (whole === 0xffffffff) whole = next();
        if (packed === 0xffffffff) packed = next();
        if (offset === 0xffffffff) offset = next();
      }
      x += 4 + n;
    }
    let name;
    try { name = new TextDecoder("utf-8", { fatal: true }).decode(rawName); }
    catch { name = new TextDecoder("latin1").decode(rawName); }
    const time = look.getUint16(at + 12, true), date = look.getUint16(at + 14, true);
    const when = new Date((date >> 9) + 1980, (date >> 5 & 15) - 1, date & 31, time >> 11, time >> 5 & 63, (time & 31) * 2);
    at += 46 + nameSize + extraSize + look.getUint16(at + 32, true);
    name = name.replace(/\\/g, "/");
    if (name.endsWith("/")) continue;
    entries.push(new ZipEntry(file, { name, size: whole, packed, offset, method, locked: !!(flags & 1), time: when.getTime() || 0 }));
  }
  return entries;
}

// Looks like a File to the rest of the page: size, time, first bytes, pieces.
class ZipEntry {
  constructor(file, fields) { Object.assign(this, fields); this.file = file; }
  get readable() { return !this.locked && (this.method === 0 || (this.method === 8 && typeof DecompressionStream !== "undefined")); }
  async stream() {
    const head = new DataView(await this.file.slice(this.offset, this.offset + 30).arrayBuffer());
    if (head.byteLength < 30 || head.getUint32(0, true) !== 0x04034b50) throw new ZipError("damaged ZIP");
    const start = this.offset + 30 + head.getUint16(26, true) + head.getUint16(28, true);
    const raw = this.file.slice(start, start + this.packed).stream();
    return this.method ? raw.pipeThrough(new DecompressionStream("deflate-raw")) : raw;
  }
  async first(n) {
    const reader = (await this.stream()).getReader(), parts = [];
    let got = 0;
    while (got < n) {
      const { value, done } = await reader.read();
      if (done) break;
      parts.push(value);
      got += value.length;
    }
    reader.cancel().catch(() => {});
    return joined(...parts).subarray(0, n);
  }
  async *pieces(size, skip = 0) {
    const reader = (await this.stream()).getReader();
    let held = [], got = 0, total = 0;
    for (;;) {
      let { value, done } = await reader.read();
      if (done) break;
      total += value.length;
      if (total > this.size) throw new ZipError("damaged ZIP");
      if (skip) {
        const cut = Math.min(skip, value.length);
        value = value.subarray(cut);
        skip -= cut;
      }
      while (value.length) {
        const part = value.subarray(0, size - got);
        held.push(part);
        got += part.length;
        value = value.subarray(part.length);
        if (got === size) { yield held; held = []; got = 0; }
      }
    }
    if (total !== this.size) throw new ZipError("damaged ZIP");
    if (got) yield held;
  }
}

class PlainFile {
  constructor(file) { this.file = file; this.size = file.size; this.time = file.lastModified; this.readable = true; }
  async first(n) { return new Uint8Array(await this.file.slice(0, n).arrayBuffer()); }
  async *pieces(size, skip = 0) {
    for (let at = skip; at < this.size; at += size) yield [this.file.slice(at, at + size)];
  }
}

const CRC = new Uint32Array(256).map((_, n) => {
  for (let i = 0; i < 8; i++) n = n & 1 ? n >>> 1 ^ 0xedb88320 : n >>> 1;
  return n;
});

// files: [name, bytes, time]. Saves are small, so nothing is packed.
function zipOf(files) {
  const parts = [], list = [];
  let at = 0;
  for (const [name, data, time] of files) {
    let crc = 0xffffffff;
    for (const b of data) crc = CRC[(crc ^ b) & 255] ^ crc >>> 8;
    const raw = bytes(name), when = new Date(time), head = new DataView(new ArrayBuffer(26));
    head.setUint16(0, 20, true);
    head.setUint16(2, 0x800, true);
    head.setUint16(6, when.getHours() << 11 | when.getMinutes() << 5 | when.getSeconds() >> 1, true);
    head.setUint16(8, Math.max(0, when.getFullYear() - 1980) << 9 | when.getMonth() + 1 << 5 | when.getDate(), true);
    head.setUint32(10, ~crc >>> 0, true);
    head.setUint32(14, data.length, true);
    head.setUint32(18, data.length, true);
    head.setUint16(22, raw.length, true);
    const common = new Uint8Array(head.buffer), rest = new DataView(new ArrayBuffer(14));
    rest.setUint32(10, at, true);
    parts.push(new Uint8Array([80, 75, 3, 4]), common, raw, data);
    list.push(new Uint8Array([80, 75, 1, 2, 20, 0]), common, new Uint8Array(rest.buffer).subarray(0, 14), raw);
    at += 30 + raw.length + data.length;
  }
  const size = list.reduce((n, p) => n + p.length, 0), end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true);
  end.setUint16(8, files.length, true);
  end.setUint16(10, files.length, true);
  end.setUint32(12, size, true);
  end.setUint32(16, at, true);
  return new Blob([...parts, ...list, end], { type: "application/zip" });
}
