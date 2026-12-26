"use strict";
const $ = (id) => document.getElementById(id);
const PIECE = 8 << 20, MANY = 400;
let hand, card = { cores: {}, games: [], saves: false }, tasks = [], stopped = false, busy = false;

const make = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};
const sizeText = (n) => n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${Math.round(n / 1e6)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`;
const counted = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
const dateText = (ms) => new Date(ms).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const note = (text) => { $("note").textContent = text; };

// ---- The door ----

async function enter(code) {
  code = code.toUpperCase().replace(/[^0-9A-Z]/g, "");
  $("wrong").textContent = "";
  try {
    hand = await Handheld.meet(code);
  } catch (error) {
    $("door").hidden = false;
    $("room").hidden = true;
    $("wrong").textContent = error instanceof Refused ? "That's not the code on the handheld." : "The handheld doesn't answer. Is file sharing still open on it?";
    $("code").focus();
    return;
  }
  readAbout(hand.about);
  $("door").hidden = true;
  $("room").hidden = false;
}

function readAbout(about) {
  for (const line of about.split("\n")) {
    const [key, a, b] = line.split("\t");
    if (key === "free") card.free = Number(a);
    if (key === "saves") card.saves = a === "1";
    if (key === "core") card.cores[a] = b;
  }
  $("space").textContent = `${sizeText(card.free)} free`;
}

function lost(error) {
  busy = false;
  $("sending").hidden = true;
  if (error instanceof Refused) {
    $("room").hidden = true;
    $("door").hidden = false;
    $("wrong").textContent = "The handheld has a new code.";
  } else note("The handheld doesn't answer. Open file sharing on it again, then reload this page.");
}

// ---- What was dropped ----

async function fromDrop(items) {
  const found = [], roots = [...items].map((i) => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
  const walk = async (entry, path) => {
    if (entry.isFile) {
      const file = await new Promise((done, bad) => entry.file(done, bad));
      found.push({ path: path + entry.name, source: new PlainFile(file) });
      return;
    }
    const reader = entry.createReader();
    for (;;) {
      const some = await new Promise((done, bad) => reader.readEntries(done, bad));
      if (!some.length) return;
      for (const one of some) await walk(one, `${path}${entry.name}/`);
    }
  };
  for (const root of roots) await walk(root, "");
  return found;
}

async function take(found) {
  if (busy || !found.length) return;
  busy = true;
  note("Looking at your files...");
  try {
    if (!card.games.length) {
      const answer = await fetch(hand.link("Bird/library/inventory.tsv"));
      if (answer.ok) card.games = (await answer.text()).split("\n").slice(1).map((l) => l.split("\t")[3]).filter((p) => p && p.startsWith("ROMS/"));
    }
    tasks = await sortFiles(found, card);
    await compare();
    note(tasks.length ? "" : "There was nothing in it that the handheld can use.");
  } catch (error) { lost(error); return; }
  busy = false;
  showPlan();
}

// What is already there under those names. Fills task.there with "size.time".
async function compare() {
  const open = tasks.filter((t) => t.dest && t.kind !== "refused" && t.there === undefined);
  for (let i = 0; i < open.length; i += 2000) {
    const some = open.slice(i, i + 2000);
    const lines = (await hand.ask("/api/stat", some.map((t) => t.dest).join("\n"))).split("\n");
    some.forEach((t, n) => { t.there = lines[n] || "-"; });
  }
  for (const t of open) {
    if (t.there === "-") continue;
    if (t.there === "d" || t.there === "name") { t.kind = "refused"; t.why = "It can't be put there."; continue; }
    t.same = Number(t.there.split(".")[0]) === t.source.size;
    if (t.kind === "save" && t.same) {
      // Two saves of one game always have the same size. Only the bytes tell.
      const answer = await fetch(hand.link(t.dest));
      const theirs = new Uint8Array(await answer.arrayBuffer()), ours = await t.source.first(t.source.size);
      t.same = answer.ok && theirs.length === ours.length && theirs.every((b, i) => b === ours[i]);
    }
  }
}

const KEPT_IN_PORT = /(^|\/)(saves?|savedata|conf|config)\/|\.(sav|save|cfg|ini)$/i;

// What will happen to a task: "ask", "send", "there" (already), "keep" or "refused".
function fate(t) {
  if (t.kind === "refused") return "refused";
  if (t.skip) return "keep";
  if (!t.dest) return "ask";
  if (t.there === "-") return "send";
  if (t.kind === "port") {
    const all = tasks.filter((o) => o.group === t.group);
    if (all.every((o) => o.same)) return "there";
    if (KEPT_IN_PORT.test(t.dest)) return "there";
    return all[0].replace === undefined ? "clash" : all[0].replace ? "send" : "keep";
  }
  if (t.same) return "there";
  return t.replace === undefined ? "clash" : t.replace ? "send" : "keep";
}

const PLACE = { port: "Ports", bios: "BIOS files", save: "Saves", other: "Downloads" };
const placeOf = (t) => PLACE[t.kind] || (t.kind === "media" ? { LISTEN: "Music", READ: "Books", WATCH: "Films" }[t.dest.split("/")[1]] : SYSTEMS.get(t.system).name);

function groupBy(list, key) {
  const groups = new Map();
  for (const one of list) { const k = key(one); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(one); }
  return groups;
}
// A disc or a port is one thing, however many files it has.
const things = (list) => [...groupBy(list, (t) => t.group || t.from).values()];
const namesOf = (list) => { const t = things(list).map((g) => g[0].title); return t.slice(0, 3).join(", ") + (t.length > 3 ? ` and ${t.length - 3} more` : ""); };

function pick(options, done) {
  const select = make("select");
  select.append(new Option("Choose...", "", true), ...options.map(([value, label]) => new Option(label, value)));
  select.onchange = () => done(select.value);
  return select;
}

function showPlan() {
  const plan = $("plan"), rows = [], by = groupBy(tasks, fate), of = (k) => by.get(k) || [];
  const row = (head, detail, ...tools) => {
    const about = make("div", {}, make("h2", { textContent: head }), make("p", { className: "dim", textContent: detail }));
    rows.push(make("div", { className: tools.length ? "item ask" : "item" }, about, ...tools));
    return about;
  };
  const again = async () => { try { await compare(); showPlan(); } catch (error) { lost(error); } };

  for (const list of groupBy(of("ask"), (t) => t.kind === "save" ? t.from : `${t.kind} ${(t.choices || []).join()}`).values()) {
    const first = list[0], count = things(list).length;
    if (first.kind === "other") {
      row(count === 1 ? "The handheld doesn't know this file" : `The handheld doesn't know these ${count} files`, namesOf(list),
        pick([["go", "Put in Downloads"], ["", "Don't send"]].map(([v, l]) => [v || "no", l]), (v) => { for (const t of list) if (v === "go") settle(t); else t.skip = true; again(); }));
      continue;
    }
    const options = first.kind === "save" ? first.choices.map((p) => [p, `${stemOf(p)} (${SYSTEMS.get(p.split("/")[1]).name})`])
      : first.choices.map((s) => [s, SYSTEMS.get(s).name]);
    row(first.kind === "save" ? "Which game is this save for?" : count === 1 ? "Which system is this game for?" : `Which system are these ${count} games for?`,
      namesOf(list), pick([...options, ["no", "Don't send"]], (v) => { for (const t of list) if (v === "no") t.skip = true; else settle(t, v); again(); }));
  }

  for (const list of groupBy(of("clash"), (t) => t.kind === "save" ? t.dest : t.kind === "port" ? t.group : t.kind).values()) {
    const first = list[0], count = things(list).length;
    const answer = (value) => () => { for (const t of first.kind === "port" ? tasks.filter((o) => o.group === first.group) : list) t.replace = value; showPlan(); };
    const buttons = (no, yes) => [make("button", { className: "quiet", textContent: no, onclick: answer(false) }), make("button", { className: "quiet", textContent: yes, onclick: answer(true) })];
    if (first.kind === "save") {
      const about = row(`Another save of ${first.title} is on the handheld`,
        `Handheld: ${dateText(Number(first.there.split(".")[1]) * 1000)}. Yours: ${dateText(first.source.time)}. If you use yours, the other one stays as a copy.`,
        ...buttons("Keep the handheld's", "Use mine"));
      if (first.note) about.append(make("p", { className: "dim", textContent: first.note }));
    } else if (first.kind === "port") row(`${first.title} is already installed`, "Updating keeps its saves and settings.", ...buttons("Leave it", "Update"));
    else row(count === 1 ? "Already on the handheld, but not the same file" : `${count} are already on the handheld, but not the same files`, namesOf(list), ...buttons("Keep the handheld's", "Replace"));
  }

  const go = of("send"), total = go.reduce((n, t) => n + t.source.size, 0);
  for (const [place, list] of groupBy(go, placeOf)) row(place, `${namesOf(list)} (${sizeText(list.reduce((n, t) => n + t.source.size, 0))})`);
  for (const t of go) if (t.kind === "save" && t.note) row(t.title, t.note);
  const there = things(of("there").filter((t) => t.kind !== "port" || tasks.filter((o) => o.group === t.group).every((o) => o.same)));
  if (there.length) row(`${there.length} already there`, namesOf(there.map((g) => g[0])));
  for (const [why, list] of groupBy(of("refused"), (t) => t.why)) row(`Not sent: ${namesOf(list)}`, why);

  const waiting = of("ask").length + of("clash").length, full = total > card.free;
  const send = make("button", { textContent: `Send ${counted(things(go).length, "item")}, ${sizeText(total)}`, disabled: !go.length || full, onclick: () => sendAll(go) });
  const drop = make("button", { className: "quiet", textContent: "Clear", onclick: () => { tasks = []; showPlan(); } });
  const hint = full ? `That's ${sizeText(total - card.free)} more than fits.` : waiting && go.length ? "What you haven't answered isn't sent." : "";
  plan.replaceChildren(...rows, make("div", { className: "row" }, send, drop), make("p", { className: full ? "why" : "dim", textContent: hint }));
  if (!go.length) send.hidden = true;
  plan.hidden = !tasks.length;
}

