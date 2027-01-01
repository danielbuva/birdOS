#!/usr/bin/env python3
"""AE1: separate selected transfer bytes and output size using the real composer."""
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
node = shutil.which("node")
if not node:
    print("SKIP: Node required for the existing browser composer")
    sys.exit(77)
source = (ROOT / "site/compose.js").read_text()
script = r"""
const assert = require("node:assert/strict");
const {gzipSync, gunzipSync} = require("node:zlib");
const {createHash} = require("node:crypto");
const raw = [
  Buffer.alloc(32 * 1024, 65),
  Buffer.alloc(32 * 1024, 66),
  Buffer.alloc(32 * 1024, 67),
  Buffer.alloc(48 * 1024, 68),
];
const names = ["base", "common", "a", "b"];
const bodies = raw.map(b => gzipSync(b));
const parts = names.map((file, i) => ({
  file, ...(i ? {pack: file} : {}), raw: raw[i].length,
  bytes: bodies[i].length,
  sha256: createHash("sha256").update(bodies[i]).digest("hex"),
}));
const plan = {schema: 1, packs: {common: {}, a: {}, b: {}}, parts};

async function replay(selected) {
  const reads = [], progress = [];
  const blob = await birdCompose.compose(plan, selected, {}, async file => {
    reads.push(file);
    const b = bodies[names.indexOf(file)];
    return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
  }, (done, total) => progress.push([done, total]));
  const keep = names.map((name, i) => !i || selected.includes(name));
  const requested = names.filter((_, i) => keep[i]);
  const transfer = bodies.reduce((sum, b, i) => sum + (keep[i] ? b.length : 0), 0);
  const expected = Buffer.concat(raw.map((b, i) => keep[i] ? b : Buffer.alloc(b.length)));
  const result = Buffer.from(await blob.arrayBuffer());
  assert.deepEqual(reads, requested);
  assert.deepEqual(progress.at(-1), [transfer, transfer]);
  assert.deepEqual(gunzipSync(result), expected);
  const selectedLogical = raw.reduce((sum, b, i) => sum + (keep[i] ? b.length : 0), 0);
  const synthesized = result.length - transfer;
  console.log(JSON.stringify({selected, reads, transfer, gzipOutput:result.length,
    synthesized, rawImage:expected.length, selectedLogical}));
  return {transfer, synthesized, selectedLogical, rawSize: expected.length};
}
(async () => {
  const minimal = await replay(["common","a"]);
  const full = await replay(["common","a","b"]);
  assert.equal(minimal.rawSize, full.rawSize);
  assert.equal(full.transfer - minimal.transfer, bodies[3].length);
  assert.equal(full.selectedLogical - minimal.selectedLogical, raw[3].length);
  assert(minimal.synthesized > 0);
  assert.equal(full.synthesized, 0);
  console.log("PASS exact ordinary in-memory selection and shared provider requested once");
})().catch(e => { console.error(e); process.exit(1); });
"""
subprocess.run([node, "-e", source + "\n" + script], check=True, timeout=20)
