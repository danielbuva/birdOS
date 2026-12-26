// SPDX-License-Identifier: GPL-2.0-or-later
// Runs one look, the real birdOS menu built by build.py, in a page:
//   const menu = await load("weaver", canvas);
//   menu.button("right", true); menu.button("right", false); ... menu.destroy();
export const WIDTH = 720, HEIGHT = 480;
export const BUTTONS = {
	a: 305, b: 304, x: 308, y: 307, l1: 310, r1: 311, l2: 312, r2: 313, select: 314, start: 315, menu: 316,
	up: 544, down: 545, left: 546, right: 547,
};
const text = new TextDecoder(), bytes = new TextEncoder();
const NOENT = -2, BADF = -9;

// The files, a map from path to bytes. A folder is any path that others start with.
export function unpack(module) {
	const [card] = WebAssembly.Module.customSections(module, "card");
	return add(new Map(), card);
}

// Adds the files of a pack to the map: build.py's card, or the covers every look shares.
export function add(files, card) {
	const view = new DataView(card);
	for (let at = 0; at < card.byteLength;) {
		const name = view.getUint32(at, true), size = view.getUint32(at + 4, true);
		at += 8;
		files.set(text.decode(new Uint8Array(card, at, name)), new Uint8Array(card, at + name, size));
		at += name + size;
	}
	return files;
}

function system(files, now, date, memory) {
	const open = new Map();
	let next = 3;
	const u8 = (at, length) => new Uint8Array(memory().buffer, at, length);
	const string = (at) => {
		const all = new Uint8Array(memory().buffer);
		return text.decode(all.slice(at, all.indexOf(0, at)));
	};
	const place = (dir, at) => {
		const path = string(at), out = [];
		for (const part of (path[0] === "/" ? path : (open.get(dir)?.path ?? "") + "/" + path).split("/")) {
			if (part === "..") out.pop();
			else if (part && part !== ".") out.push(part);
		}
		return ("/" + out.join("/")).replace(/^\/storage\/bird-data\/(ROMS|MEDIA)(?=\/|$)/, (_, name) => "/storage/" + name.toLowerCase());
	};
	const folder = (path) => { for (const name of files.keys()) if (name.startsWith(path + "/")) return true; return false; };
	return {
		open(dir, name, flags) {
			const path = place(dir, name);
			let data = files.get(path);
			if (!data && !(flags & 0o100) && !folder(path) && path !== "/run/bird") return NOENT;
			if (!data && flags & 0o100 || data && flags & 0o1000) files.set(path, data = new Uint8Array(0));
			open.set(next, { path, at: 0, folder: !data, append: flags & 0o2000 });
			return next++;
		},
		close(fd) { open.delete(fd); },
		read(fd, to, length, at) {
			const file = open.get(fd);
			if (!file || file.folder) return file ? -21 : BADF;
			const data = files.get(file.path) ?? new Uint8Array(0), from = at < 0 ? file.at : at;
			const part = data.subarray(from, from + length);
			u8(to, part.length).set(part);
			if (at < 0) file.at += part.length;
			return part.length;
		},
		write(fd, from, length, at) {
			if (fd < 3) return length; // the menu's log
			const file = open.get(fd);
			if (!file || file.folder) return BADF;
			let data = files.get(file.path) ?? new Uint8Array(0);
			const to = at >= 0 ? at : file.append ? data.length : file.at;
			const grown = new Uint8Array(Math.max(data.length, to + length));
			grown.set(data);
			grown.set(u8(from, length), to);
			files.set(file.path, grown);
			if (at < 0) file.at = to + length;
			return length;
		},
		seek(fd, offset, whence) {
			const file = open.get(fd);
			if (!file) return BADF;
			file.at = offset + (whence === 2 ? files.get(file.path)?.length ?? 0 : whence === 1 ? file.at : 0);
			return file.at;
		},
		size(fd) { const file = open.get(fd); return file && !file.folder ? files.get(file.path)?.length ?? 0 : -1; },
		unlink(dir, name) { return files.delete(place(dir, name)) ? 0 : NOENT; },
		rename(dir, name, toDir, to) {
			const from = place(dir, name), data = files.get(from);
			if (!data) return NOENT;
			files.delete(from);
			files.set(place(toDir, to), data);
			return 0;
		},
		link() { return NOENT; },
		now, date,
	};
}