// ---- Sending ----

// A lost connection is not an error yet: the handheld keeps what arrived.
async function stubborn(work) {
  for (let tries = 0; ; tries++) {
    try { return await work(tries); }
    catch (error) {
      if (error instanceof Refused || error instanceof ZipError || tries === 12 || stopped) throw error;
      $("now").textContent = "The connection dropped. Trying again...";
      await wait(Math.min(5000, 500 * (tries + 1)));
    }
  }
}

const seenBy = (t) => t.there === "-" ? "-" : t.there;
const line = (t, offset, here) => bytes(`${t.dest}\t${t.source.size}\t${offset}\t${here}\t${seenBy(t)}\t${Math.floor(t.source.time / 1000)}\n`);
const putResult = async (parts) => (await hand.ask("/api/put", parts)).split("\n").map((l) => l.split("\t")[0]);

// "changed" after a second try can mean that the first one did arrive.
async function settled(t, word, tries) {
  if (word !== "changed" || !tries) return word;
  const there = (await hand.ask("/api/stat", t.dest)).trim();
  return there === `${t.source.size}.${Math.floor(t.source.time / 1000)}` ? "ok" : word;
}

async function sendAll(list) {
  busy = true;
  stopped = false;
  $("plan").hidden = true;
  $("sending").hidden = false;
  $("drop").hidden = true;
  const total = list.reduce((n, t) => n + t.source.size, 0), began = performance.now(), failed = [];
  let done = 0;
  const step = (n, t) => {
    done += n;
    const spent = (performance.now() - began) / 1000;
    $("bar").value = total ? done / total : 1;
    $("now").textContent = t.title;
    $("rate").textContent = `${sizeText(done)} of ${sizeText(total)}` + (spent > 2 ? `, ${(done / spent / 1e6).toFixed(1)} MB a second` : "");
  };
  const result = (t, word) => { if (word === "ok") t.sent = true; else failed.push([t, word]); };
  const guard = (event) => event.preventDefault();
  addEventListener("beforeunload", guard);
  try {
    let batch = [], weight = 0;
    const flush = async () => {
      if (!batch.length) return;
      const now = batch, parts = new Map();
      batch = []; weight = 0;
      for (const t of now) {
        const body = [];
        try { for await (const piece of t.source.pieces(PIECE)) body.push(...piece); }
        catch { t.broken = true; continue; }
        parts.set(t, [line(t, 0, t.source.size), ...body]);
      }
      now.filter((t) => t.broken).forEach((t) => result(t, "broken"));
      const good = [...parts.keys()];
      if (!good.length) return;
      for (let left = good, round = 0; left.length; round++) {
        const words = await stubborn(async (tries) => {
          const answer = await putResult(left.flatMap((t) => parts.get(t)));
          return Promise.all(left.map((t, i) => settled(t, answer[i], tries)));
        });
        const again = left.filter((t, i) => words[i] === "busy" && round < 15);
        left.forEach((t, i) => { if (!again.includes(t)) result(t, words[i]); });
        left = again;
        if (left.length) { $("now").textContent = "A game is still saving..."; await wait(2000); }
      }
      step(good.reduce((n, t) => n + t.source.size, 0), good[good.length - 1]);
    };
    for (const t of list) {
      if (stopped) break;
      if (t.source.size <= PIECE) {
        if (batch.length === MANY || weight + t.source.size > PIECE) await flush();
        batch.push(t);
        weight += t.source.size;
        continue;
      }
      await flush();
      let at = 0, word = "ok";
      try {
        for await (const piece of t.source.pieces(PIECE)) {
          const size = piece.reduce((n, p) => n + (p.size ?? p.length), 0);
          word = await stubborn(async (tries) => {
            let data = piece, from = at;
            if (tries) {
              const held = Number(await hand.ask("/api/held", t.dest));
              if (held > at && held < at + size) { data = [new Blob(piece).slice(held - at)]; from = held; }
            }
            return settled(t, (await putResult([line(t, from, at + size - from), ...data]))[0], tries);
          });
          if (word !== "ok" || stopped) break;
          at += size;
          step(size, t);
        }
      } catch (error) { if (error instanceof ZipError) word = "broken"; else throw error; }
      if (stopped && at < t.source.size) break;
      result(t, word);
    }
    if (!stopped) await flush();
  } catch (error) { if (!stopped) { removeEventListener("beforeunload", guard); $("drop").hidden = false; lost(error); return; } }
  removeEventListener("beforeunload", guard);
  const sent = things(list.filter((t) => t.sent)).length;
  for (const t of list) if (t.sent && t.kind === "game") card.games.push(t.dest);
  $("sending").hidden = true;
  $("drop").hidden = false;
  busy = false;
  const REASON = { full: "the handheld is full", changed: "it changed on the handheld meanwhile", name: "the name doesn't work there", psp: "the files of a PSP save belong together, so delete the old save in Files on the handheld first", busy: "a game is still saving", broken: "the file is damaged", failed: "the handheld couldn't write it" };
  tasks = tasks.filter((t) => !t.sent && fate(t) === "clash");
  note(`${stopped ? "Stopped. " : ""}${counted(sent, "item")} sent.` + (sent ? " They're in the menu when you close file sharing on the handheld." : "") +
    failed.slice(0, 5).map(([t, word]) => ` ${t.title}: ${REASON[word] || word}.`).join(""));
  try { readAbout((await hand.ask("/api/open", ""))); } catch (error) { lost(error); return; }
  showPlan();
}

