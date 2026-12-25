// The birdOS site. One page of HTML holds every screen; the address after # says which one shows.
// Choices live in one short text, the same one a shared link carries: #p=standard&add=...
(function () {
  "use strict";
  const REPO = "https://github.com/danielbuva/birdOS";
  // The one place with the invite: every link marked data-discord gets it from here.
  const DISCORD_URL = "https://discord.gg/79M2zuKVJ";
  // The side-by-side film: a YouTube link once it is published. Until then #q-speed says it is coming.
  const FILM_URL = "";
  // Where the converter is published. Until then its button says coming soon.
  const CONVERTER_URL = "";
  const $ = id => document.getElementById(id);
  const all = (q, root) => Array.from((root || document).querySelectorAll(q));

  // h("p", {class: "x", onclick: f}, "text", node)
  function h(tag, props, ...kids) {
    const n = document.createElement(tag);
    for (const k in props || {}) {
      const v = props[k];
      if (v === false || v == null) continue;
      if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else if (k in n && typeof v !== "string") n[k] = v;
      else n.setAttribute(k, v === true ? "" : v);
    }
    n.append(...kids.flat().filter(x => x != null && x !== false));
    return n;
  }
  function bird(color, more) {
    const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), u = document.createElementNS("http://www.w3.org/2000/svg", "use");
    u.setAttribute("href", "#bird");
    s.setAttribute("aria-hidden", "true");
    s.setAttribute("style", "--bird:" + color + (more || ""));
    s.append(u);
    return s;
  }
  function size(b) {
    if (b >= 1e9) return (b / 1e9).toFixed(1) + " GB";
    if (b >= 1e8) return Math.round(b / 1e6) + " MB";
    if (b >= 1e6) return (b / 1e6).toFixed(1) + " MB";
    return Math.max(1, Math.round(b / 1e3)) + " KB";
  }
  const words = list => list.length < 2 ? list.join("") : list.slice(0, -1).join(", ") + " and " + list[list.length - 1];
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
  const plural = (n, one) => n + " " + one + (n === 1 ? "" : "s");
  const hex = buf => Array.from(new Uint8Array(buf), b => b.toString(16).padStart(2, "0")).join("");
  const PHONE = matchMedia("(pointer: coarse) and (max-width: 60rem)").matches;
  const STILL = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Storage may be shut off, as in a sandboxed frame. The tab's history then keeps the choices.
  function stored(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value);
    } catch (e) { /* no storage */ }
    return null;
  }
  const STORES = (() => { try { localStorage.setItem("birdos-try", "1"); localStorage.removeItem("birdos-try"); return true; } catch (e) { return false; } })();
  let guidedHere = false;
  function setGuided(on) { guidedHere = on; try { sessionStorage.setItem("birdos-guided", on ? "1" : ""); } catch (e) { /* no storage */ } }
  try { guidedHere = sessionStorage.getItem("birdos-guided") === "1"; } catch (e) { /* no storage */ }

  // ---------- What is on offer ----------
  let catalog, offer, byId = {}, image = null, imageProblem = "", meta = {};
  // Without a published release everything can be tried, and nothing is made or saved. Text marked
  // data-soon shows until there is one, data-out from then on (CLAIMS.md).
  const real = () => !!offer.download;
  const lead = (soon, out) => real() ? out : soon;
  const LOOK_NAMES = { chorus: "Dawn Chorus", xmbird: "xmbird", birdcube: "birdcube", bladebird: "bladebird", wheelbird: "wheelbird" };
  const SHORT = { books: "books", arcade: "arcade", psp: "PSP", nds: "DS", portmaster: "ports", "port-compat": "32-bit ports",
    scummvm: "ScummVM", "scummvm-cjk": "ScummVM fonts", "scummvm-ultima": "Ultima data", "save-import": "save import" };
  const short = id => SHORT[id] || byId[id].name;
  // Said without the catalog's word for fetching, which here is kept for the card file.
  const DESC = { portmaster: "Community ports of PC games. Getting them needs Wi-Fi.", psp: "With PPSSPP.", nds: "With DraStic, by Exophase.", "port-compat": "For older ports, made for 32-bit computers.",
    "scummvm-cjk": "Letters for games in these languages.", "scummvm-ultima": "Only for Ultima I, IV and VI, Martian Dreams and Savage Empire." };
  // What is an addition to what. Where the catalog doesn't say that one needs the other, this does.
  const UNDER = { "port-compat": "portmaster", "scummvm-cjk": "scummvm", "scummvm-ultima": "scummvm" };
  const PRESETS = {
    "ultra-minimal": { name: "Minimal", line: "Classic consoles, music and video", best: true, why: "No untried extras", birds: ["#FF8FB1"] },
    standard: { name: "Standard", line: "Adds PSP, DS, arcade, ports and books", birds: ["#FF8A3C"] },
    full: { name: "Full", line: "All of it, with point-and-click adventures", birds: ["#B79CF5", "#FFD34D", "#5B7DE8"] }
  };
  // The one that adds nothing untried (offer.tried). Someone without a build starts from it too.
  const BEST = "ultra-minimal";
  const presetName = p => PRESETS[p.id] ? PRESETS[p.id].name : p.name;

  // Every look of the catalog and every app of apps.json (publish.py) is shown. What a card's own list says comes first.
  function packages() {
    const out = {}, card = image && image.apps || {}, looks = offer.looks || {};
    new Set([...Object.keys(meta), ...Object.keys(looks), ...Object.keys(card)]).forEach(id => {
      const l = looks[id], c = card[id], p = Object.assign({ needs: [], about: "", name: "", rows: [] }, l && { about: l.about, menu: 1 }, meta[id], c);
      // Without a picture or a word about it, a look is not ready to be shown before its card is.
      if (l && l.off || p.menu && !l && !c) return;
      // The card's list has the rows as lines (docs/APPS.md).
      if (c && c.lines) p.rows = c.lines.map(t => t.split("\t")).filter(t => t[0] === "row").map(t => [t[2], t[3]]);
      p.roots = p.rows.map(r => r[0].split(".")[0]);
      if (p.menu) p.name = LOOK_NAMES[id] || cap(p.name || id);
      out[id] = p;
    });
    return out;
  }
  let pkgs = {};
  // One of each kind to open with, then by name.
  const FIRST = ["finch", "courser", "gannet", "pigeonholes", "kingfisher", "crossbill", "cardinal", "wheelbird", "birdcube", "bowerbird", "weaver", "lorikeet", "condor", "magpie", "goshawk", "shrike"];
  const front = id => FIRST.includes(id) ? FIRST.indexOf(id) : FIRST.length;
  const lookIds = () => Object.keys(pkgs).filter(id => pkgs[id].menu).sort((a, b) => front(a) - front(b) || pkgs[a].name.localeCompare(pkgs[b].name));
  const appIds = () => Object.keys(pkgs).filter(id => !pkgs[id].menu);
  const look = id => (offer.looks || {})[id] || {};
  const lookAbout = id => (look(id).about || pkgs[id].about).replace(/\.+$/, "") + ".";
  function tongues() {
    if (!offer.parts.menu) return [];
    return real() ? Object.keys(image && image.languages || {}) : catalog.menu.languages || [];
  }
  function tongue(code, inside) {
    if (!code) return "English";
    const tag = code === "pt" ? "pt-BR" : code;
    try { return cap(new Intl.DisplayNames([inside || tag], { type: "language" }).of(tag)); } catch (e) { return code; }
  }

  // ---------- The build ----------
  // S is what the person chose. text() and read() turn it into a link and back.
  // guest: S came from somebody's link, and the build this browser keeps is still the person's own.
  // Until the first choice (started) S is a ready-made build, and a look tried on is already in it. So whatever
  // starts the build, that look is on it. A reload keeps it too.
  let S, started = false, guest = false;
  const isLook = id => !!(id && Object.hasOwn(pkgs, id) && pkgs[id].menu);
  function putOn(id) { S.apps.add(id); S.look = id; }
  function keepTry() { stored("birdos-look", S.look || null); keep({ look: S.look }); }
  const preset = id => catalog.presets.find(p => p.id === id);
  function fresh(id) {
    return { preset: id, own: false, sel: new Set(preset(id).options), apps: new Set(), look: "", langs: new Set(), start: "",
      tiles: catalog.menu.tiles.slice(), hide: new Set(), name: "" };
  }
  const cleanName = n => n.replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2066-\u2069]/g, "").trim().slice(0, 24);
  const same = (a, b) => a.length === b.size && a.every(x => b.has(x));
  function text() {
    const exact = catalog.presets.find(p => same(p.options, S.sel));
    if (exact) S.preset = exact.id;
    const base = new Set(preset(S.preset).options), hidden = hiddenRows();
    const add = [...S.sel].filter(i => !base.has(i)).sort(), del = [...base].filter(i => !S.sel.has(i)).sort();
    return "#p=" + S.preset + (S.own ? "&own=1" : "") + (add.length ? "&add=" + add : "") + (del.length ? "&del=" + del : "") +
      (S.tiles.join() !== catalog.menu.tiles.join() ? "&tiles=" + S.tiles : "") + (hidden.length ? "&hide=" + hidden : "") +
      (S.apps.size ? "&apps=" + [...S.apps].sort() : "") + (S.look ? "&look=" + S.look : "") +
      (S.langs.size ? "&lang=" + [...S.langs].sort() + (S.start ? "&start=" + S.start : "") : "") + (S.name ? "&name=" + encodeURIComponent(S.name) : "");
  }
  // Reads a link. Returns the build and what had to be left out, or null when it can't be read.
  function read(link) {
    const q = new URLSearchParams(link.replace(/^#/, "")), gone = [];
    const list = k => (q.get(k) || "").split(",").filter(Boolean);
    let id = q.get("p") || "standard";
    if (catalog.merged && Object.hasOwn(catalog.merged, id)) id = catalog.merged[id];
    if (!preset(id)) return null;
    const s = fresh(id), split = new Set((catalog.included || []).map(o => o.id));
    // Old links name single systems. Several can be one part now, left out only if all of them were.
    function known(k) {
      const ids = list(k);
      return ids.map(i => {
        if (offer.hidden.includes(i)) { if (k === "add") gone.push(i); return null; }
        if (split.has(i)) return null;
        const part = catalog.alias && catalog.alias[i];
        if (part && part !== i && k === "del" && !byId[part].covers.every(c => ids.includes(c))) return null;
        if (part || byId[i]) return part || i;
        gone.push(i);
        return null;
      }).filter(Boolean);
    }
    known("add").forEach(i => add(s.sel, i));
    known("del").forEach(i => remove(s.sel, i));
    if (offer.parts.menu) {
      const tiles = list("tiles");
      if (tiles.length) { if (!birdPlans.validTiles(tiles, catalog.menu)) return null; s.tiles = tiles; }
      s.hide = new Set(list("hide").filter(r => catalog.menu.rows.some(x => x.id === r)));
      const can = tongues(), blind = real() && !image;
      s.langs = new Set(list("lang").filter(c => blind || can.includes(c)));
      if (s.langs.has(q.get("start"))) s.start = q.get("start");
    }
    // With the card's list missing, nothing is known to be gone.
    list("apps").forEach(i => { if (pkgs[i] || real() && !image) s.apps.add(i); else gone.push(i); });
    if (s.apps.has(q.get("look"))) s.look = q.get("look");
    s.name = cleanName(q.get("name") || "");
    s.own = q.get("own") === "1";
    return { s, gone };
  }
  function add(set, id, said) {
    if (set.has(id)) return;
    byId[id].requires.forEach(r => add(set, r, said));
    set.add(id);
    if (said) said.push(id);
  }
  function remove(set, id, said) {
    if (!set.delete(id)) return;
    if (said) said.push(id);
    catalog.options.forEach(o => { if (o.requires.includes(id)) remove(set, o.id, said); });
  }
  const rowAbove = r => catalog.menu.rows.some(x => S.hide.has(x.id) && r.id.startsWith(x.id + "-"));
  // A hidden page takes its rows with it. The page where looks are switched stays while there is one.
  function hiddenRows() {
    if (pickedLooks().length) S.hide.delete("menu-manage-appearance");
    return catalog.menu.rows.filter(r => S.hide.has(r.id) && !rowAbove(r)).map(r => r.id);
  }
  // The small emulators are on every card (offer.switches). One can only be switched off there, which saves no room.
  const extras = () => catalog.options.filter(o => !o.off_only);
  const pickedExtras = () => extras().filter(o => S.sel.has(o.id)).map(o => o.id);
  const switchedOff = () => catalog.options.filter(o => o.off_only && !S.sel.has(o.id)).map(o => o.id);
  const pickedLooks = () => [...S.apps].filter(id => pkgs[id] && pkgs[id].menu).sort();
  const pickedApps = () => [...S.apps].filter(id => pkgs[id] && !pkgs[id].menu).sort();
  const parts = set => { const out = new Set(); set.forEach(id => byId[id].packs.forEach(p => out.add(p))); return [...out]; };
  function bytes(set) {
    let n = catalog.sizes.base_download;
    parts(set).forEach(p => { n += catalog.packs[p].download_bytes || 0; });
    return n;
  }
  function total() {
    let n = bytes(S.sel), later = 0;
    S.apps.forEach(id => { if (pkgs[id]) { n += pkgs[id].size || 0; later += pkgs[id].later || 0; } });
    S.langs.forEach(c => { n += image && image.sizes["lang:" + c] || 0; });
    return { file: n, card: n + later };
  }
  const sizeUnknown = () => !image && S.apps.size > 0;
  const about = n => (image ? "" : "about ") + size(n);
  const BIRD_BYTES = 140e6;
  const room = () => Number($("card-size").value) * 1e9 - BIRD_BYTES - total().card;
  // "Standard" or "Custom". A look alone doesn't make it custom, and what was begun as Custom stays Custom.
  function kindName() {
    if (S.own) return "Custom";
    const exact = catalog.presets.find(p => same(p.options, S.sel));
    if (!exact || pickedApps().length || S.langs.size || hiddenRows().length || S.tiles.join() !== catalog.menu.tiles.join()) return "Custom";
    return presetName(exact);
  }
  const withLook = () => S.look && pkgs[S.look] ? " with " + pkgs[S.look].name : "";
  const buildName = () => S.name || (guest ? "A " : "Your ") + kindName() + " build" + withLook();
  // The menu reads at most 32 rows that apps and looks bring (docs/APPS.md).
  const appRows = () => [...S.apps].reduce((n, id) => n + (pkgs[id] ? pkgs[id].rows.length || 1 : 0), 0);
  function fits(id) {
    if (S.apps.has(id) || appRows() + (pkgs[id].rows.length || 1) <= 32) return true;
    toast("That is as many apps and looks as one card holds. Take one off first.");
    return false;
  }

  // Every change goes through here.
  let undoText = null;
  function changed(said, undo, step) {
    const now = text(), own = guest && stored("birdos-choices");
    // The first change to somebody's build makes it one's own.
    if (own && own !== now && !swap && read(own)) swap = { text: own, said: "This is your build now, in place of the one you had." };
    started = true;
    guest = false; stored("birdos-guest", null); stored("birdos-look", null);
    stored("birdos-choices", now);
    if (here.name === "build") keep({ c: now, build: true }, now); else keep({ c: now });
    hop();
    if (undo) undoText = undo;
    if (said) toast(said, undo, step);
    render();
  }
  let toastTimer = 0;
  // step: Undo takes back one step, not the build, so the way through the steps goes on.
  function toast(said, undo, step) {
    const box = $("toast");
    clearTimeout(toastTimer);
    box.replaceChildren(h("span", null, said));
    if (undo) box.append(h("button", { type: "button", onclick: () => {
      S = read(undoText).s;
      if (!step) { swap = null; setGuided(false); }
      box.replaceChildren();
      box.classList.remove("on");
      if (started) changed(); else { keepTry(); render(); }
      const at = document.querySelector(".screen.on h1");
      if (at) focusOn(at);
    } }, "Undo"));
    box.classList.add("on");
    toastTimer = setTimeout(() => box.classList.remove("on"), undo ? 9000 : 5000);
  }
  // What Undo brings back. While a build from somebody's link shows, that is the person's own.
  function replaced() {
    const own = guest && stored("birdos-choices");
    return own && read(own) ? own : started ? text() : "";
  }
  // Pressing a ready-made build takes the place of what was there. The look stays on, and the page says so with an Undo.
  let swap = null;
  function choose(id) {
    const before = replaced(), was = guest && before !== text() ? "your own build" : S.name ? "\u201c" + S.name + "\u201d" : "your " + kindName() + " build", on = S.look;
    S = fresh(id);
    // A look goes along with whatever is picked.
    if (isLook(on)) putOn(on);
    setGuided(false);
    swap = before && before !== text() ? { text: before, said: presetName(preset(id)) + " took the place of " + was + "." + (S.look ? " " + pkgs[S.look].name + " stayed on." : "") } : null;
    arrived = "";
    changed();
  }
  // Custom starts with nothing extra on the card. A build that was there comes back with Undo.
  let onArrival = null;
  function custom() {
    const before = replaced(), on = started ? "" : S.look;
    S = fresh(catalog.presets.reduce((a, b) => a.options.length <= b.options.length ? a : b).id);
    if (isLook(on)) putOn(on);
    S.own = true;
    setGuided(true);
    arrived = "";
    swap = before && before !== text() ? { text: before, said: "This fresh build took the place of the one you had." } : null;
    if (swap) { undoText = before; onArrival = "A fresh start. Your earlier build is set aside."; }
    changed();
    open(steps()[0][0]);
  }

  // Somebody's build becomes one's own, in a browser that had none. A look tried on before goes along if there is room for one.
  function mineNow() {
    const tried = stored("birdos-look"), before = text(), theirs = S.look;
    if (!isLook(tried) || tried === theirs || !S.apps.has(tried) && !fits(tried)) { changed("It's yours. Change anything you like."); return; }
    if (theirs) {
      S.apps.delete(theirs); putOn(tried);
      const other = text();
      S = read(before).s;
      changed("It's yours, with " + pkgs[theirs].name + " in place of " + pkgs[tried].name + ", which you tried on.", other, true);
    } else { putOn(tried); changed("It's yours, with " + pkgs[tried].name + ", which you tried on.", before, true); }
  }

  // ---------- The screen ----------
  // One screen for the whole site. It moves to the page that shows, and holds the menu or a look.
  const stage = {};
  let peek = "";
  const showing = () => peek || S.look;
  const partFolders = () => {
    const out = new Set(baseSystems().map(o => o.folder));
    catalog.options.forEach(c => { if (S.sel.has(c.id)) c.covers.forEach(id => { const o = systems.find(x => x.id === id); if (o) out.add(o.folder); }); });
    return out;
  };
  function menuState() {
    return { soon: !real(), tiles: S.tiles, lang: S.start, tongues: [...S.langs].sort(), hide: new Set([...S.hide].map(id => id.slice(5).replace(/-/g, "."))),
      apps: [...S.apps].filter(id => pkgs[id]).sort().map(id => ({ id, rows: pkgs[id].rows })), parts: new Set(["wifi", "bluetooth"].concat(parts(S.sel))), systems: partFolders() };
  }
  // Fetched rather than linked, so that a picture can be made from it in a closed frame too.
  function picture(src) {
    return fetch(src).then(r => { if (!r.ok) throw new Error(); return r.blob(); }).then(b => createImageBitmap(b)).catch(() => birdMenu.load(src));
  }
  const MENU_LABEL = "The birdOS menu. Arrow keys move, Enter opens, Backspace goes back.";
  function buildStage(data, art) {
    const glow = h("canvas", { class: "glow", width: "24", height: "16", "aria-hidden": "true" });
    const scr = h("div", { class: "scr" }), says = h("p", { "aria-live": "polite", class: "sr" }), foot = h("p"), pause = h("button", { type: "button", class: "pause", hidden: true });
    const frame = h("div", { class: "frame", tabindex: "0", role: "application", "aria-label": MENU_LABEL }, scr);
    const perch = bird("#FF8A3C");
    perch.setAttribute("class", "perch"); perch.setAttribute("viewBox", "0 -6 200 208");
    Object.assign(stage, { glow, scr, says, foot, pause, frame, perch, el: h("div", { class: "stage" }, glow, perch, h("div", { class: "frame-box" }, frame, pause), h("div", { class: "stage-foot" }, foot), says) });
    const menu = stage.menu = birdMenu.make(data, art, t => { stage.said = t; footnote(); });
    menu.canvas.setAttribute("aria-hidden", "true");
    menu.watch(() => { if (stage.what === "menu") light(menu.canvas); });
    menu.tiles(t => { S.tiles = t; if (started) changed(); });
    const moved = did => { if (did) says.textContent = menu.says(); return did; };
    menu.canvas.addEventListener("click", e => { const r = menu.canvas.getBoundingClientRect(); moved(menu.tap((e.clientX - r.left) * 720 / r.width, (e.clientY - r.top) * 480 / r.height)); });
    const KEYS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right", Enter: "a", " ": "a", Backspace: "b", Escape: "b" };
    frame.addEventListener("keydown", e => { if (stage.what === "menu" && KEYS[e.key] && !e.altKey && !e.ctrlKey && !e.metaKey && moved(menu.press(KEYS[e.key]))) e.preventDefault(); });
    // A look is a film. A press on it, or on the button, stops it or lets it go on.
    const flip = () => { const v = scr.querySelector("video"); if (v) { if (v.paused) play(v); else v.pause(); } };
    pause.addEventListener("click", flip);
    scr.addEventListener("click", e => { if (e.target.tagName === "VIDEO") flip(); });
    all("[data-key]").forEach(b => b.addEventListener("click", () => { menu.press(b.dataset.key); says.textContent = menu.says(); }));
  }
  function light(from) {
    const c = stage.glow.getContext("2d");
    c.imageSmoothingQuality = "high";
    c.drawImage(from, 0, 0, 24, 16);
  }
  const play = v => { const p = v.play(); if (p) p.catch(() => {}); };
  function hop() {
    [stage.perch, $("bar-bird")].forEach(b => { if (!b || STILL) return; b.classList.remove("hop"); void b.getBoundingClientRect(); b.classList.add("hop"); });
  }
  // id: a look, or nothing for the birdOS menu.
  function show(id) {
    const what = id && look(id).picture ? id : "menu", { scr, frame, pause } = stage;
    if (stage.what !== what) {
      stage.what = what; stage.said = "";
      if (what === "menu") { scr.replaceChildren(stage.menu.canvas); stage.menu.draw(); }
      else {
        const l = look(id), still = h("img", { src: l.picture, alt: "", width: "720", height: "480" });
        const lit = () => { if (stage.what === id) light(still); };
        if (still.complete) lit(); else still.addEventListener("load", lit);
        if (l.clip) {
          const v = h("video", { src: l.clip, poster: l.picture, playsinline: true, preload: STILL ? "none" : "auto", "aria-hidden": "true", tabindex: "-1", class: "fresh" });
          v.muted = v.loop = true;
          const say = () => { pause.className = "pause" + (v.paused ? " off" : ""); pause.replaceChildren(h("span", null, v.paused ? "Play film" : "Pause film")); };
          v.addEventListener("play", say); v.addEventListener("pause", say); say();
          scr.replaceChildren(v);
          if (!STILL) play(v);
        } else scr.replaceChildren(still);
      }
      if (what === "menu") { frame.tabIndex = 0; frame.setAttribute("role", "application"); frame.setAttribute("aria-label", MENU_LABEL); }
      else { frame.removeAttribute("tabindex"); frame.setAttribute("role", "img"); frame.setAttribute("aria-label", "A film of the " + pkgs[id].name + " look. " + lookAbout(id)); }
    }
    pause.hidden = what === "menu" || !look(id).clip;
    $("keys").hidden = what !== "menu";
    footnote();
  }
  function footnote() {
    if (!stage.foot) return;
    const id = stage.what;
    stage.foot.textContent = stage.said || (id !== "menu" ? "A film of " + pkgs[id].name + (here.name === "home" ? ". Its buttons don't work here." : ", in the usual order and in English.")
      : CHOSEN[here.name] ? "Your " + CHOSEN[here.name] + ", in the birdOS menu." : (real() ? "It works. " : "Try it. ") + (PHONE ? here.name === "home" ? "Tap a row, or use the buttons." : "Tap a row." : "Click a row. After that, the arrow keys work too."));
  }
  // A small second screen beside the large one, with a word about it.
  function aside(picture, name, says) {
    if ($("demo").hidden || $("demo-scr").firstChild !== picture) $("demo-scr").replaceChildren(picture);
    $("demo-says").replaceChildren(h("strong", null, name), h("span", null, says));
    $("demo").hidden = false;
    $("side").classList.add("with-demo");
  }
  // Shows a change in the menu. With a look in the large screen, that is a small plain menu beside it, and only then.
  function demo(page, row) {
    stage.menu.go(page, row);
    if (stage.what === "menu" || here.name === "build") return;
    if ($("demo").hidden) aside(stage.menu.canvas, "In the birdOS menu", pkgs[stage.what].name + " has the same rows, drawn its own way.");
    stage.menu.draw();
    stage.says.textContent = stage.menu.says();
  }
  function noDemo() { $("demo").hidden = true; $("demo-scr").replaceChildren(); $("side").classList.remove("with-demo"); }
  // Puts the screen on the page that shows. RIGHT is the page about what the menu has. Everywhere else the chosen look stays on.
  const CHOSEN = { "fine-tune": "order and language" };
  const RIGHT = Object.assign({ features: 1 }, CHOSEN);
  function dock() {
    const at = document.querySelector((MAKER.includes(here.name) ? "#side" : '[data-screen="' + here.name + '"]') + " [data-stage]");
    const v = stage.scr.querySelector("video");
    // Your build shows its picture in the screen's place.
    if (!at || here.name === "build") { if (v) v.pause(); return; }
    if (stage.el.parentNode !== at) at.append(stage.el);
    stage.menu.set(menuState());
    show(RIGHT[here.name] ? "" : showing());
    if (CHOSEN[here.name] && S.look && look(S.look).picture && $("demo").hidden)
      aside(h("img", { src: look(S.look).picture, alt: "", width: "360", height: "240" }), pkgs[S.look].name, "is still your look. On the handheld it shows your " + CHOSEN[here.name] + " too.");
    const w = stage.scr.querySelector("video");
    if (w && w.paused && !STILL && w === v) play(w);
  }

  // ---------- Presets ----------
  const presetLine = p => PRESETS[p.id] && PRESETS[p.id].line || p.desc;
  function tileOf(birds, extra) {
    return h("span", { class: "nest" + (birds.length > 1 ? " flock" : "") }, birds.map(b => bird(b, extra)));
  }
  // What is in it is up to you.
  function egg() {
    const box = h("span", { class: "nest egg" });
    box.innerHTML = '<svg viewBox="0 0 100 124" aria-hidden="true"><path d="M50 6C76 6 94 48 94 74C94 102 75 118 50 118C25 118 6 102 6 74C6 48 24 6 50 6Z" fill="#FFF6E6" stroke="#0B0D15" stroke-width="7"/><g fill="#FF8A3C"><circle cx="36" cy="48" r="7"/><circle cx="66" cy="62" r="9"/><circle cx="33" cy="86" r="10"/><circle cx="68" cy="96" r="6"/></g></svg>';
    return box;
  }
  function drawPresets() {
    all("[data-presets]").forEach(box => {
      box.replaceChildren(...catalog.presets.map(p => h("button", { type: "button", class: "preset", "data-preset": p.id,
        onclick: () => { choose(p.id); open("build"); } },
        tileOf((PRESETS[p.id] || { birds: ["#A9D8B8"] }).birds),
        h("strong", null, presetName(p)), PRESETS[p.id] && PRESETS[p.id].best && h("span", { class: "best" }, "Recommended"), h("span", { class: "line" }, presetLine(p), PRESETS[p.id] && PRESETS[p.id].why && h("span", { class: "why" }, PRESETS[p.id].why)), h("span", { class: "sz" }, about(bytes(new Set(p.options)))))),
        h("button", { type: "button", class: "preset own", "data-preset": "custom", onclick: custom }, egg(),
          h("strong", null, "Custom"), h("span", { class: "line" }, "Make it your own, step by step"), h("span", { class: "sz" }, "from " + size(Math.min(...catalog.presets.map(p => bytes(new Set(p.options))))))));
    });
    const t = $("compare");
    t.replaceChildren(h("thead", null, h("tr", null, h("td"), catalog.presets.map(p => h("th", { scope: "col" }, presetName(p))))),
      h("tbody", null, h("tr", null, h("th", { scope: "row" }, baseSystems().length + " systems, music and video"), catalog.presets.map(() => yes(true))),
        catalog.options.map(o => h("tr", null, h("th", { scope: "row" }, o.name), catalog.presets.map(p => yes(p.options.includes(o.id)))))));
    function yes(on) { return h("td", null, on ? h("span", { class: "tick", role: "img", "aria-label": "Yes" }, "\u2713") : h("span", { class: "no" }, h("span", { class: "sr" }, "No"), "\u2013")); }
  }

  // ---------- Pages ----------
  const steps = () => [lookIds().length && ["looks", "Look"], ["parts", "Games and books"], appIds().length && ["apps", "Apps"],
    (offer.parts.menu || tongues().length > 0) && ["fine-tune", "Fine-tune"]].filter(Boolean);
  let here = { name: "home" };
  // After a redraw the keyboard is where it was: the same control has the same data-k.
  function redraw(box, ...kids) {
    const at = document.activeElement, k = at && box.contains(at) && at.dataset.k;
    box.replaceChildren(...kids.flat().filter(Boolean));
    if (k) { const n = box.querySelector('[data-k="' + CSS.escape(k) + '"]'); if (n) n.focus({ preventScroll: true }); }
  }
  const experimental = id => !offer.tried.includes(id);
  // Where a part or an app shows up in the menu.
  function placeOfPart(id) {
    if (id === "books") return ["", "read"];
    if (id === "portmaster") return ["play.ports", "play.ports.portmaster"];
    if (id === "port-compat") return ["play.ports", "play.ports.installed"];
    const o = systems.find(x => byId[id].covers.includes(x.id));
    return o ? ["play.systems", "system:" + o.folder] : UNDER[id] ? placeOfPart(UNDER[id]) : ["play", ""];
  }

  const DRAW = {
    home() {
      $("resume").hidden = !started;
      if (started) $("resume").replaceChildren(h("a", { href: "#build" }, h("strong", null, (guest ? "Back to the build you were sent" : "Go on with " + (S.name || "your " + kindName() + " build" + withLook()))), h("span", null, ...describe())));
      drawWearing();
      if (!$("feats").querySelector("a")) drawFeats();
      const ids = lookIds();
      if (!ids.length) return;
      const mini = (id, name, pic) => h("button", { type: "button", class: "mini", "data-k": "mini" + id, "aria-pressed": String(S.look === id), onclick: () => wear(id) }, pic, name);
      const box = $("strip"), at = box.scrollLeft;
      redraw(box, mini("", "birdOS", h("img", { src: "menu.png", alt: "", width: "360", height: "240" })), ids.slice(0, 14).map(id => mini(id, pkgs[id].name, h("img", { src: look(id).picture, alt: "", width: "360", height: "240", loading: "lazy" }))));
      box.scrollLeft = at;
      // Two more real screens peek out from behind the one in front. A press swaps them.
      const front = S.look, peeks = [...(front ? [""] : []), "roadrunner", "magpie", ...ids].filter((id, i, all) => id !== front && all.indexOf(id) === i).slice(0, 2);
      redraw($("peeks"), peeks.map((id, i) => h("button", { type: "button", class: "peek", "data-k": "peek" + i, "aria-label": "Try " + (id ? pkgs[id].name : "the birdOS menu"), onclick: () => wear(id) }, h("img", { src: id ? look(id).picture : "menu.png", alt: "", width: "360", height: "240" }))));
    },
    start() { drawWearing(); },
    build() {
      const looks = pickedLooks(), apps = pickedApps(), hidden = hiddenRows().length;
      $("build-title").textContent = buildName();
      const own = !guest;
      $("guest").hidden = own;
      ["name-row", "share", "over", "build-line", "exp-line", "poster-acts"].forEach(id => { $(id).hidden = guest; });
      if (guest) {
        const mine = stored("birdos-choices"), kept = mine && read(mine);
        $("guest").replaceChildren(h("p", { class: "lead" }, S.name ? "Somebody put this birdOS together and sent it to you." : "Somebody sent you their birdOS.", " Have a look at what's in it. If you like it, take it from here and change whatever you want." + (arrived ? " " + arrived : "")),
          h("p", { class: "acts" }, h("button", { type: "button", class: "btn", onclick: () => { arrived = ""; if (kept) changed(); else mineNow(); focusOn($("build-title")); hatched = ""; hatch(); } }, "Make it mine"),
            kept && h("button", { type: "button", class: "linkish", onclick: () => { S = kept.s; guest = false; arrived = ""; changed(); focusOn($("build-title")); } }, "Go back to my own build")));
      }
      $("build-line").textContent = lead("All yours. Everything here can still change, and sizes are estimates until the release.", "Ready to go as it is. Everything here can still change.");
      const row = (id, what, says) => h(own ? "a" : "div", { class: "row", href: own && "#" + id }, h("span", { class: "row-what" }, what), h("span", { class: "row-is" }, says), own && h("span", { class: "row-go" }, "Change"));
      const others = looks.filter(id => id !== S.look).map(id => pkgs[id].name).concat(S.look ? "birdOS" : []);
      $("build-rows").replaceChildren(...[
        lookIds().length && row("looks", "Look", (S.look ? pkgs[S.look].name : "birdOS") + (others.length && looks.length > 1 ? ". Also on the card: " + words(others) : "")),
        row("parts", "Games and books", (pickedExtras().length ? cap(words(pickedExtras().map(short))) : "Only what every build has") +
          (switchedOff().length ? ". " + plural(switchedOff().length, "emulator") + " switched off" : "")),
        appIds().length && row("apps", "Apps", apps.length ? words(apps.map(i => pkgs[i].name)) : "None"),
        offer.parts.menu && row("home-screen", "Home screen", (S.tiles.join() === catalog.menu.tiles.join() ? "The usual order" : words(shownTiles(S.tiles, S.apps).slice(0, 3).map(rootName)) + " first") +
          (hidden ? ". " + hidden + (hidden === 1 ? " entry" : " entries") + " hidden" : "")),
        tongues().length && row("language", "Language", tongue(S.start) + (S.langs.size ? ", also " + words([""].concat([...S.langs].sort()).filter(c => c !== S.start).map(c => tongue(c))) : "")),
        h("a", { class: "row", href: "#systems" }, h("span", { class: "row-what" }, "In every build"), h("span", { class: "row-is" }, baseSystems().length + " systems, music and video"), h("span", { class: "row-go" }, "See"))
      ].filter(Boolean));
      drawRoom();
      $("switch").replaceChildren(...catalog.presets.map(p => h("button", { type: "button", class: "chip", onclick: () => { choose(p.id); window.scrollTo(0, 0); focusOn($("build-title")); } }, presetName(p))));
      const box = $("linked");
      box.hidden = guest || !arrived && !swap;
      if (swap) box.replaceChildren(h("p", null, swap.said), h("button", { type: "button", class: "linkish", onclick: () => { S = read(swap.text).s; swap = null; changed("Your build is back."); focusOn($("build-title")); } }, "Undo"),
        h("button", { type: "button", class: "linkish", onclick: () => { swap = null; DRAW.build(); focusOn($("build-title")); } }, "OK"));
      else if (!box.hidden) box.replaceChildren(h("p", null, arrived), h("button", { type: "button", class: "linkish", onclick: () => { arrived = ""; DRAW.build(); focusOn($("build-title")); } }, "OK"));
      // Said once in the whole build, here, with what is really in it. #q-experimental has the lists.
      const news = [[pickedExtras().filter(i => !UNDER[i] && experimental(i)).length, "extra"], [looks.length, "look"], [apps.length, "app"]].filter(x => x[0]).map(x => plural(x[0], x[1]));
      $("exp-line").replaceChildren(news.length ? "You'd be one of the first to try " + words(news) + " in here. " : "", h("a", { href: "#q-experimental" }, "What we have tried, and how you can help"));
      drawShare();
    },
    looks() { drawLooks(); },
    parts() {
      $("parts-lead").textContent = "Every build plays " + baseSystems().length + " systems, music and video. These extras come on top: more to play, and a book reader.";
      const one = o => {
        const on = S.sel.has(o.id);
        const own = o.packs.reduce((n, p) => n + (catalog.packs[p].download_bytes || 0), 0);
        const needs = o.requires.filter(r => !S.sel.has(r)).map(r => byId[r].name);
        return pick({ k: "part-" + o.id, on, name: o.name, size: o.off_only ? "" : "+" + size(own), under: UNDER[o.id],
          desc: (DESC[o.id] || o.desc || "") + (needs.length ? " Adds " + words(needs) + " too." : ""),
          run: now => {
            const said = [];
            if (now) add(S.sel, o.id, said); else remove(S.sel, o.id, said);
            const also = said.filter(i => i !== o.id).map(i => byId[i].name);
            changed(also.length && (now ? "Also added " + words(also) + ", which it needs." : "Also removed " + words(also) + ", which needed it."));
            const at = placeOfPart(o.id);
            demo(at[0], now ? at[1] : "");
          } });
      };
      const more = catalog.options.filter(o => UNDER[o.id] === "scummvm"), chosen = list => list.filter(o => S.sel.has(o.id)).length;
      // An emulator of its own, with a size or only a switch: one closed list, not sixty rows in the way.
      const small = catalog.options.filter(o => o.off_only || /^core-/.test(o.id)), note = catalog.groups.find(g => g.id === "switches").note;
      redraw($("part-list"), extras().filter(o => !more.includes(o) && !small.includes(o)).flatMap(o => o.id === "scummvm" && more.length ? [one(o), fold("scummvm", "Extras for ScummVM", chosen(more), more.map(one))] : [one(o)]),
        small.length && fold("emulators", "Single emulators", small[0].off_only ? 0 : chosen(small), small.map(one), small[0].off_only && note));
    },
    apps() {
      const ids = appIds(), first = START.filter(id => ids.includes(id) && pkgs[id].picture), rest = ids.filter(id => !first.includes(id)), group = id => GROUPS.findIndex(g => g[1].includes(id));
      const one = big => id => {
        const a = pkgs[id], more = [a.about.replace(/\bdownload\b/i, w => w[0] === "D" ? "Get" : "get")];
        if (a.pick) more.push(a.pick.toLowerCase().replace(/(^|\. )./g, c => c.toUpperCase()).replace(/\bpc\b/g, "PC").replace(/\bsunshine\b/g, "Sunshine").replace(/\blsdj\b/g, "LSDJ"));
        if (a.later) more.push("Fetches another " + size(a.later) + " on the handheld");
        return pick({ k: "app-" + id, on: S.apps.has(id), name: a.name, picture: a.picture, big, size: a.size ? "+" + size(a.size) : "", pill: notYet(id) ? "coming" : a.needs.includes("wifi") && "uses Wi-Fi",
          desc: more.map(m => m.replace(/\.+$/, "")).join(". ") + ".", run: now => {
            if (now && !fits(id)) { DRAW.apps(); return; }
            if (now) S.apps.add(id); else S.apps.delete(id);
            changed();
            const r = a.rows[0];
            if (r) demo(r[0], now ? "app:" + id + "/" + r[1] : "");
          } });
      };
      redraw($("app-list"), first.length && [h("h2", null, "Good ones to start with"), h("div", { class: "app-cards" }, first.map(one(true)))], rest.length && h("h2", null, "And " + rest.length + " more"),
        GROUPS.concat([["More", []]]).map((g, n) => {
          const mine = rest.filter(id => (group(id) < 0 ? GROUPS.length : group(id)) === n).sort((a, b) => pkgs[a].name.localeCompare(pkgs[b].name));
          return mine.length && fold("apps" + n, g[0], mine.filter(id => S.apps.has(id)).length, mine.map(one(false)), mine.map(id => h("span", null, h("b", null, pkgs[id].name), " " + pkgs[id].about.replace(/\.+$/, "") + ".")));
        }));
    },
    "fine-tune"() {
      $("tune-home").hidden = !offer.parts.menu; $("tune-language").hidden = !tongues().length;
      if (offer.parts.menu) drawTiles();
      if (tongues().length) drawTongues();
    },
    card() { if (goAhead && real() && !cannot() && (job.state !== "done" || job.of !== text())) { goAhead = false; make(); } goAhead = false; drawCard(); },
    features() { stage.menu.go("", ""); all(".see").forEach(b => b.setAttribute("aria-pressed", "false")); },
    systems() { drawSystems(); },
    "q-experimental"() { drawTried(); },
    install() {
      const name = S.look && pkgs[S.look] && pkgs[S.look].name;
      $("install-look").hidden = !name;
      if (name) $("install-look").textContent = "The first time it is the birdOS menu. " + name + " takes over after you first use Quit > Shutdown or Restart. That one time takes longer, with the screen dark, so let it finish.";
    }
  };
  // The start page's pictures: the menu as the launcher draws it, cut to the row that is meant, and apps as they ran.
  function drawFeats() {
    all("#feats [data-shot]").forEach(c => {
      const m = birdMenu.make(stage.data, stage.art, () => {}), at = c.dataset.shot.split(" ");
      m.set(Object.assign(menuState(), { tiles: catalog.menu.tiles, lang: "", hide: new Set(), apps: [] }));
      m.go(at[0], at[1]);
      c.width = 402; c.height = 268; c.setAttribute("aria-hidden", "true");
      c.getContext("2d").drawImage(m.canvas, 160, m.rowY() < 270 ? 30 : 104, 402, 268, 0, 0, 402, 268);
    });
    $("feats").append(...["playtime", "warbler-deck", "photos", "file-transfer"].filter(id => pkgs[id] && pkgs[id].picture).map(id =>
      h("li", null, h("img", { src: pkgs[id].picture, alt: "", width: "720", height: "480", loading: "lazy" }), h("h3", null, h("a", { href: "#apps" }, pkgs[id].name)), h("p", null, pkgs[id].about + "."))));
  }
  function drawTiles() {
    const shown = shownTiles(S.tiles, S.apps), last = S.tiles.length - 1;
    const move = (at, by) => { const t = S.tiles, id = t[at]; [t[at], t[at + by]] = [t[at + by], t[at]]; changed(); demo("", id); stage.says.textContent = rootName(id) + " is number " + (at + by + 1) + "."; };
    redraw($("tile-list"), S.tiles.map((id, at) => {
      const name = rootName(id), btn = (by, label, sign) => h("button", { type: "button", class: "mv", "data-k": "mv" + by + id, "aria-label": "Move " + name + " " + label,
        "aria-disabled": String(at + by < 0 || at + by > last), onclick: () => { if (at + by >= 0 && at + by <= last) move(at, by); } }, sign);
      return h("li", { "data-tile": id }, h("span", { class: "grip", "aria-hidden": "true", onpointerdown: drag }, "\u2261"), h("span", { class: "t-name" }, name, !shown.includes(id) && h("small", null, "Shows once you have an app for it")), btn(-1, "up", "\u2191"), btn(1, "down", "\u2193"));
    }));
    const free = catalog.menu.roots.map(r => r.id).filter(r => !S.tiles.includes(r));
    redraw($("spare"), free.map(id => {
      const s = h("select", { id: "swap-" + id, "data-k": "swap" + id, onchange: () => { if (s.value) { S.tiles[S.tiles.indexOf(s.value)] = id; changed(rootName(id) + " is on your home screen."); demo("", id); } } },
        h("option", { value: "" }, "choose"), S.tiles.filter(t => !catalog.menu.fixed.includes(t)).map(t => h("option", { value: t }, rootName(t))));
      return h("p", { class: "fit" }, h("label", { for: "swap-" + id }, "Put " + rootName(id) + " in place of"), " ", s);
    }));
    $("tiles-reset").hidden = S.tiles.join() === catalog.menu.tiles.join();
    const hidden = hiddenRows();
    $("rows-count").textContent = hidden.length ? " (" + hidden.length + " hidden)" : "";
    redraw($("rows"), catalog.menu.roots.map(root => {
      const rows = catalog.menu.rows.filter(r => r.root === root.id);
      return rows.length && h("fieldset", null, h("legend", null, root.name), rows.map(r => {
        const stays = r.id === "menu-manage-appearance" && pickedLooks().length > 0, off = rowAbove(r), node = r.id.slice(5).replace(/-/g, ".");
        return h("label", { class: "mini-pick", style: "--in:" + r.depth }, h("input", { type: "checkbox", "data-k": "row" + r.id, checked: !off && !S.hide.has(r.id), disabled: off || stays,
          onchange: e => { const now = e.target.checked; if (now) S.hide.delete(r.id); else S.hide.add(r.id); changed(); demo(node.slice(0, node.lastIndexOf(".")), now ? node : ""); } }), r.name, stays && h("small", null, "stays: you switch looks there"));
      }));
    }));
  }
  // A row follows the finger or the mouse. Its neighbours step aside, so it stays in the page and keeps the pointer.
  function drag(e) {
    if (e.button) return;
    e.preventDefault();
    const li = e.target.closest("li"), list = li.parentNode, grip = e.target;
    let from = e.clientY;
    const shift = y => { li.style.transform = "translateY(" + y + "px)"; };
    const move = ev => {
      if (ev.clientY > innerHeight - 110) window.scrollBy(0, 8); else if (ev.clientY < 130) window.scrollBy(0, -8);
      const next = li.nextElementSibling, prev = li.previousElementSibling, tall = li.offsetHeight;
      if (next && ev.clientY - from > tall / 2) { list.insertBefore(next, li); from += tall; }
      else if (prev && from - ev.clientY > tall / 2) { list.insertBefore(prev, li.nextSibling); from -= tall; }
      shift(ev.clientY - from);
    };
    const end = ev => {
      ["pointermove", "pointerup", "pointercancel"].forEach(t => grip.removeEventListener(t, t === "pointermove" ? move : end));
      const now = [...list.children].map(x => x.dataset.tile), id = li.dataset.tile;
      if (ev.type === "pointerup" && now.join() !== S.tiles.join()) {
        S.tiles = now; changed(); demo("", id);
        stage.says.textContent = rootName(id) + " is number " + (now.indexOf(id) + 1) + ".";
      } else drawTiles();
    };
    grip.setPointerCapture(e.pointerId);
    li.classList.add("held");
    grip.addEventListener("pointermove", move); grip.addEventListener("pointerup", end); grip.addEventListener("pointercancel", end);
  }
  function drawTongues() {
    const can = tongues();
    const set = (c, on) => { if (on) { if (!S.langs.size) S.start = c; S.langs.add(c); } else { S.langs.delete(c); if (S.start === c) S.start = ""; } changed(); demo("", ""); };
    redraw($("lang-list"), pick({ k: "lang-en", on: true, fixed: true, name: "English", desc: "Always there." }),
      can.map(c => pick({ k: "lang-" + c, on: S.langs.has(c), name: tongue(c), lang: c, desc: tongue(c, "en") + ".", run: on => set(c, on) })));
    const sel = $("start-in");
    $("start-row").hidden = !S.langs.size;
    sel.replaceChildren(...[""].concat(can.filter(c => S.langs.has(c))).map(c => h("option", { value: c }, tongue(c))));
    sel.value = S.start;
    const want = ((navigator.languages || [navigator.language || ""])[0] || "").slice(0, 2).toLowerCase(), hint = $("lang-hint");
    hint.hidden = !can.includes(want) || S.langs.has(want);
    if (!hint.hidden) hint.replaceChildren("Your browser is set to " + tongue(want, "en") + ". ", h("button", { type: "button", class: "linkish", onclick: () => { S.langs.add(want); S.start = want; changed(); demo("", ""); focusOn($("start-in")); } }, "Start in " + tongue(want)));
  }
  let sending = false;
  function drawShare() {
    if (document.activeElement !== $("build-name")) $("build-name").value = S.name;
    $("share-link").value = link();
    $("share-said").textContent = "";
    $("link-row").hidden = true;
    $("share-lead").textContent = (PHONE ? lead("On your computer it is still yours. Anyone else gets a copy of their own.", "Making the card needs a computer. Anyone else gets a copy of their own.")
      : "Whoever opens it gets a copy of their own.") + " The link holds your choices and nothing about you.";
    redraw($("share-acts"), h("button", { type: "button", class: "btn", "data-k": "sh-a", onclick: e => shareIt(e.currentTarget) }, "Share"),
      PHONE && h("button", { type: "button", class: "btn quiet", "data-k": "sh-c", "aria-expanded": String(sending), "aria-controls": "send", onclick: () => { sending = !sending; drawShare(); } }, "Send to my computer"),
      PHONE && real() && h("a", { class: "more", href: "#card" }, "Make the card file on this phone instead"));
    // An app for mail may not be there, so copying comes first.
    $("send").hidden = !PHONE || !sending;
    const mine = link() + "&to=me", mail = "mailto:?subject=" + encodeURIComponent(buildName() + " (birdOS)") + "&body=" + encodeURIComponent(lead("My birdOS build. Cards can be made once birdOS is out.", "Open this on a computer to make the card:") + "\n\n" + mine);
    redraw($("send-acts"), h("button", { type: "button", class: "btn", "data-k": "sh-d", onclick: e => copy(e.currentTarget, mine) }, "Copy link"), h("a", { class: "btn quiet", href: mail, "data-k": "sh-e" }, "Email it"));
    drawPoster();
  }
  // The phone's own way to send a link, or else the link is copied.
  function shareIt(from) {
    if (!navigator.share) { copy(from); return; }
    let p;
    try { p = navigator.share({ title: buildName(), text: "My birdOS. Open it, change it, make it yours.", url: link() }); } catch (e) { p = Promise.reject(e); }
    p.catch(e => { if (e.name !== "AbortError") copy(from); });
  }
  // A build that is new here hatches once. Without motion its picture is simply there.
  let hatched = "";
  function hatch() {
    const now = text(), box = $("hatch");
    if (now === hatched || STILL) return;
    hatched = now;
    const egg0 = '<svg viewBox="0 0 100 124"><path d="M50 6C76 6 94 48 94 74C94 102 75 118 50 118C25 118 6 102 6 74C6 48 24 6 50 6Z" fill="#FFF6E6" stroke="#0B0D15" stroke-width="7"/><g fill="#FF8A3C"><circle cx="36" cy="48" r="7"/><circle cx="66" cy="62" r="9"/><circle cx="33" cy="86" r="10"/><circle cx="68" cy="96" r="6"/></g></svg>';
    box.innerHTML = egg0 + egg0 + ["#FF8A3C", "#FFD34D", "#B79CF5", "#FF8FB1", "#A9D8B8", "#FF8A3C", "#5B7DE8", "#FFD34D", "#FF8FB1", "#A9D8B8"].map((c, i) =>
      '<i style="--c:' + c + ";--x:" + Math.round(Math.cos(i * .63 + .2) * 260) + "%;--y:" + Math.round(Math.sin(i * .63 + .2) * 330 - 90) + "%;--r:" + i * 70 + 'deg"></i>').join("");
    box.hidden = false;
    $("print").classList.remove("new"); void $("print").offsetWidth; $("print").classList.add("new");
    setTimeout(() => { box.hidden = true; box.replaceChildren(); $("print").classList.remove("new"); }, 2600);
  }
  const GROUPS = [["Games", ["achievements", "moonlight", "playtime", "scraper", "picture", "shortcuts", "games", "patches"]], ["Music, pictures and the web", ["radio", "photos", "kerf", "lgpt", "sunvox", "warbler-deck", "browser"]],
    ["Everyday", ["clock", "calculator", "files", "file-transfer", "battery", "screen", "brattoi"]], ["Saves", ["backup", "cloud", "syncthing", "romm"]], ["For tinkerers", ["terminal", "tailscale", "remote-access"]]];
  const START = ["file-transfer", "playtime", "scraper", "warbler-deck", "photos", "clock"];
  // A folded list. It stays as the person left it when the page is drawn again.
  const unfolded = new Set();
  function fold(key, name, chosen, rows, says) {
    return h("details", { class: "fold", open: unfolded.has(key), ontoggle: e => { if (e.target.open) unfolded.add(key); else unfolded.delete(key); } },
      h("summary", { "data-k": "fold" + key }, h("span", null, name, " (" + rows.length + ")"), chosen > 0 && h("span", { class: "pill good" }, chosen + " picked"), says && h("small", null, says)), h("div", { class: "picks" }, rows));
  }
  function pick(o) {
    const id = "k-" + o.k;
    return h("label", { class: "pick" + (o.under ? " under" : "") + (o.big ? " shown" : o.picture ? " pic" : ""), for: id },
      o.picture && h("img", { src: o.picture, alt: "", width: "720", height: "480", loading: "lazy" }),
      h("input", { type: "checkbox", id, "data-k": o.k, checked: o.on, disabled: !!o.fixed, onchange: e => o.run(e.target.checked) }),
      h("span", { class: "pick-name", lang: o.lang }, o.name, o.pill && h("span", { class: "pill" }, o.pill)), h("span", { class: "sz" }, o.size || ""), h("span", { class: "desc" }, o.desc));
  }
  function describe() {
    return [cap(about(total().file)), h("span", { class: "extra" }, sizeUnknown() ? ". Looks and apps add a little more" : "")];
  }
  // As the updater counts (handheld.py): the update file with every extra in it, and two copies of what this card has.
  const updateRoom = () => bytes(new Set(catalog.options.map(o => o.id))) + 2 * bytes(S.sel);
  function drawRoom() {
    const left = room();
    $("room").textContent = left < 0 ? "it is too big by " + size(-left) + ". Pick a bigger card or leave something out."
      : "it leaves about " + (left / 1e9).toFixed(left < 1e11 ? 1 : 0) + " GB for your games." + (sizeUnknown() ? " Looks and apps take a little of that." : "") +
      " Keep roughly " + (updateRoom() / 1e9).toFixed(1) + " GB of it free, because updates need room.";
    $("room").className = left < 0 ? "warn" : "";
  }
  const baseSystems = () => systems.filter(o => !extras().some(c => c.covers.includes(o.id)));
  const rootName = id => catalog.menu.roots.find(r => r.id === id).name;
  // Create and Tools show only once there is an app for them.
  function shownTiles(tiles, apps) {
    const roots = new Set([...apps].flatMap(id => pkgs[id] && pkgs[id].roots || []));
    return tiles.filter(t => (t !== "create" && t !== "tools") || roots.has(t));
  }

  // ---------- Looks ----------
  const KINDS = [["places", "Places and nature"], ["tiles", "Tiles and grids"], ["cards", "Cards and covers"], ["tech", "Old tech"], ["lists", "Clear lists"], ["friends", "Characters"]];
  // The filters. A link can still name one of KINDS (#looks-places), which then shows beside them.
  const TAGS = [["dark", "Dark"], ["light", "Light"], ["calm", "Calm"], ["old", "Retro"], ["big", "Big and clear"], ["kids", "For children"]];
  const MORE = [["colourful", "Colorful"]];
  const FEW = 11;
  let allLooks = false;
  let tag = "";
  const hasTag = (id, t) => KINDS.some(k => k[0] === t) ? look(id).kind === t : t === "kids" ? parseInt(look(id).ages, 10) < 13 : (look(id).tags || []).includes(t);
  function lookWords(id) {
    const l = look(id), k = KINDS.find(x => x[0] === l.kind);
    return [pkgs[id].name, id, lookAbout(id), l.like, k && k[1], l.words, TAGS.concat(MORE).filter(t => hasTag(id, t[0])).map(t => t[1]).join(" "), l.ages && "kids children ages " + l.ages, l.moves ? "moving" : "still"].join(" ").toLowerCase();
  }
  // The menu a build starts with. One that isn't on the card yet takes the place of the last one.
  function wear(id) {
    peek = "";
    // On the start page the screen may have left the window. What changes has to be seen.
    if (here.name === "home" && stage.el.getBoundingClientRect().top < -80) stage.el.scrollIntoView({ block: "start", behavior: STILL ? "auto" : "smooth" });
    const was = S.look, before = text(), off = id && was && id !== was && !S.apps.has(id);
    if (id === was) { render(); return; }
    if (id && !S.apps.has(id)) {
      if (was) S.apps.delete(was);
      if (!fits(id)) { if (was) S.apps.add(was); return; }
      S.apps.add(id);
    }
    if (!started && was) S.apps.delete(was);
    S.look = id;
    const said = off && pkgs[id].name + " took the place of " + pkgs[was].name + ".";
    if (started) { changed(said, off && before, true); return; }
    keepTry();
    hop();
    if (off) { undoText = before; toast(said, true, true); }
    render();
  }
  // More looks on the same card, to switch between on the handheld.
  function bring(id, on) {
    if (on && !fits(id)) return;
    if (on) S.apps.add(id); else { S.apps.delete(id); if (S.look === id) S.look = ""; }
    changed();
  }
  function drawWearing() {
    [$("wearing"), $("wearing-2")].forEach(box => {
      box.hidden = started || !S.look;
      if (!box.hidden) box.replaceChildren(pkgs[S.look].name + " goes with whichever you pick.", h("button", { type: "button", class: "linkish", onclick: () => wear("") }, "Back to the birdOS menu"));
    });
  }
  function drawLooks() {
    const ids = lookIds(), q = $("look-find").value.trim().toLowerCase().split(/\s+/).filter(Boolean), now = showing(), step = started;
    $("looks-title").textContent = step ? "What should it look like?" : ids.length + " looks to try on";
    $("looks-lead").textContent = step ? "Press one and it is on. Your card can hold more, to switch between on the handheld." : "Same menu, dressed another way. Press one to put it on and see it move.";
    const box = $("look-tags"), at = box.scrollLeft;
    redraw(box, [["", "All"]].concat(TAGS, KINDS.filter(k => k[0] === tag)).filter(t => !t[0] || ids.some(id => hasTag(id, t[0]))).map(t => h("button", { type: "button", class: "chip", "data-k": "tag" + t[0], "aria-pressed": String(tag === t[0]),
      onclick: () => { tag = t[0]; drawLooks(); } }, t[1])));
    box.scrollLeft = at;
    const found = ids.filter(id => (!tag || hasTag(id, tag)) && q.every(w => lookWords(id).includes(w))), plain = !q.length && !tag;
    const few = plain && !allLooks && ids.length > FEW + 2, shown = few ? found.filter((id, i) => i < FEW || id === now || started && S.apps.has(id)) : found;
    $("look-count").hidden = plain;
    $("look-count").textContent = found.length ? plural(found.length, "look") : "No look like that. Try another word, such as sea, dark or cards.";
    const card = (id, name, src) => h("div", { class: "lk" }, h("button", { type: "button", class: "lk-on", "data-k": "wear" + id, "data-look": id, "aria-pressed": String(now === id), title: id ? lookAbout(id) : "", onclick: () => wear(id) },
      h("span", { class: "lk-pic" }, h("img", { src, alt: "", width: "360", height: "240", loading: "lazy" })), name),
      look(id).art && h("a", { class: "credit", href: look(id).art_url, target: "_blank", rel: "noopener" }, "Art: " + look(id).art),
      started && (id === S.look ? h("span", { class: "lk-first" }, "Your build starts with it") : !id ? h("span", { class: "lk-first" }, "Always on your card")
        : h("button", { type: "button", class: "lk-more", "data-k": "more" + id, "aria-pressed": String(S.apps.has(id)), "aria-label": (S.apps.has(id) ? "On your card: " : "Also put on my card: ") + name, onclick: () => bring(id, !S.apps.has(id)) }, S.apps.has(id) ? "\u2713 On your card" : "+ Also put on card")));
    redraw($("look-out"), (plain ? [card("", "birdOS", "menu.png")] : []).concat(shown.map(id => card(id, pkgs[id].name, look(id).picture))));
    $("look-all-row").hidden = !few;
    $("look-all").textContent = "Show all " + ids.length;
    drawInfo();
  }
  // Beside the screen: what the look is, and on the other steps, on a phone, whose look it is.
  function drawInfo() {
    const id = showing(), l = look(id), box = $("look-info"), here1 = here.name === "looks";
    box.className = "look-info" + (here1 ? "" : " only-small");
    if (!here1) { box.replaceChildren(h("h2", null, id ? pkgs[id].name : "birdOS"), h("p", null, "Your look.")); return; }
    const others = pickedLooks().filter(x => x !== S.look && started);
    const facts = [l.moves === true && "Keeps moving for a while", l.moves === false && "Still until you press a button", l.ages && "Made for ages " + l.ages, id && notYet(id) && "Not in this release yet"].filter(Boolean);
    redraw(box, h("h2", null, id ? pkgs[id].name : "birdOS"), h("p", { class: "about" }, id ? lookAbout(id) : "Our own menu. Small, quick, and it has a quail."),
      facts.length && h("p", { class: "facts" }, facts.join(". ") + "."),
      l.art && h("p", null, h("a", { class: "credit", href: l.art_url, target: "_blank", rel: "noopener" }, "Art: " + l.art)),
      peek && h("p", { class: "doing" }, h("button", { type: "button", class: "btn", "data-k": "put-on", onclick: () => wear(id) }, "Use this look")),
      others.length > 0 && h("p", { class: "facts" }, "Also on your card: " + words(others.map(x => pkgs[x].name)) + "."));
  }
  // ---------- Systems ----------
  const MAKERS = [["Nintendo", "fc snes n64 gb gbc gba nds gw sgb vb pokemini"], ["Sega", "md ms gg 32x segacd saturn dreamcast segapico sg1000"], ["Atari", "a2600 a5200 a7800 lynx atari800 atarist"], ["NEC", "pce pcecd supergrafx"],
    ["SNK", "neogeo neocd ngp"], ["Arcade", "mame fbneo cps1 cps2 cps3 atomiswave naomi hbmame"], ["Other consoles and handhelds", "coleco intv odyssey2 channelf vectrex ws supervision megaduck arduboy uzebox"],
    ["Home computers", "amiga c64 cpc dos msx x68000 zx81 zxs"], ["Small made-up consoles", "pico tic80 wasm4 vircon32 chip8"], ["Games and engines", "doom quake cavestory scummvm easyrpg openbor portmaster"]];
  const SYS_NAMES = { "sys-atarist": "Atari ST", "sys-easyrpg": "RPG Maker", "sys-scummvm": "ScummVM", "sys-supergrafx": "SuperGrafx", "sys-wasm4": "WASM-4", "sys-zx81": "ZX81", psp: "PSP", nds: "Nintendo DS" };
  // What a person has to know before copying a game, in place of the catalog's words for builders.
  const SYS_SAYS = { "sys-amiga": "Most games need a Kickstart ROM.", "sys-atarist": "Needs a TOS ROM. The free EmuTOS works as one.", "sys-cavestory": "Copy the free game's folder here, with Doukutsu.exe in it.", "sys-doom": "Copy a WAD file here, for example the free Freedoom.",
    "sys-easyrpg": "For RPG Maker 2000 and 2003 games, one file for each game.", "sys-neocd": "Needs the Neo Geo CD BIOS, in the folder neocd.", "sys-ps": "Works without a BIOS. A real one is optional.", "sys-quake": "Copy the game's id1 folder here.",
    "sys-saturn": "Most Saturn games are too heavy for this handheld. Some 2D games are playable, 3D ones mostly are not.", "sys-segacd": "Needs a Sega CD BIOS for each region you play.", "sys-sgb": "Game Boy games with the border and colors they bring.", "sys-vb": "In red and black, as on the original.",
    psp: "", nds: "", portmaster: "PC games that people have made fit. Getting them needs Wi-Fi." };
  // What else people call them. Spaces, hyphens and accents don't matter.
  const ALSO = { "sys-md": "genesis,sega", "sys-ps": "ps1,psx,psone,playstation 1", "sys-fc": "nintendo entertainment system", "sys-snes": "super nes,super nintendo,super famicom,sfc", "sys-n64": "n64", nds: "ds,drastic",
    psp: "ppsspp,playstation portable", "sys-pce": "turbografx,tg16", "sys-pcecd": "turbografx cd", "sys-ms": "sms,sega", "sys-gg": "sega", "sys-segacd": "mega cd,scd", "sys-32x": "mega 32x", "sys-dreamcast": "dc,sega", "sys-ngp": "ngpc,snk",
    "sys-neogeo": "snk,aes,mvs", "sys-a2600": "vcs", "sys-zxs": "spectrum,sinclair", "sys-zx81": "sinclair", "sys-ws": "wsc,swan", "sys-gw": "gnw,game and watch", "sys-mame": "arcade", "sys-fbneo": "fba,arcade", "sys-cps1": "arcade,cps1",
    "sys-cps2": "arcade,cps2", "sys-cps3": "arcade,cps3", "sys-naomi": "arcade", "sys-atomiswave": "arcade", "sys-hbmame": "arcade", "sys-dos": "msdos,pc", portmaster: "ports,pc" };
  // Asked for often, and not played. What isn't here gets an answer that also holds for a misspelt name.
  const NOT_PLAYED = { "PlayStation 2": "ps2", "PlayStation 3": "ps3", "PlayStation 4": "ps4", "PlayStation 5": "ps5", "PlayStation Vita": "ps vita,vita,psv", GameCube: "gamecube,nintendo gamecube,gc,ngc", Wii: "wii,nintendo wii", "Wii U": "wii u,wiiu",
    "Nintendo 3DS": "3ds,n3ds,new 3ds", "Nintendo Switch": "switch,nsw,switch 2", Xbox: "xbox,original xbox", "Xbox 360": "xbox 360,x360", "Atari Jaguar": "jaguar,jag", "3DO": "3do", "PC-FX": "pcfx", "CD-i": "cdi" };
  const sysName = o => SYS_NAMES[o.id] || o.name;
  function drawSystems() {
    const part = {}, q0 = $("sys-find").value;
    extras().forEach(c => c.covers.forEach(i => { part[i] = c; }));
    const plain = s => s.toLowerCase().normalize("NFD").replace(/[^a-z0-9]/g, ""), q = plain(q0);
    // "ps2" is also in CPS2. Whoever types it means the console.
    const not = Object.keys(NOT_PLAYED).find(n => [n].concat(NOT_PLAYED[n].split(",")).some(t => plain(t) === q));
    const list = not ? [] : systems.filter(o => !q || [o.name, sysName(o), o.folder].concat((ALSO[o.id] || "").split(",")).some(t => plain(t).includes(q)));
    const tried = list.filter(o => !experimental(o.id)), rest = list.filter(o => experimental(o.id)), extra = systems.length - baseSystems().length;
    $("sys-count").replaceChildren(...(q ? [list.length ? plural(list.length, "system") : not ? not + " is not supported. birdOS doesn't play its games." : "Nothing here is called \u201c" + q0.trim() + "\u201d. A system that isn't on this page is not supported. ", !list.length && !not && h("a", { href: DISCORD_URL, target: "_blank", rel: "noopener" }, "Ask for it")]
      : [systems.length + " in all: " + baseSystems().length + " in every build, and " + extra + " that come with an extra you add."]).filter(Boolean));
    const item = o => h("details", { class: "sys", open: q !== "" && list.length < 4 }, h("summary", null, sysName(o)), h("div", null,
      h("p", null, "Games go in ", h("code", null, "ROMS/" + o.folder), (o.types || []).length > 0 && ", as " + words(o.types), "."),
      (SYS_SAYS[o.id] || !(o.id in SYS_SAYS) && !/^(RetroArch .* core|Standalone \w+)\.$/.test(o.desc) && o.desc) && h("p", null, SYS_SAYS[o.id] || o.desc),
      o.bios.length > 0 && h("p", null, "BIOS file: ", h("code", null, o.bios.join(", "))),
      part[o.id] && h("p", null, "Comes with the extra ", h("a", { href: "#parts" }, part[o.id].name), S.sel.has(part[o.id].id) && started ? ", which is in your build." : ".")));
    const group = (name, of) => of.length > 0 && h("section", null, h("h3", null, name), h("div", { class: "systems" }, of.map(item)));
    const order = (ids, of) => ids.map(i => of.find(o => o.id === "sys-" + i || o.id === i)).filter(Boolean);
    const known = MAKERS.map(m => [m[0], order(m[1].split(" "), rest)]), seen = known.flatMap(m => m[1]);
    $("sys-list").replaceChildren(...[
      tried.length > 0 && h("section", { class: "tried" }, h("h2", null, "The ones we play ourselves"), h("div", { class: "systems" }, order("gb gba snes md pce ps n64 dreamcast nds psp".split(" "), tried).concat(tried.filter(o => !/^(sys-(gb|gba|snes|md|pce|ps|n64|dreamcast)|nds|psp)$/.test(o.id))).map(item))),
      rest.length > 0 && h("div", null, h("h2", null, "And " + rest.length + " more"), h("p", { class: "hint" }, "They wait for their first player. ", h("a", { href: "#q-experimental" }, "What that means"))),
      ...known.map(m => group(m[0], m[1])), group("More", rest.filter(o => !seen.includes(o)))].filter(Boolean));
  }
  let systems = [];
  // The one place that says what was tried on a console and what wasn't, with the counts and every name.
  function drawTried() {
    const yes = systems.filter(o => !experimental(o.id)), no = systems.filter(o => experimental(o.id));
    const names = list => words(list.map(sysName).sort((a, b) => a.localeCompare(b))) + ".", pk = ids => words(ids.map(id => pkgs[id].name)) + ".";
    const left = [plural(no.length, "system"), lookIds().length && plural(lookIds().length, "look"), appIds().length && plural(appIds().length, "app")].filter(Boolean);
    $("exp-counts").textContent = "We play " + yes.length + " of the " + systems.length + " systems on our own consoles, and the menu, music, films and books. " + words(left) + " are waiting for their first players.";
    const more = (name, says) => h("details", { class: "fold" }, h("summary", null, name), h("p", null, says));
    $("exp-lists").replaceChildren(...[more("Played by us (" + yes.length + " systems)", names(yes)), more("Experimental systems (" + no.length + ")", names(no)),
      lookIds().length && more("Experimental looks (" + lookIds().length + ")", pk(lookIds().sort((a, b) => pkgs[a].name.localeCompare(pkgs[b].name)))), appIds().length && more("Experimental apps (" + appIds().length + ")", pk(appIds().sort((a, b) => pkgs[a].name.localeCompare(pkgs[b].name))))].filter(Boolean));
  }

  // ---------- A picture of the build ----------
  let posterTurn = 0;
  const shots = {};
  function drawPoster() {
    const c = $("poster"), x = c.getContext("2d"), turn = ++posterTurn, id = S.look && look(S.look).picture ? S.look : "";
    const looks = id ? pkgs[id].name : "", apps = pickedApps(), have = pickedExtras().filter(i => !UNDER[i]).map(short);
    const line = [have.length && cap(words(have)), apps.length && words(apps.slice(0, 3).map(i => pkgs[i].name)) + (apps.length > 3 ? " and " + (apps.length - 3) + " more" : "")].filter(Boolean).join(". ");
    const font = (w, s) => w + " " + s + "px ui-rounded, 'SF Pro Rounded', 'Arial Rounded MT Bold', Nunito, system-ui, sans-serif";
    c.setAttribute("aria-label", "A picture of your build: " + buildName() + (looks ? ", with the " + looks + " look" : ""));
    $("poster-said").textContent = "";
    const paint = pic => {
      if (turn !== posterTurn) return;
      const small = h("canvas", { width: "12", height: "9" }), s = small.getContext("2d");
      s.imageSmoothingQuality = "high"; s.drawImage(pic, 0, 0, 12, 9);
      x.imageSmoothingEnabled = true; x.imageSmoothingQuality = "high";
      x.drawImage(small, 0, 0, 1200, 1030);
      x.fillStyle = "rgba(11,13,21,.5)"; x.fillRect(0, 0, 1200, 1030);
      x.save(); x.translate(0, 60);
      x.fillStyle = "#0B0D15"; x.beginPath(); x.roundRect(110, 92, 980, 659, 30); x.fill();
      x.save(); x.beginPath(); x.roundRect(128, 110, 944, 623, 14); x.clip(); x.drawImage(pic, 128, 107, 944, 629); x.restore();
      quail(x, 930, -47, .72);
      x.textBaseline = "alphabetic"; x.fillStyle = "#FFF6E6";
      const fitted = (t, w, sizeAt, y) => { let n = sizeAt; do { x.font = font(w, n); n -= 2; } while (x.measureText(t).width > 980 && n > 18); x.fillText(t, 110, y, 980); };
      fitted(S.name || kindName() + withLook(), 800, 84, 844);
      fitted([S.name && kindName() + withLook(), line].filter(Boolean).join(". ") || "Only the essentials", 600, 40, 902);
      x.fillStyle = "#FF8A3C"; fitted("birdOS for the RG34XX-SP" + (id && look(id).art ? ". Art: " + look(id).art : ""), 700, 30, 948);
      x.restore();
    };
    if (!id) { const m = birdMenu.make(stage.data, stage.art, () => {}); m.set(menuState()); paint(m.canvas); }
    else if (shots[id]) paint(shots[id]);
    else picture(look(id).picture).then(p => { shots[id] = p; paint(p); }).catch(() => {});
    const file = then => { try { c.toBlob(b => then(b), "image/png"); } catch (e) { then(null); } };
    const failed = () => { $("poster-said").textContent = "This browser didn't allow it. A screenshot works too."; };
    $("poster-acts").replaceChildren(h("button", { type: "button", class: "btn quiet", onclick: () => file(b => {
      if (!b) { failed(); return; }
      const pic = new File([b], "my-birdos.png", { type: "image/png" });
      if (PHONE && navigator.canShare && navigator.canShare({ files: [pic] })) { navigator.share({ files: [pic] }).catch(e => { if (e.name !== "AbortError") failed(); }); return; }
      const url = URL.createObjectURL(b), a = h("a", { href: url, download: "my-birdos.png" });
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 10000);
      $("poster-said").textContent = "Saved as my-birdos.png.";
    }) }, "Save the picture"));
  }
  // The same quail as #bird.
  function quail(x, left, top, scale) {
    const line = (d, w, fill) => { const p = new Path2D(d); if (fill) { x.fillStyle = fill; x.fill(p); } x.lineWidth = w; x.stroke(p); };
    x.save(); x.translate(left, top); x.scale(scale, scale); x.strokeStyle = "#0B0D15"; x.lineCap = x.lineJoin = "round";
    [78, 124].forEach(at => line("M" + (at - 14) + " 192a14 8 0 1 0 28 0a14 8 0 1 0 -28 0", 7, "#FFD34D"));
    line(document.querySelector("#bird > path").getAttribute("d"), 8, "#FF8A3C");
    line("M21 148Q41 148 41 166", 7); line("M181 146Q161 146 161 164", 7);
    x.fillStyle = "#0B0D15";
    [87, 151].forEach(at => { x.beginPath(); x.ellipse(at, 122, 5.6, 7, 0, 0, 7); x.fill(); });
    line("M113 128C116 121 126 122 136 135C128 140 119 141 114 138C111 135 111 132 113 128Z", 5.5, "#FFD34D");
    x.restore();
  }

  // ---------- Making the card file ----------
  const job = { state: "ready", done: 0, total: 1, of: "", blob: null, url: "", why: "" };
  const fileName = () => "birdOS-" + offer.version + ".img.gz";
  // Shown on the page, but not among the parts of this card.
  const notYet = id => !!image && !(image.apps && image.apps[id]);
  const leftOut = () => { const l = [...S.apps].filter(id => pkgs[id] && notYet(id)).map(id => pkgs[id].name); return l.length ? " Not in this release yet, so left out: " + words(l) + "." : ""; };
  function cannot() {
    if (typeof CompressionStream !== "function" || !(window.crypto && crypto.subtle)) return "This browser can't make the card file. Use a current Chrome, Edge, Firefox or Safari.";
    if (!image) return imageProblem || "The card's parts aren't available right now.";
    return room() < 0 ? "Your build is too big for the card size you picked." : "";
  }
  // Before the release: what the build is, and that the file is still to come.
  function drawSoon() {
    $("card-title").textContent = "No card to make yet";
    $("card-lead").textContent = buildName() + ", " + about(total().file) + (sizeUnknown() ? " and a little more for looks and apps" : "") + ". Cards can be made once birdOS is out. There is no date yet.";
    $("walk").hidden = $("card-next").hidden = true;
    $("card-status").textContent = STORES ? "Your build is kept in this browser. Its link brings it back anywhere." : "This browser keeps nothing. Your build's link brings it back.";
    redraw($("card-acts"), h("a", { class: "btn", href: "#share", "data-k": "card-b" }, "Share my build"),
      h("a", { class: "btn quiet", href: DISCORD_URL, target: "_blank", rel: "noopener", "data-k": "card-c" }, "Tell me on Discord when it's out"));
    $("card-hint").textContent = "Once it is out, your browser puts the card file together right here, from exactly what you picked.";
  }
  function drawCard(focus) {
    if (!real()) { drawSoon(); return; }
    const no = cannot(), stale = job.of && job.of !== text(), acts = [], j = job.state, busy = j === "making";
    const btn = (label, run, quiet) => h("button", { type: "button", class: "btn" + (quiet ? " quiet" : ""), "data-k": quiet ? "card-b" : "card-a", onclick: run }, label);
    const T = $("card-title"), L = $("card-lead"), st = $("card-status"), done = j === "done" && !stale;
    $("walk").hidden = !busy;
    step();
    st.className = "";
    $("card-hint").textContent = busy ? "Keep this tab open. You can look around the site while it works." : done ? "" : "Your browser puts it together from the parts you picked and checks each one. Your choices aren't sent anywhere.";
    $("card-next").hidden = !done;
    if (busy) {
      T.textContent = "Putting it together";
      L.textContent = buildName() + ".";
      st.textContent = size(job.done) + " of " + size(job.total);
      acts.push(btn("Cancel", () => { job.cancelled = true; }, true));
    } else if (j === "done") {
      T.textContent = stale ? "Your card file has earlier choices" : "It's ready";
      L.textContent = stale ? "You changed your build after this file was made. Make it again to have the change on your card." : buildName() + ". One file, with exactly what you picked." + leftOut();
      st.textContent = "";
      const save = h("a", { class: "btn" + (stale ? " quiet" : ""), href: job.url, download: fileName(), "data-k": "card-save", onclick: () => { job.saved = true; window.removeEventListener("beforeunload", keepOpen); setTimeout(() => drawCard(), 0); } }, stale ? "Download the earlier file" : "Download your card file");
      if (stale && !no) acts.push(btn("Make it again", make));
      acts.push(save);
      if (job.saved && !stale) L.textContent = PHONE ? "The file is saved on this phone. Writing it to a card still needs a computer." : "The file is saved. Next, put it on a card.";
    } else {
      T.textContent = j === "failed" ? "That didn't work" : "Make your card";
      L.textContent = j === "failed" ? job.why + " Your choices are kept." : buildName() + ", " + about(total().file) + ". You get one file to put on a memory card." + leftOut();
      st.textContent = no || (j === "cancelled" ? "Stopped. Your choices are kept." : "");
      if (no) st.className = "warn"; else acts.push(btn(j === "failed" ? "Try again" : "Make my card", make));
      if (!image) acts.push(btn("Look again", () => getImage().then(() => { refresh(); render(); })));
    }
    redraw($("card-acts"), acts);
    if (focus && here.name === "card") focusOn(T);
  }
  function step() {
    const at = job.total ? job.done / job.total : 0;
    $("progress").value = at;
    $("walk").style.setProperty("--done", at);
  }
  function progress(done, all) {
    job.done = done; job.total = all;
    if (done / all >= job.told + .25) { job.told = Math.floor(done / all * 4) / 4; $("card-said").textContent = Math.round(job.told * 100) + " percent"; }
    if (here.name === "card") { step(); $("card-status").textContent = size(done) + " of " + size(all); }
    drawBar();
  }
  const keepOpen = e => { e.preventDefault(); e.returnValue = ""; };
  function getImage() {
    imageProblem = "";
    return fetch("card/card.json").then(r => { if (!r.ok) throw new Error(); return r.arrayBuffer(); }).then(buf => crypto.subtle.digest("SHA-256", buf).then(hash => {
      if (hex(hash) !== offer.download.sha256) throw new Error();
      const plan = JSON.parse(new TextDecoder().decode(buf));
      if (plan.name !== offer.download.release || !plan.tiles || !Object.keys(catalog.packs).every(p => plan.packs[p])) throw new Error();
      // Real sizes take the place of the estimates.
      const sizes = plan.sizes = { "": 0 };
      plan.parts.forEach(p => { sizes[p.pack || ""] = (sizes[p.pack || ""] || 0) + p.bytes; });
      catalog.sizes.base_download = sizes[""];
      Object.keys(catalog.packs).forEach(p => { catalog.packs[p].download_bytes = sizes[p]; });
      Object.keys(plan.apps || {}).forEach(id => { plan.apps[id].size = sizes["app:" + id]; });
      image = plan;
    })).catch(() => { imageProblem = "The card's parts can't be reached right now."; });
  }
  // A dropped connection or a busy server gets two more tries.
  function getPart(file, tries) {
    if (job.cancelled) return Promise.reject(new Error("cancelled"));
    return fetch("card/" + file).then(r => {
      if (r.ok) return r.arrayBuffer();
      const e = new Error("A part could not be fetched (" + r.status + ").");
      e.final = r.status < 500 && r.status !== 429;
      throw e;
    }).catch(e => {
      if (e.final || tries < 1 || job.cancelled) throw e;
      return new Promise(ok => setTimeout(ok, 1000 * (3 - tries))).then(() => getPart(file, tries - 1));
    });
  }
  function compose() {
    const packs = parts(S.sel), apps = [...S.apps].filter(id => image.apps && image.apps[id] && pkgs[id]).sort();
    const texts = { choices: birdPlans.choiceFile(Object.keys(image.packs), packs, hiddenRows().concat(switchedOff())), tiles: S.tiles.join(" ") + "\n" };
    if (image.languages) texts.language = S.start;
    if (image.apps) texts.list = birdCompose.apps(image, apps);
    if (image.look) texts.look = apps.includes(S.look) ? S.look : "";
    const chosen = packs.concat(apps.map(id => "app:" + id), image.languages ? [...S.langs].map(c => "lang:" + c) : []);
    return birdCompose.compose(image, chosen, texts, file => getPart(file, 2), progress);
  }
  function make() {
    if (!real() || cannot() || job.state === "making") return;
    if (job.url) URL.revokeObjectURL(job.url);
    Object.assign(job, { state: "making", done: 0, total: total().file, of: text(), blob: null, url: "", cancelled: false, saved: false, told: 0 });
    window.addEventListener("beforeunload", keepOpen);
    drawCard(true); drawBar();
    compose().then(blob => {
      if (job.cancelled) throw new Error("cancelled");
      job.blob = blob; job.url = URL.createObjectURL(blob); job.state = "done";
      if (here.name !== "card") toast("Your card file is ready.");
    }).catch(e => {
      window.removeEventListener("beforeunload", keepOpen);
      job.of = "";
      job.state = job.cancelled ? "cancelled" : "failed";
      job.why = /has the wrong size|is damaged/.test(e.message) ? "A part arrived damaged, so the file was not made." : /^A part/.test(e.message) ? e.message : e instanceof TypeError ? "The connection was lost." : e.message.replace(/\.?$/, ".");
    }).then(() => { drawCard(true); drawBar(); });
  }

  // ---------- Links ----------
  function link() {
    const base = location.origin && location.origin !== "null" ? location.origin + location.pathname : location.href.split("#")[0];
    return base + text();
  }
  // Said where it was pressed: the button itself changes for a moment, and nothing lies over the page.
  function said(ok, from) {
    $("link-row").hidden = ok;
    $("share-said").textContent = ok ? "The link to your build is copied." : "This browser didn't allow it. Copy the link yourself.";
    if (!ok) { $("share-link").focus(); $("share-link").select(); return; }
    const was = from.dataset.was = from.dataset.was || from.textContent;
    from.textContent = "Link copied";
    clearTimeout(from.timer);
    from.timer = setTimeout(() => { from.textContent = was; }, 3000);
  }
  function copy(from, what) {
    let p;
    $("share-link").value = what || link();
    try { p = navigator.clipboard.writeText($("share-link").value); } catch (e) { p = Promise.reject(e); }
    p.then(() => said(true, from), () => { $("link-row").hidden = false; $("share-link").focus(); $("share-link").select(); let ok = false; try { ok = document.execCommand("copy"); } catch (e) { /* not allowed */ } said(ok, from); if (ok) from.focus(); });
  }

  // ---------- Which page ----------
  const OLD = { "": "home", top: "home", get: "build", make: "build", summary: "build", themes: "looks", look: "looks", converter: "move", "q-move": "move", folders: "systems", included: "systems", languages: "fine-tune", language: "fine-tune", tiles: "fine-tune", "menu-layout": "fine-tune", "home-screen": "fine-tune", "update-file": "q-update", source: "build", add: "build", share: "build", send: "build", roadmap: "news", making: "news", "good-to-know": "home" };
  // Places on a page.
  const WITHIN = { roadmap: "roadmap", making: "making", share: "share", send: "share", "good-to-know": "good-to-know", language: "tune-language", languages: "tune-language", "update-file": "update-file" };
  const MAKER = ["build", "looks", "parts", "apps", "fine-tune"];
  const TITLE = document.title;
  // The start of a change from a link: what it said, for the notice on the build.
  let arrived = "", goAhead = false;
  function arrive(hash) {
    const r = read(hash), mine = !guest && started && text() || stored("birdos-choices"), toMe = /&to=me\b/.test(hash);
    if (!r) {
      arrived = started ? "That link could not be read. Your build is unchanged." : "";
      if (!started) toast("That link could not be read.");
      return;
    }
    S = r.s;
    const now = text();
    started = true;
    guest = !toMe && mine !== now;
    arrived = r.gone.length ? (r.gone.length === 1 ? "One choice in it isn't" : r.gone.length + " choices in it aren't") + " available here and left out." : toMe ? "Here it is, just as you left it on the other device." : "";
    swap = toMe && mine && mine !== now && /^#p/.test(mine) ? { text: mine, said: "Your build from the other device is here, in place of the one in this browser." } : null;
    stored("birdos-guest", guest ? now : null);
    if (!guest) { stored("birdos-choices", now); stored("birdos-look", null); }
    keep({ c: now });
  }
  function keep(more, url) {
    try { history.replaceState(Object.assign({}, history.state, { guest: guest ? text() : "" }, more), "", url); } catch (e) { /* the frame doesn't allow it */ }
  }
  function where() {
    let id = location.hash.slice(1);
    try { id = decodeURIComponent(id); } catch (e) { /* as it is */ }
    if (/=/.test(id)) {
      // The build's own address holds its choices. Only an address without our mark is a link.
      if (!(history.state && history.state.build && started) && !/^(source|languages|options)=/.test(id)) arrive(location.hash);
      return { name: started ? "build" : "start" };
    }
    const to = Object.hasOwn(WITHIN, id) ? WITHIN[id] : "";
    if (Object.hasOwn(OLD, id)) id = OLD[id];
    if (id === "build" || id === "card") return started ? { name: id, to } : { name: "start" };
    const kind = /^looks-([a-z]+)$/.exec(id), one = /^look-([a-z0-9-]+)$/.exec(id);
    if (id === "looks" || kind || one) {
      if (!lookIds().length) return { name: started ? "build" : "start" };
      return { name: "looks", look: one && pkgs[one[1]] && pkgs[one[1]].menu ? one[1] : "", tag: kind && KINDS.some(k => k[0] === kind[1]) ? kind[1] : "" };
    }
    if (id === "apps" && !appIds().length || id === "fine-tune" && !offer.parts.menu && !tongues().length) return { name: started ? "build" : "start" };
    if (document.querySelector('[data-screen="' + CSS.escape(id) + '"]')) return { name: id, to };
    return { name: /^q-/.test(id) ? "help" : "home" };
  }
  function focusOn(n) { if (!n.matches("a,button,input,select")) n.tabIndex = -1; n.focus({ preventScroll: true }); }
  function title() {
    const t = document.querySelector(".screen.on h1");
    document.title = here.name === "home" || !t ? TITLE : t.textContent + " \u00B7 birdOS";
  }
  let places = {}, entry = 0;
  try { places = JSON.parse(sessionStorage.getItem("birdos-places") || "{}"); history.scrollRestoration = "manual"; } catch (e) { places = {}; }
  entry = Math.max(0, ...Object.keys(places).map(Number));
  function savePlace() {
    const n = history.state && history.state.n;
    if (n) { places[n] = window.scrollY; try { sessionStorage.setItem("birdos-places", JSON.stringify(places)); } catch (e) { /* no storage */ } }
  }
  let placeTimer = 0;
  window.addEventListener("scroll", () => { clearTimeout(placeTimer); placeTimer = setTimeout(savePlace, 120); }, { passive: true });

  // "Build" already is the address when someone without a build pressed it.
  function open(id) {
    if (location.hash === "#" + id) go(false); else location.hash = "#" + id;
  }
  function closeMore() { document.body.classList.remove("menu-open"); $("more-open").setAttribute("aria-expanded", "false"); }
  function go(first) {
    clearTimeout(placeTimer);
    closeMore();
    $("toast").classList.remove("on");
    unshrink(); noDemo();
    here = where();
    const again = history.state && history.state.n;
    if (here.name === "build") setGuided(false);
    peek = "";
    if (here.look && here.look !== S.look) { if (started || S.look) peek = here.look; else { putOn(here.look); keepTry(); } }
    if (here.tag) tag = here.tag;
    if (stage.menu) stage.menu.go("", "");
    render();
    if (here.name === "build") keep({ build: true }, text());
    if (!again) keep({ n: ++entry });
    if (!started && S.look) keep({ look: S.look });
    if (shut) keep({ shut });
    window.scrollTo(0, again ? places[again] || 0 : 0);
    if (here.to && !again) $(here.to).scrollIntoView();
    shrink();
    if (here.name === "build" && !here.to) hatch();
    title();
    if (onArrival) { toast(onArrival, true); onArrival = null; }
    if (!first) { const t = here.to ? $(here.to).querySelector("h2, .btn") || $(here.to) : document.querySelector(".screen.on h1"); if (t) focusOn(t); }
  }
  function render() {
    const maker = MAKER.includes(here.name);
    document.body.dataset.on = here.name;
    all(".screen").forEach(s => s.classList.toggle("on", s.dataset.screen === here.name));
    $("maker").hidden = !maker;
    if (stage.menu) dock();
    if (DRAW[here.name]) DRAW[here.name]();
    if (maker && here.name !== "build") drawInfo(); else $("look-info").replaceChildren();
    const nav = here.name === "looks" ? "looks" : maker || ["start", "card"].includes(here.name) ? "build" : /^q-/.test(here.name) || here.name === "install" ? "help" : here.name === "systems" ? "features" : here.name;
    all("[data-nav]").forEach(a => { if (a.dataset.nav === nav) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); });
    // Without a build the looks are a place to look around. With one they are its first step.
    $("steps").hidden = !maker || !started || guest && here.name === "build";
    if (!$("steps").hidden) {
      const list = steps().concat([["build", "Your build"]]), at = list.findIndex(s => s[0] === here.name);
      redraw($("steps"), h("p", { "aria-hidden": "true" }, h("strong", null, list[at][1]), h("span", null, (at + 1) + " of " + list.length)),
        h("ol", null, list.map((s, i) => h("li", { class: i <= at ? "past" : "" }, h("a", { href: "#" + s[0], "data-k": "step" + s[0], "aria-current": i === at ? "step" : false }, h("span", null, s[1]))))));
    }
    drawBar();
  }
  function drawBar() {
    const bar = $("bar"), n = here.name, list = steps(), at = list.findIndex(s => s[0] === n);
    const pick = n === "looks" && !started;
    bar.hidden = !(n === "build" && !guest || n === "looks" || at >= 0);
    if (bar.hidden) return;
    const go = $("bar-go"), soon = n === "build" && !real();
    $("bar-name").textContent = pick ? S.look ? pkgs[S.look].name + " is on" : "Nothing on yet" : buildName();
    $("bar-size").replaceChildren(...(pick ? [S.look ? "Next, what goes with it" : "Press one to try it"] : describe()));
    $("bar-what").href = pick ? "#start" : "#build";
    // Before the release there is no card to make, so the button does what already works.
    go.hidden = soon; $("bar-share").hidden = !soon;
    if (soon) {
      $("bar-size").textContent = "You can't make the card yet";
    } else if (n === "build") {
      const have = job.state === "done" && job.of === text();
      go.textContent = job.state === "making" ? "Making\u2026 " + Math.floor(job.done / job.total * 100) + "%" : have ? "Your card file" : PHONE ? "Send to my computer" : "Make my card";
      go.href = PHONE && job.state !== "making" && !have ? "#share" : "#card";
    } else {
      const next = guidedHere && list[at + 1];
      go.textContent = pick ? "Pick a build" : next ? narrow.matches ? "Next" : "Next: " + next[1].toLowerCase() : guidedHere ? "See your build" : "Done";
      go.href = "#" + (pick ? "start" : next ? next[0] : "build");
    }
  }
  // On a phone the screen gets small once the list below it is being read. Its place keeps its height, so nothing jumps.
  const narrow = matchMedia("(max-width: 59.99rem)");
  // It does so as soon as it would lie over the text.
  const sides = () => [$("side"), document.querySelector(".feat-side")];
  function unshrink() { sides().forEach(s => { s.classList.remove("small"); s.style.height = ""; }); }
  function shrink() {
    const side = sides()[here.name === "features" ? 1 : 0], on = narrow.matches && (here.name === "features" || MAKER.includes(here.name) && here.name !== "build") && window.scrollY > side.parentNode.offsetTop + 4;
    if (on === side.classList.contains("small")) return;
    if (!on) { unshrink(); return; }
    side.style.height = side.offsetHeight + "px";
    side.classList.add("small");
  }
  window.addEventListener("scroll", shrink, { passive: true });
  narrow.addEventListener("change", () => { unshrink(); shrink(); });
  $("bar-go").addEventListener("click", () => { goAhead = $("bar-go").getAttribute("href") === "#card"; if (!started && here.name !== "looks") changed(); });
  $("bar-share").addEventListener("click", e => shareIt(e.currentTarget));
  $("bar-what").addEventListener("click", () => { if (!started && here.name !== "looks") changed(); });

  // ---------- Start ----------
  function refresh() {
    pkgs = packages();
    const n = lookIds().length;
    all("[data-if]").forEach(e => { e.hidden = !(e.dataset.if === "looks" ? n : appIds().length); });
    all('[data-count="looks"]').forEach(e => { e.textContent = n; });
    all('[data-count="apps"]').forEach(e => { e.textContent = appIds().length; });
    all('[data-count="systems"]').forEach(e => { e.textContent = systems.length; });
    all("[data-soon]").forEach(e => { e.hidden = e.dataset.soon === "converter" ? !!CONVERTER_URL : real(); });
    all('[data-count="tried"]').forEach(e => { e.textContent = systems.filter(o => !experimental(o.id)).length; });
    all("[data-out]").forEach(e => { e.hidden = !real(); });
    if (real()) $("soon-bar").hidden = true;
    if (real()) all("[data-release]").forEach(a => { a.href = REPO + "/releases/tag/" + encodeURIComponent(offer.download.release); });
    drawPresets();
  }
  $("more-open").addEventListener("click", () => { const on = document.body.classList.toggle("menu-open"); $("more-open").setAttribute("aria-expanded", String(on)); });
  document.addEventListener("click", e => { if (!e.target.closest("#nav")) closeMore(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && document.body.classList.contains("menu-open")) { closeMore(); $("more-open").focus(); } });
  $("card-size").addEventListener("change", drawRoom);
  $("start-in").addEventListener("change", () => { S.start = $("start-in").value; changed(); demo("", ""); });
  $("tiles-reset").addEventListener("click", () => { S.tiles = catalog.menu.tiles.slice(); changed("The usual order is back."); demo("", ""); focusOn(document.querySelector(".screen.on h1")); });
  $("look-find").addEventListener("input", () => { tag = ""; drawLooks(); });
  $("dice").addEventListener("click", () => {
    const all = !tag && !$("look-find").value.trim(), ids = (all ? lookIds() : [...document.querySelectorAll("#look-out [data-look]")].map(b => b.dataset.look)).filter(id => id && id !== showing());
    if (!ids.length) return;
    const id = ids[Math.floor(Math.random() * ids.length)];
    wear(id);
    if (innerWidth >= 960) { const b = document.querySelector('[data-look="' + id + '"]'); if (b) b.scrollIntoView({ block: "center", behavior: STILL ? "auto" : "smooth" }); }
  });
  $("look-all").addEventListener("click", () => {
    const from = $("look-out").querySelectorAll(".lk-on").length;
    allLooks = true; drawLooks();
    const b = $("look-out").querySelectorAll(".lk-on")[from]; if (b) b.focus({ preventScroll: true });
  });
  $("sys-find").addEventListener("input", drawSystems);
  $("share-link").addEventListener("focus", () => $("share-link").select());
  $("build-name").addEventListener("input", () => { S.name = cleanName($("build-name").value); changed(); });
  all(".see").forEach(b => b.addEventListener("click", () => {
    const at = b.dataset.see.split(" ");
    stage.menu.go(at[0], at[1]);
    stage.says.textContent = stage.menu.says();
    all(".see").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
    hop();
  }));
  all("[data-converter]").forEach(b => { b.hidden = !CONVERTER_URL; b.addEventListener("click", () => window.open(CONVERTER_URL, "_blank", "noopener")); });
  $("film").classList.toggle("standin", !FILM_URL);
  $("film").replaceChildren(FILM_URL ? h("a", { href: FILM_URL, target: "_blank", rel: "noopener" }, "Watch them side by side") : h("div", null, h("strong", null, "The film is still to come"), h("p", null, "We will film birdOS next to other systems on the same handheld: starting, opening a game and going back.")));
  let shut = $("soon-bar").hidden;
  $("soon-close").addEventListener("click", () => {
    $("soon-bar").hidden = shut = true;
    stored("birdos-soon", "closed");
    keep({ shut });
    focusOn(document.querySelector(".screen.on h1") || $("content"));
  });
  $("skip").addEventListener("click", e => { e.preventDefault(); focusOn(document.querySelector(".screen.on h1") || $("content")); });
  // Pressing the link of the page that already shows goes to its top.
  document.addEventListener("click", e => {
    const a = e.target.closest && e.target.closest('a[href^="#"]');
    if (!a) return;
    const at = a.getAttribute("href");
    if (at === "#build" && here.name === "build" || at === location.hash) { e.preventDefault(); closeMore(); if (here.to) $(here.to).scrollIntoView(); else window.scrollTo(0, 0); }
  });
  all("[data-discord]").forEach(a => { a.href = DISCORD_URL; });
  all('a[href^="http"], a[href="credits.txt"]').forEach(a => { a.target = "_blank"; a.rel = "noopener"; });
  all("[data-form]").forEach(a => {
    const set = () => {
      const q = new URLSearchParams({ template: a.dataset.form });
      if (started) q.set("config", link());
      if (offer && real()) q.set("release", offer.version);
      a.href = REPO + "/issues/new?" + q;
    };
    ["pointerdown", "focus", "click"].forEach(ev => a.addEventListener(ev, set));
  });

  const getJSON = u => fetch(u).then(r => { if (!r.ok) throw new Error(); return r.json(); });
  const pictures = Promise.all([getJSON("menu-data.json"), picture("backdrop.png"), picture("menu.png")]);
  pictures.catch(() => {});
  getJSON("catalog.json").then(c => {
    if (c.schema !== 1 || !c.offer) throw new Error();
    // The old page could also save loose packs. A card is always one file here.
    c.offer.parts = Object.assign({}, c.offer.parts, { zip: false });
    offer = c.offer;
    systems = c.options.filter(o => o.folder && !offer.hidden.includes(o.id) && ["supported", "untested"].includes(o.status));
    catalog = birdPlans.offered(c);
    catalog.options.forEach(o => { byId[o.id] = o; });
    Object.keys(UNDER).forEach(id => { const o = byId[id]; if (o && byId[UNDER[id]] && !o.requires.includes(UNDER[id])) o.requires = o.requires.concat(UNDER[id]); });
    return Promise.all([real() ? getImage() : null, getJSON("apps.json").then(m => { meta = m; }, () => {}), pictures]);
  }).then(got => {
    const [data, backdrop, shot] = got[2];
    stage.data = data; stage.art = { backdrop, shot };
    refresh();
    const seen = stored("birdos-guest") || history.state && history.state.guest, mine = seen || stored("birdos-choices") || history.state && history.state.c;
    const r = mine && /^#p/.test(mine) && read(mine);
    S = r ? r.s : fresh(preset(BEST) ? BEST : catalog.presets[0].id);
    started = !!r;
    guest = !!r && !!seen;
    const tried = stored("birdos-look") || history.state && history.state.look;
    if (!r && isLook(tried)) putOn(tried);
    buildStage(stage.data, stage.art);
    window.addEventListener("hashchange", () => go(false));
    go(true);
    document.body.classList.add("ready");
  }).catch(e => {
    document.body.classList.add("ready");
    all("[data-presets]").forEach(b => b.replaceChildren(h("p", { class: "warn" }, "The list of choices didn't load. "), h("button", { type: "button", class: "btn quiet", onclick: () => location.reload() }, "Try again")));
    if (window.console) console.error(e);
  });
})();