// The menu without a page: one program in its memory. turn() works until the menu has nothing to do.
export function start(module, files, now, date) {
	let wasm;
	const instance = new WebAssembly.Instance(module, { env: system(files, now, date, () => wasm.memory) });
	wasm = instance.exports;
	return {
		// { wait: ms until the next turn, -1 for none before a button } or { action }
		turn() {
			const action = wasm.run();
			return action === -1 ? { wait: wasm.wait() } : { action };
		},
		button: (name, down) => BUTTONS[name] !== undefined && !!wasm.button(BUTTONS[name], down ? 1 : 0),
		screen: () => new Uint8Array(wasm.memory.buffer, wasm.screen(), WIDTH * HEIGHT * 4),
		paint(context) {
			const rows = wasm.paint(), first = rows >>> 16, end = rows & 0xffff;
			if (!end) return false;
			const pixels = new Uint8ClampedArray(wasm.memory.buffer, wasm.pixels(), WIDTH * HEIGHT * 4);
			context.putImageData(new ImageData(pixels, WIDTH, HEIGHT), 0, 0, 0, first, WIDTH, end - first);
			return true;
		},
	};
}

/* options:
 *   base     where LOOK.wasm is (default: beside this file)
 *   files    [path, bytes] pairs put on the made-up card, such as a theme of one's own. reload() takes new ones
 *   onopen   ({ action, name, path }) when the person opened something: a game or film with its name and path,
 *            both "" for tools, apps and power. action is what the launcher ends with. The menu comes back by itself, as it does after a game.
 *   away     ms until it does (700)
 *   onfail   (error) when the menu breaks after it had started. It has stopped then
 *   onturn   (ms) how long each turn took, for measuring */
let covers;
export async function load(look, canvas, options = {}) {
	// Fetched with the first look somebody sees, and kept. Without it a look shows the pictures on its own card.
	const base = options.base ?? import.meta.url;
	covers ||= fetch(new URL("covers.bin", base)).then((r) => r.ok ? r.arrayBuffer() : null).catch(() => null);
	const answer = await fetch(new URL(look + ".wasm", options.base ?? import.meta.url));
	if (!answer.ok) throw new Error(`${look}: ${answer.status}`);
	const module = await (WebAssembly.compileStreaming && /application\/wasm/.test(answer.headers.get("content-type"))
		? WebAssembly.compileStreaming(answer) : answer.arrayBuffer().then((all) => WebAssembly.compile(all)));
	const files = unpack(module), shared = await covers;
	if (shared) add(files, shared);
	for (const [path, data] of options.files ?? []) files.set(path, data);
	const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
	if (zone) files.set("/storage/.config/bird-apps/clock/clock.tsv", bytes.encode(`bird-clock 1\nzone\t${zone}\n`));
	const first = new Map(files); // a file is never changed in place, so this keeps the card as it began
	canvas.width = WIDTH;
	canvas.height = HEIGHT;
	const context = canvas.getContext("2d", { alpha: false });
	const began = performance.now() - 1000;
	const boot = () => start(module, files, () => performance.now() - began, () => Date.now());
	let menu = boot(), timer = 0, frame = 0, gone = false, away = false, paused = false, started = false;

	function turn() {
		try { work(); } catch (error) {
			gone = true;
			if (!started || !options.onfail) throw error;
			options.onfail(error);
		}
	}
	function work() {
		clearTimeout(timer);
		timer = 0;
		if (gone || away || paused || document.hidden) return;
		const from = performance.now(), { wait, action } = menu.turn();
		options.onturn?.(performance.now() - from);
		frame ||= requestAnimationFrame(() => { frame = 0; if (!gone) menu.paint(context); });
		if (action === undefined) {
			if (wait >= 0) timer = setTimeout(turn, Math.min(wait, 2 ** 31 - 1));
			return;
		}
		// The menu left to open something. What it shows stays until it starts again and finds its place.
		away = true;
		const asked = files.get("/run/bird/bird-launch-request");
		const [, , name = "", path = ""] = action === 10 && asked ? text.decode(asked).split("\n") : []; // kind, core, name, path
		options.onopen?.({ action, name, path });
		timer = setTimeout(() => {
			files.delete("/run/bird/bird-launch-request");
			cancelAnimationFrame(frame);
			frame = 0;
			menu = boot();
			away = false;
			turn();
		}, options.away ?? 700);
	}
	const shown = () => { if (!document.hidden && !away) turn(); };
	document.addEventListener("visibilitychange", shown);
	turn();
	started = true;
	return {
		button(name, down) { if (!gone && !away && menu.button(name, down)) turn(); },
		// Starts the menu again with these files changed, as a card with a new theme would.
		reload(changed) {
			if (gone) return;
			clearTimeout(timer);
			for (const [path, data] of changed) first.set(path, data);
			files.clear(); // and what the menu wrote since, such as where it was
			for (const [path, data] of first) files.set(path, data);
			menu = boot();
			away = false;
			turn();
		},
		// Stands still while nobody can see it, and goes on where it was.
		pause(on) { paused = on; if (!on && !away) turn(); },
		destroy() {
			gone = true;
			clearTimeout(timer);
			cancelAnimationFrame(frame);
			document.removeEventListener("visibilitychange", shown);
			menu = null;
			files.clear();
		},
	};
}