// ---- What's on the handheld ----

const parsed = (text) => text.split("\n").filter(Boolean).map((l) => {
  const [kind, size, time, ...name] = l.split("\t");
  return { folder: kind === "d", size: Number(size), time: Number(time) * 1000, name: name.join("\t") };
});

async function look(path) {
  const shelf = $("shelf");
  try {
    const list = parsed(await hand.ask("/api/list", path));
    list.sort((a, b) => b.folder - a.folder || a.name.localeCompare(b.name, undefined, { numeric: true }));
    const rows = list.map((f) => {
      const full = path ? `${path}/${f.name}` : f.name, row = make("div", { className: "item" });
      const name = make("button", { className: "name", textContent: f.folder ? `${f.name}/` : f.name });
      name.onclick = f.folder ? () => look(full) : () => { make("a", { href: hand.link(full), download: f.name }).click(); };
      row.append(make("div", {}, name));
      if (!f.folder) row.append(make("span", { className: "dim", textContent: sizeText(f.size) }));
      if (path && !/^Saves(\/|$)/i.test(path)) {
        const remove = make("button", { className: "quiet", textContent: "Delete" });
        remove.onclick = async () => {
          if (remove.textContent === "Delete") { remove.textContent = f.folder ? "Delete all of it?" : "Really delete?"; setTimeout(() => { remove.textContent = "Delete"; }, 4000); return; }
          try { const word = (await hand.ask("/api/remove", full)).trim(); if (word !== "ok") note(word === "busy" ? "A game is still saving. Try again in a moment." : "That couldn't be deleted."); look(path); } catch (error) { lost(error); }
        };
        const rename = make("button", { className: "quiet", textContent: "Rename" });
        rename.onclick = () => {
          const field = make("input", { value: f.name }), save = make("button", { className: "quiet", textContent: "Save" });
          row.replaceChildren(field, save);
          field.focus();
          let agreed = "";
          field.oninput = () => { agreed = ""; save.textContent = "Save"; };
          save.onclick = async () => {
            const to = cleanPath(`${path}/${field.value.replace(/\//g, "_")}`);
            try {
              const word = to === full ? "ok" : (await hand.ask("/api/rename", `${full}\n${to}${agreed && "\nanyway"}`)).trim();
              if (word === "saves" || word === "others") {
                agreed = "yes";
                save.textContent = "Rename all the same";
                note(word === "saves" ? "This game has saves, and they stay under the old name. Renamed, it starts without them. The old name brings them back."
                  : "There are saves under that name already, and the game would go on with them. Are they its own?");
                return;
              }
              if (word !== "ok") note(word === "exists" ? "That name is taken." : "That name doesn't work.");
              look(path);
            } catch (error) { lost(error); }
          };
        };
        row.append(rename, remove);
      }
      return row;
    });
    if (path) rows.unshift(make("div", { className: "item" }, make("div", {}, make("button", { className: "name", textContent: `.. ${path}`, onclick: () => look(path.split("/").slice(0, -1).join("/")) }))));
    if (path && !list.length) rows.push(make("p", { className: "dim", textContent: "Nothing here." }));
    shelf.replaceChildren(...rows);
    shelf.hidden = false;
  } catch (error) { lost(error); }
}

