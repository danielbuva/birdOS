// Where does a dropped file go? Nothing here touches the page or the network,
// so test-file-transfer-page.js runs it by itself. T comes from the same tables
// the library index and the launch table use (make-page.py).
"use strict";
const SYSTEMS = new Map(T.systems.map((s) => [s.folder, s]));
const suffix = (name) => (/\.[^./]+$/.exec(name.toLowerCase()) || [""])[0];
const leafOf = (path) => path.slice(path.lastIndexOf("/") + 1);
const folderOf = (path) => path.slice(0, path.lastIndexOf("/") + 1);
const stemOf = (path) => leafOf(path).replace(/\.[^.]+$/, "");
const JUNK = /(^|\/)(__MACOSX\/|\.|Thumbs\.db$|desktop\.ini$|(readme|license|changelog)[^/]*\.(md|txt)$)/i;
const EXTRA = new Set([".txt", ".nfo", ".jpg", ".jpeg", ".png", ".diz", ".url", ".md", ".html", ".xml", ".json", ".sfv", ".md5"]);
const BATTERY = new Set([".srm", ".rtc", ".flash", ".eep", ".eeprom"]);
const STATE = /\.state([0-9]+|\.auto)?(\.png)?$/i;
const DISC = new Set([".cue", ".gdi", ".iso", ".chd", ".cdi", ".pbp", ".cso", ".m3u", ".ccd"]);
const TRACK = new Set([".bin", ".img", ".iso", ".raw", ".wav", ".sub", ".ecm"]);
const ARCADE = ["FBNEO", "MAME", "NEOGEO", "CPS1", "CPS2", "CPS3", "NAOMI", "ATOMISWAVE", "HBMAME"];
// A battery file of these is the bare memory of the cartridge, whatever wrote it.
const BARE = new Set(["GB", "GBC", "GBA", "SNES", "FC", "MD", "MS", "GG", "PS"]);
const WHY = {
  state: "Save states only work in the emulator that made them. Send the normal save instead.",
  dsv: "DS saves can't be added here yet.",
  packed: "Unpack it first. Only ZIP files open here.",
  locked: "This ZIP has a password or can't be read by this browser. Unpack it first.",
  broken: "This ZIP is damaged or isn't one.",
  nogame: "Its game isn't on the handheld. Send the game first, or both together.",
  nosave: "This game keeps its saves in a way this handheld can't fill from here.",
  size: "This doesn't look like a plain save file.",
  old: "This card still uses the old save folders.",
  name: "Its name is too long.",
};

