// The page's half of bird-seal.h: turn the code into a key, and prove each
// request with it. A page on a plain http address has no crypto.subtle, so
// SHA-256 is written out here (FIPS 180-4).
"use strict";
const SHA_K = new Uint32Array(64), SHA_H = new Uint32Array(8);
{
  // The constants are the first bits of the roots of the first primes.
  let n = 2, found = 0;
  const bits = (root) => Math.floor((root % 1) * 4294967296);
  for (; found < 64; n++) {
    let prime = true;
    for (let d = 2; d * d <= n; d++) if (n % d === 0) prime = false;
    if (!prime) continue;
    if (found < 8) SHA_H[found] = bits(Math.sqrt(n));
    SHA_K[found++] = bits(Math.cbrt(n));
  }
}
const SHA_W = new Uint32Array(64);

function sha256(data) {
  const size = data.length, padded = new Uint8Array(((size + 72) >> 6) << 6), h = new Uint32Array(SHA_H), w = SHA_W;
  padded.set(data);
  padded[size] = 128;
  const view = new DataView(padded.buffer);
  view.setUint32(padded.length - 8, Math.floor(size / 536870912));
  view.setUint32(padded.length - 4, size << 3);
  for (let at = 0; at < padded.length; at += 64) {
    for (let i = 0; i < 16; i++) w[i] = view.getUint32(at + 4 * i);
    for (let i = 16; i < 64; i++) {
      const a = w[i - 15], b = w[i - 2];
      w[i] = w[i - 16] + w[i - 7] + ((a >>> 7 | a << 25) ^ (a >>> 18 | a << 14) ^ a >>> 3) +
        ((b >>> 17 | b << 15) ^ (b >>> 19 | b << 13) ^ b >>> 10);
    }
    let [a, b, c, d, e, f, g, i] = h;
    for (let r = 0; r < 64; r++) {
      const x = i + ((e >>> 6 | e << 26) ^ (e >>> 11 | e << 21) ^ (e >>> 25 | e << 7)) + (e & f ^ ~e & g) + SHA_K[r] + w[r] | 0;
      const y = ((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10)) + (a & b ^ a & c ^ b & c) | 0;
      i = g; g = f; f = e; e = d + x | 0; d = c; c = b; b = a; a = x + y | 0;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += i;
  }
  const out = new Uint8Array(32), answer = new DataView(out.buffer);
  h.forEach((value, i) => answer.setUint32(4 * i, value));
  return out;
}

const bytes = (text) => new TextEncoder().encode(text);
const hex = (data) => Array.from(data, (b) => b.toString(16).padStart(2, "0")).join("");
const joined = (...parts) => {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const part of parts) { out.set(part, at); at += part.length; }
  return out;
};

function hmac(key, data) {
  const inner = new Uint8Array(64).fill(0x36), outer = new Uint8Array(64).fill(0x5c);
  key.forEach((b, i) => { inner[i] ^= b; outer[i] ^= b; });
  return sha256(joined(outer, sha256(joined(inner, data))));
}

class Refused extends Error {}

class Handheld {
  static async meet(code) {
    const answer = await fetch("/api/hello", { cache: "no-store" });
    const salt = (await answer.text()).trim(), self = new Handheld();
    const first = sha256(bytes(`bird-phone 1\n${salt}\n${code}`));
    let key = first;
    for (let i = 0; i < 20000; i++) key = sha256(joined(key, first));
    self.key = key;
    self.name = hex(crypto.getRandomValues(new Uint8Array(8)));
    self.number = 0;
    self.about = await (await self.post("/api/open", "")).text();
    return self;
  }
  proof(method, path, length, hash) {
    const start = `${this.name}\n${this.number}\n`, short = `${this.name}.${this.number++}.`;
    return short + hex(hmac(this.key, bytes(`${start}${method}\n${path}\n${length}\n${hash}`))).slice(0, 32);
  }
  // body: text, whose hash is part of the proof, or the pieces of an upload.
  async post(path, body) {
    const whole = typeof body === "string" ? bytes(body) : new Blob(body);
    const hash = whole instanceof Blob ? "" : hex(sha256(whole));
    const headers = { "X-Bird": this.proof("POST", path, whole.size ?? whole.length, hash) };
    if (hash) headers["X-Body"] = hash;
    const answer = await fetch(path, { method: "POST", headers, body: whole, cache: "no-store" });
    if (answer.status === 403) throw new Refused("code");
    if (!answer.ok) throw new Error(`answer ${answer.status}`);
    return answer;
  }
  async ask(path, body) { return (await this.post(path, body)).text(); }
  link(path) {
    const target = "/api/file?" + encodeURIComponent(path).replace(/%2F/g, "/");
    return `${target}&x=${this.proof("GET", target, 0, "")}`;
  }
  // A secret travels as "NONCE.HEX". A new nonce each time, so no key stream repeats.
  hide(text) {
    const data = bytes(text), nonce = hex(crypto.getRandomValues(new Uint8Array(8)));
    for (let i = 0, block; i < data.length; i++) {
      if (i % 32 === 0) block = hmac(this.key, bytes(`secret\n${nonce}\n${i / 32}`));
      data[i] ^= block[i % 32];
    }
    return `${nonce}.${hex(data)}`;
  }
}
