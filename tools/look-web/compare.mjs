#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-or-later
// Does a look in WebAssembly draw what the same look draws as a native program?
// Plays tools/LOOK/tour.txt in both, with the clock of tools/look/film.c, and
// compares every byte of every frame (30 a second).
// usage: node compare.mjs OUT [LOOK...]   OUT is what build.py wrote. Needs clang.
import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { start, unpack, WIDTH, HEIGHT } from "./look.mjs";

const HERE = import.meta.dirname, ROOT = path.join(HERE, "../..");
const SIZE = WIDTH * HEIGHT * 4;
const KEYS = { u: "up", d: "down", l: "left", r: "right", a: "a", b: "b", x: "x", y: "y", m: "menu", s: "start", t: "select", L: "l1", R: "r1", Z: "l2", C: "r2" };

function* frames(module, script, slow) {
	const lines = script.split("\n").map((line) => line.trim().split(/\s+/)).filter((words) => words.length > 1 && /^\d+$/.test(words[0]));
	let ms = 1000, count = 0, due = 1000, note = "";
	const menu = start(module, unpack(module), () => ms, () => ms + 1798143300000);
	const until = function* (to) {
		for (; Math.floor(count * 1000 / 30) + 1000 <= to; count++) {
			ms = Math.max(ms, Math.floor(count * 1000 / 30) + 1000);
			yield { screen: menu.screen(), note };
			note = "";
		}
		ms = to;
	};
	for (let next = null; ;) {
		const from = performance.now(), turn = menu.turn();
		slow.push(performance.now() - from);
		if (turn.action !== undefined) return;
		if (!next) {
			const line = lines.shift();
			due += line ? +line[0] : 400;
			next = line ? line.slice(1) : ["q"];
		}
		const end = turn.wait < 0 ? Infinity : ms + turn.wait;
		if (due > end) { yield* until(end); continue; }
		yield* until(Math.max(due, ms));
		const key = next[0][0];
		if (key === "q") return;
		if (key === "D" || key === "^") menu.button("down", key === "D");
		else if (KEYS[key]) { menu.button(KEYS[key], true); menu.button(KEYS[key], false); }
		next = null;
	}
}

async function compare(look, out, tmp) {
	const module = new WebAssembly.Module(fs.readFileSync(path.join(out, look + ".wasm")));
	const script = path.join(ROOT, "tools", look, "tour.txt"), film = path.join(tmp, "film"), root = path.join(tmp, look);
	for (const [name, data] of unpack(module)) {
		fs.mkdirSync(path.dirname(root + name), { recursive: true });
		fs.writeFileSync(root + name, data);
	}
	fs.symlinkSync("../roms", root + "/storage/bird-data/ROMS");
	fs.symlinkSync("../media", root + "/storage/bird-data/MEDIA");
	execFileSync("clang", ["-std=gnu11", "-O2", "-w", `-DBIRD_LOOK="${look}/look.h"`, "-o", film, path.join(ROOT, "tools/look/film.c")]);
	const native = spawn(film, [root, script], { stdio: ["ignore", "pipe", "ignore"] });
	const times = [], ours = frames(module, fs.readFileSync(script, "utf8"), times);
	let part = Buffer.alloc(0), at = 0, different = 0, first = "", extra = 0;
	for await (const chunk of native.stdout) {
		part = part.length ? Buffer.concat([part, chunk]) : chunk;
		for (; part.length >= SIZE; part = part.subarray(SIZE), at++) {
			const mine = ours.next();
			if (mine.done) { extra++; continue; }
			if (!at) continue; // the native film takes it between two steps of the start that a page never shows apart
			if (Buffer.compare(part.subarray(0, SIZE), mine.value.screen)) {
				let pixels = 0;
				for (let i = 0; i < SIZE; i += 4) if (part.readUInt32LE(i) !== Buffer.from(mine.value.screen.buffer, mine.value.screen.byteOffset, SIZE).readUInt32LE(i)) pixels++;
				first ||= `, first at ${at} (${pixels} pixels)`;
				different++;
			}
		}
	}
	let more = 0;
	while (!ours.next().done) more++;
	fs.rmSync(root, { recursive: true });
	times.sort((a, b) => a - b);
	const same = !different && !extra && !more && at > 30;
	console.log(`${look}: ${same ? "same" : "DIFFERENT"}, ${at} frames, ${different} differ${first}${extra || more ? `, native ${extra} longer, web ${more} longer` : ""}; longest turn ${times.at(-1).toFixed(1)} ms`);
	return same;
}

const [out, ...names] = process.argv.slice(2);
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "look-web-"));
let good = 0;
const looks = names.length ? names : Object.keys(JSON.parse(fs.readFileSync(path.join(out, "looks.json"))));
for (const look of looks) {
	try { good += await compare(look, out, tmp); } catch (error) { console.log(`${look}: FAILED ${error.stack}`); }
}
fs.rmSync(tmp, { recursive: true });
console.log(`${good} of ${looks.length} the same as the native program`);
process.exitCode = good === looks.length ? 0 : 1;