// A name exFAT can hold and the server accepts.
function cleanPath(path) {
  return path.normalize("NFC").split("/").filter(Boolean)
    .map((part) => part.replace(/[\x00-\x1f\x7f\\:*?"<>|]/g, "_").replace(/[. ]+$/, "") || "_").join("/");
}

const folderNames = new Map();
for (const s of T.systems) for (const name of [s.folder, ...s.aliases]) folderNames.set(name.toLowerCase(), "ROMS/" + s.folder);
for (const [folder, names] of Object.entries(T.media)) for (const name of [folder, ...names]) folderNames.set(name.toLowerCase(), "MEDIA/" + folder);
folderNames.set("bios", "ROMS/bios");
folderNames.set("roms", "");

// The nearest folder in its own path that names a place, and what is below it.
function namedFolder(path) {
  const parts = path.split("/");
  for (let i = parts.length - 2; i >= 0; i--) {
    const place = folderNames.get(parts[i].toLowerCase());
    if (place) return { place, rest: parts.slice(i + 1).join("/") };
  }
  return null;
}

const text = (data, at, n) => String.fromCharCode(...data.subarray(at, at + n));

// Which system a disc or a cartridge without a telling name is for.
async function lookInto(source, ext) {
  const head = await source.first(40000).catch(() => new Uint8Array());
  if (ext === ".chd") return text(head, 0, 8) === "MComprHD" && text(head, 0, 4096).includes("CHGD") ? ["DREAMCAST"] : null;
  if (ext === ".pbp") {
    // A PlayStation game packed for the PSP says so where its disc starts.
    const at = head.length > 40 ? new DataView(head.buffer, head.byteOffset).getUint32(36, true) : 0;
    if (!at || at > 16 << 20) return null;
    const name = text(await source.first(at + 10), at, 10);
    return name.startsWith("PSISOIMG") || name.startsWith("PSTITLEIMG") ? ["PS"] : ["PSP"];
  }
  if (text(head, 0x100, 4) === "SEGA") return ["MD"];
  for (const at of [0, 16, 24]) {
    const name = text(head, at, 16);
    if (name.startsWith("SEGADISCSYSTEM") || name.startsWith("SEGABOOTDISC")) return ["SEGACD"];
    if (name.startsWith("SEGA SEGASATURN")) return ["SATURN"];
    if (name.startsWith("SEGA SEGAKATANA")) return ["DREAMCAST"];
  }
  for (const [sector, skip] of [[2048, 0], [2352, 16], [2352, 24], [2336, 8]]) {
    const at = 16 * sector + skip;
    if (text(head, at + 1, 5) !== "CD001") continue;
    const name = text(head, at + 8, 32);
    if (name.startsWith("PLAYSTATION")) return ["PS"];
    if (name.startsWith("PSP GAME")) return ["PSP"];
    return null;
  }
  if (ext === ".bin" && [2048, 4096, 8192, 12288, 16384, 32768].includes(source.size)) return ["A2600"];
  return null;
}

const accepts = (ext) => T.systems.filter((s) => s.extensions.includes(ext)).map((s) => s.folder);

// Decide whether a ZIP is one game that stays packed, or a box to open.
async function openZip(item) {
  if (T.bios[leafOf(item.path).toLowerCase()]) return { keep: true };
  let entries;
  try { entries = (await zipEntries(item.source.file)).filter((e) => !JUNK.test(e.name)); }
  catch { return { bad: "broken" }; }
  const useful = entries.filter((e) => !EXTRA.has(suffix(e.name)));
  const open = () => entries.every((e) => e.readable) ? { entries } : { bad: "locked" };
  const has = (test) => useful.some((e) => test(suffix(e.name), e));
  if (has((ext) => ext === ".sh")) return { ...open(), port: true };
  if (has((ext) => DISC.has(ext) || BATTERY.has(ext) || ext === ".sav" || T.mediaRoutes[ext])) return open();
  const place = namedFolder(item.path);
  if (useful.length === 1) {
    const ext = suffix(useful[0].name);
    let folder = T.romRoutes[ext];
    if (!folder && accepts(ext).length && useful[0].readable) folder = ((await lookInto(useful[0], ext)) || [])[0];
    if (folder && SYSTEMS.get(folder).extensions.includes(".zip")) return { keep: true, folder };
    if (folder) return open();
  }
  if (place && place.place.startsWith("ROMS/")) return { keep: true };
  if (useful.length > 1 && useful.every((e) => T.romRoutes[suffix(e.name)] || T.bios[leafOf(e.name).toLowerCase()])) return open();
  if (has((ext) => [".exe", ".com", ".bat"].includes(ext))) return { keep: true, folder: "DOS" };
  return { keep: true, choices: ARCADE };
}

// items: [{path, source}]. card: {cores, games, saves}.
// Gives one task a file: {source, dest, kind, group, title} or {why} or {choices}.
async function sortFiles(items, card) {
  let files = [];
  const tasks = [], ports = [];
  const add = (item, kind, dest, more = {}) =>
    tasks.push({ source: item.source, from: item.path, kind, dest: dest && cleanPath(dest), title: stemOf(item.path), ...more });
  const refuse = (item, why) => tasks.push({ source: item.source, from: item.path, kind: "refused", title: leafOf(item.path), why: WHY[why] || why });

  for (const item of items) {
    if (JUNK.test(item.path)) continue;
    const ext = suffix(item.path);
    if ([".7z", ".rar", ".gz", ".xz", ".tar"].includes(ext)) { refuse(item, "packed"); continue; }
    if (ext !== ".zip") { files.push(item); continue; }
    const zip = await openZip(item);
    if (zip.bad) refuse(item, zip.bad);
    else if (zip.keep) files.push({ ...item, folder: zip.folder, choices: zip.choices });
    else {
      const box = folderOf(item.path) + stemOf(item.path) + "/";
      for (const entry of zip.entries) files.push({ path: box + entry.name, source: entry, box, port: zip.port });
    }
  }

  // Ports: a script, and beside it the folders it speaks of.
  const scripts = files.filter((f) => suffix(f.path) === ".sh").sort((a, b) => a.path.split("/").length - b.path.split("/").length);
  for (const script of scripts) {
    const base = folderOf(script.path);
    if (ports.some((p) => p.members.has(script))) continue;
    const words = new TextDecoder().decode(await script.source.first(65536)).toLowerCase();
    // A folder's name as a whole, so "port" isn't found in /roms/ports.
    const names = (name) => words.split(name).some((before, i, all) => i + 1 < all.length && !/\w$/.test(before) && !/^\w/.test(all[i + 1]));
    const members = new Set([script]);
    for (const f of files) {
      if (f === script || !f.path.startsWith(base)) continue;
      const rest = f.path.slice(base.length), top = rest.split("/")[0];
      if (f.box !== script.box) continue;
      if (script.port || (rest.includes("/") && names(top.toLowerCase()))) members.add(f);
    }
    ports.push({ base, members, title: stemOf(script.path) });
  }
  for (const port of ports) {
    for (const f of port.members) add(f, "port", "ROMS/Ports/" + f.path.slice(port.base.length), { group: "port:" + port.title, title: port.title });
    files = files.filter((f) => !port.members.has(f));
  }

  // Discs made of several files stay together.
  const byPath = new Map(files.map((f) => [f.path.toLowerCase(), f])), taken = new Set();
  for (const kind of [".m3u", ".cue", ".gdi", ".ccd"]) {
    for (const sheet of files.filter((f) => suffix(f.path) === kind)) {
      if (taken.has(sheet)) continue;
      const set = new Set([sheet]);
      const follow = async (file) => {
        const ext = suffix(file.path), words = new TextDecoder().decode(await file.source.first(65536));
        const names = ext === ".cue" ? [...words.matchAll(/^\s*FILE\s+"?(.+?)"?\s+\w+\s*$/gim)].map((m) => m[1])
          : ext === ".gdi" ? [...words.matchAll(/^\s*\d+\s+\d+\s+\d+\s+\d+\s+(?:"([^"]+)"|(\S+))/gm)].map((m) => m[1] || m[2])
          : ext === ".m3u" ? words.split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith("#"))
          : [".img", ".sub"].map((e) => stemOf(file.path) + e);
        for (const name of names) {
          const found = byPath.get((folderOf(file.path) + name.replace(/\\/g, "/").replace(/^\.\//, "")).toLowerCase());
          if (found && !set.has(found)) { set.add(found); if (DISC.has(suffix(found.path))) await follow(found); }
        }
      };
      await follow(sheet);
      if (kind === ".m3u" && set.size === 1) continue; // a playlist of songs, or of a disc already there
      if ([...set].some((f) => T.mediaRoutes[suffix(f.path)] === "LISTEN" && suffix(f.path) !== ".wav" && suffix(f.path) !== ".m3u")) continue;
      set.forEach((f) => taken.add(f));
      const place = namedFolder(sheet.path), track = [...set].find((f) => TRACK.has(suffix(f.path)) || suffix(f.path) === ".chd");
      const fits = kind === ".ccd" ? accepts(".cue") : accepts(suffix(sheet.path));
      let choice = place && place.place.startsWith("ROMS/") && place.place !== "ROMS/bios" ? [place.place.slice(5)] : null;
      if (!choice && fits.length === 1) choice = fits;
      if (!choice && track) for (const f of set) {
        if (TRACK.has(suffix(f.path)) || suffix(f.path) === ".chd") choice = await lookInto(f.source, suffix(f.path));
        if (choice) break;
      }
      const title = stemOf(sheet.path), base = folderOf(sheet.path);
      for (const f of set) {
        const rest = `${title}/${f.path.slice(base.length)}`, more = { group: "disc:" + sheet.path, title };
        if (choice) add(f, "game", `ROMS/${choice[0]}/${rest}`, { ...more, system: choice[0] });
        else add(f, "game", null, { ...more, rest, choices: fits });
      }
    }
  }
  files = files.filter((f) => !taken.has(f));

  const saves = [];
  for (const f of files) {
    const ext = suffix(f.path), name = leafOf(f.path), place = namedFolder(f.path);
    const inside = f.box ? f.path.slice(f.box.length) : name;
    if (STATE.test(name)) refuse(f, "state");
    else if (ext === ".dsv") refuse(f, "dsv");
    else if (BATTERY.has(ext) || [".sav", ".mcr", ".mcd"].includes(ext)) saves.push(f);
    else if (T.bios[name.toLowerCase()]) add(f, "bios", "ROMS/bios/" + T.bios[name.toLowerCase()]);
    else if (place && place.place === "ROMS/bios") add(f, "bios", "ROMS/bios/" + place.rest);
    else if (place && place.place.startsWith("ROMS/") && SYSTEMS.get(place.place.slice(5)).extensions.includes(ext))
      add(f, "game", `${place.place}/${place.rest}`, { system: place.place.slice(5) });
    else if (place && place.place.startsWith("MEDIA/") && T.mediaRoutes[ext] === place.place.slice(6))
      add(f, "media", `${place.place}/${place.rest}`);
    else if (f.folder || T.romRoutes[ext]) {
      const system = f.folder || T.romRoutes[ext];
      add(f, "game", `ROMS/${system}/${leafOf(inside)}`, { system });
    } else if (T.mediaRoutes[ext]) {
      // An album or a series stays in its own folder.
      const parts = f.path.split("/"), album = parts.length > 1 ? parts[parts.length - 2] + "/" : "";
      add(f, "media", `MEDIA/${T.mediaRoutes[ext]}/${album}${name}`);
    } else if (f.choices || accepts(ext).length) {
      const found = f.choices ? null : await lookInto(f.source, ext), fits = f.choices || accepts(ext);
      if (found && !fits.includes(found[0]))
        refuse(f, `${SYSTEMS.get(found[0]).name} doesn't open ${ext} files here. It opens ${SYSTEMS.get(found[0]).extensions.join(", ")}.`);
      else if (found) add(f, "game", `ROMS/${found[0]}/${name}`, { system: found[0] });
      else add(f, "game", null, { rest: name, choices: fits });
    } else if (!f.box || !EXTRA.has(ext)) tasks.push({ source: f.source, from: f.path, kind: "other", title: name, rest: name });
  }

  // A save belongs to a game with its name: on the card, or in this very drop.
  const games = new Map();
  for (const path of [...card.games, ...tasks.filter((t) => t.kind === "game" && t.dest).map((t) => t.dest)]) {
    const system = path.split("/")[1], key = stemOf(path).normalize("NFC").toLowerCase();
    if (!SYSTEMS.has(system) || !SYSTEMS.get(system).extensions.includes(suffix(path))) continue;
    if (!games.has(key)) games.set(key, new Set());
    games.get(key).add(path);
  }
  for (const f of saves) {
    const ext = suffix(f.path), place = namedFolder(f.path);
    let fits = [...(games.get(stemOf(f.path).normalize("NFC").toLowerCase()) || [])];
    const near = place && fits.filter((path) => path.startsWith(place.place + "/"));
    if (near && near.length) fits = near;
    const usable = fits.filter((path) => card.cores[path.split("/")[1]]);
    if (!card.saves) { refuse(f, "old"); continue; }
    if (!fits.length) { refuse(f, "nogame"); continue; }
    if (!usable.length) { refuse(f, "nosave"); continue; }
    let as = ext;
    if (!BATTERY.has(ext)) {
      const bare = usable.filter((path) => BARE.has(path.split("/")[1]) && (ext === ".sav") !== (path.split("/")[1] === "PS"));
      if (!bare.length) { refuse(f, "nosave"); continue; }
      if (f.source.size < 512 || f.source.size > 131072 || (f.source.size & (f.source.size - 1))) { refuse(f, "size"); continue; }
      usable.splice(0, usable.length, ...bare);
      as = ".srm";
    }
    const target = (path) => {
      const game = path.slice(5), system = game.split("/")[0];
      return `Saves/${card.cores[system]}_p2/${game}/${stemOf(path)}${as}`;
    };
    const note = usable.every((path) => BARE.has(path.split("/")[1])) ? "" :
      `Works if it was made with ${card.cores[usable[0].split("/")[1]].replace(/_/g, " ")}, the emulator this handheld uses here.`;
    if (usable.length === 1) add(f, "save", target(usable[0]), { system: usable[0].split("/")[1], note });
    else add(f, "save", null, { choices: usable, target, note });
  }
  for (const task of tasks)
    if (task.dest && task.dest.split("/").some((part) => bytes(part).length > 250)) { task.kind = "refused"; task.why = WHY.name; }
  return tasks;
}

// The person picked: a system for a game, a game for a save.
function settle(task, choice) {
  if (task.kind === "save") { task.dest = cleanPath(task.target(choice)); task.system = choice.split("/")[1]; }
  else if (task.kind === "other") task.dest = cleanPath("Downloads/" + task.rest);
  else { task.dest = cleanPath(`ROMS/${choice}/${task.rest}`); task.system = choice; }
}