async function copySaves() {
  const button = $("saves");
  button.disabled = true;
  try {
    const files = [];
    for (const top of ["Saves"]) {
      for (const f of parsed(await hand.ask("/api/tree", top))) {
        if (f.folder) continue;
        const answer = await fetch(hand.link(`${top}/${f.name}`));
        if (!answer.ok) throw new Error("read");
        files.push([`${top}/${f.name}`, new Uint8Array(await answer.arrayBuffer()), f.time]);
        button.textContent = `Copying ${files.length}...`;
      }
    }
    if (files.length) {
      const url = URL.createObjectURL(zipOf(files)), day = new Date().toISOString().slice(0, 10);
      make("a", { href: url, download: `saves ${day}.zip` }).click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    }
    note(files.length ? "" : "There are no saves yet.");
  } catch (error) { lost(error); }
  button.disabled = false;
  button.textContent = "Copy of all saves";
}

$("door").onsubmit = (event) => { event.preventDefault(); enter($("code").value); };
$("files").onchange = (event) => { take([...event.target.files].map((f) => ({ path: f.name, source: new PlainFile(f) }))); event.target.value = ""; };
$("folder").onchange = (event) => { take([...event.target.files].map((f) => ({ path: f.webkitRelativePath || f.name, source: new PlainFile(f) }))); event.target.value = ""; };
$("folderButton").hidden = !("webkitdirectory" in HTMLInputElement.prototype) || matchMedia("(pointer: coarse)").matches;
addEventListener("dragover", (event) => { event.preventDefault(); $("drop").classList.add("over"); });
addEventListener("dragleave", (event) => { if (!event.relatedTarget) $("drop").classList.remove("over"); });
addEventListener("drop", async (event) => {
  event.preventDefault();
  $("drop").classList.remove("over");
  if (hand && !busy) take(await fromDrop(event.dataTransfer.items));
});
$("stop").onclick = () => { stopped = true; };
$("look").onclick = () => { if ($("shelf").hidden) look(""); else $("shelf").hidden = true; };
$("saves").onclick = copySaves;
if (location.hash.length > 1) enter(location.hash.slice(1));
else { $("door").hidden = false; $("code").focus(); }
