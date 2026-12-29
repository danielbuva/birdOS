// The page. One long page to scroll (#flow), and short texts one tap away (#read). The address after # says which.
// build.js holds the choices, screen.js the handheld's screen.
(function () {
  "use strict";
  const REPO = "https://github.com/danielbuva/birdOS";
  // The one place with the invite: every link marked data-discord gets it from here.
  const DISCORD_URL = "https://discord.gg/79M2zuKVJ";
  // Where the converter is published. Until then the page says it is not out.
  const CONVERTER_URL = "";
  // The side-by-side film, once it is published.
  const FILM_URL = "";
  const $ = id => document.getElementById(id);
  const all = (q, root) => Array.from((root || document).querySelectorAll(q));
  const STILL = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const PHONE = matchMedia("(pointer: coarse) and (max-width: 60rem)").matches;
  const { stored, keep } = birdBuild;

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
  // Draws a box again without losing the focus in it.
  function redraw(box, ...kids) {
    const at = box.contains(document.activeElement) && document.activeElement.dataset.k;
    const now = kids.flat().filter(Boolean);
    if (now.length !== box.childNodes.length || now.some((n, i) => n !== box.childNodes[i])) box.replaceChildren(...now);
    const again = at && box.querySelector('[data-k="' + CSS.escape(at) + '"]');
    if (again) again.focus({ preventScroll: true });
  }
  const words = list => list.length < 2 ? list.join("") : list.slice(0, -1).join(", ") + " and " + list[list.length - 1];
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
  const plural = (n, one) => n + " " + one + (n === 1 ? "" : "s");
  const size = b => b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : b >= 1e6 ? Math.round(b / 1e6) + " MB" : Math.max(1, Math.round(b / 1e3)) + " KB";
  const ext = { target: "_blank", rel: "noopener" };

  let B, screen, menu, art;

  // ---------- The colour of the page ----------
  // It comes from the picture on the handheld: its strongest hue, and how strong that is.
  function paint(pic) {
    const c = h("canvas", { width: 36, height: 24 }), x = c.getContext("2d", { willReadFrequently: true });
    x.drawImage(pic, 0, 0, 36, 24);
    const px = x.getImageData(0, 0, 36, 24).data, bins = Array.from({ length: 18 }, () => [0, 0, 0]);
    let sum = 0;
    for (let i = 0; i < px.length; i += 4) {
      const [r, g, b] = [px[i], px[i + 1], px[i + 2]].map(v => (v / 255) ** 2.2);
      const l = Math.cbrt(.4122 * r + .5363 * g + .0515 * b), m = Math.cbrt(.2119 * r + .6807 * g + .1074 * b), s = Math.cbrt(.0883 * r + .2817 * g + .63 * b);
      const A = 1.978 * l - 2.4286 * m + .4506 * s, V = .0259 * l + .7828 * m - .8087 * s, much = Math.hypot(A, V);
      if (much < .03) continue;
      const bin = bins[Math.floor(((Math.atan2(V, A) / Math.PI * 180 + 360) % 360) / 20)];
      bin[0] += much; bin[1] += A; bin[2] += V; sum += much;
    }
    const top = bins.reduce((a, b) => b[0] > a[0] ? b : a), root = document.documentElement;
    let hue = (Math.atan2(top[2], top[1]) / Math.PI * 180 + 360) % 360;
    // The short way round.
    const was = parseFloat(root.style.getPropertyValue("--h")) || 265;
    while (hue - was > 180) hue -= 360;
    while (was - hue > 180) hue += 360;
    root.style.setProperty("--h", hue.toFixed(1));
    root.style.setProperty("--c", Math.min(1, .15 + sum / 864 * 14).toFixed(2));
    return hue;
  }
  const pictures = {};
  function picture(src) {
    // Fetched rather than linked, so that a picture can be made from it in a closed frame too.
    return pictures[src] = pictures[src] || fetch(src).then(r => { if (!r.ok) throw new Error(); return r.blob(); }).then(b => createImageBitmap(b)).catch(() => birdMenu.load(src));
  }
  const pictureOf = id => id && B.look(id).picture ? picture(B.look(id).picture) : Promise.resolve(menu.canvas);
  let painted = 0;
  function repaint() {
    const turn = ++painted, id = B.S.look;
    pictureOf(id).then(p => { if (turn === painted) paint(id ? p : art.backdrop); }).catch(() => {});
  }

  // ---------- The handheld ----------
  let said = "", mode = "menu";
  function drawSays() {
    const id = screen.look(), l = id && B.look(id), text = $("says-text"), note = $("says-note");
    $("console").dataset.mode = mode;
    if (!id) {
      text.replaceChildren(said);
      note.replaceChildren();
      return;
    }
    // One line. What a press did takes its place for as long as it holds.
    const line = mode === "clip" ? "This is a recording. " + (STILL ? "Press A to play it." : "Press A to pause it.") : said || l.about.replace(/\.+$/, "") + ".";
    text.replaceChildren(h("b", null, B.pkgs[id].name), h("span", null, line));
    note.replaceChildren(...[l.art && credit(l), birdLooks.has(id) && h("a", { href: "#license-" + id }, "About this theme")].filter(Boolean));
  }
  const credit = l => h("span", null, "Art: ", h("a", Object.assign({ href: l.art_url }, ext), l.art), ".");
  function press(key, down) {
    const had = said && down;
    if (down) said = "";
    const did = screen.press(key, down);
    if (!down) return did;
    if (mode === "menu") { drawSays(); $("says-sr").textContent = menu.says(); }
    else if (mode === "live") { if (had && !said) drawSays(); }
    // A recording takes no other button. The line that says so moves a little.
    else if (mode === "clip" && key !== "a") { const n = $("says-text"); n.classList.remove("nudge"); void n.offsetWidth; n.classList.add("nudge"); }
    return did;
  }
  // Safari can start a selection beside what can't be selected. None starts while the handheld is held.
  function keepUnselected(parts) {
    let held = false;
    parts.forEach(p => {
      p.addEventListener("pointerdown", () => { held = true; });
      p.addEventListener("contextmenu", e => { if (!e.target.closest("a")) e.preventDefault(); });
    });
    ["pointerup", "pointercancel"].forEach(n => window.addEventListener(n, () => { held = false; }, true));
    document.addEventListener("selectstart", e => { if (held) e.preventDefault(); });
  }
  function wireConsole() {
    const KEYS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right", Enter: "a", " ": "a", Backspace: "b", Escape: "b", x: "x", y: "y", l: "l1", r: "r1", L: "l2", R: "r2", m: "menu", s: "start", e: "select" };
    const box = $("screen");
    ["keydown", "keyup"].forEach(ev => box.addEventListener(ev, e => {
      const key = KEYS[e.key], down = ev === "keydown";
      if (!key || e.altKey || e.ctrlKey || e.metaKey || down && e.repeat && (key === "a" || key === "b")) return;
      const b = document.querySelector('[data-key="' + key + '"]');
      if (b) b.classList.toggle("down", down);
      press(key, down);
      e.preventDefault();
    }));
    box.addEventListener("click", e => {
      const r = box.getBoundingClientRect();
      if (said) { said = ""; drawSays(); }
      screen.tap((e.clientX - r.left) * 720 / r.width, (e.clientY - r.top) * 480 / r.height);
      if (mode === "menu") { drawSays(); $("says-sr").textContent = menu.says(); }
    });
    keepUnselected([$("lid"), $("base"), $("says")]);
    const arrows = name => mode === "menu" && /^(up|down|left|right)$/.test(name);
    all("#base .dpad, #base .faces").forEach(c => birdPad(c, press, arrows));
    // From the keyboard or a screen reader there is only a click.
    all("[data-key]").forEach(b => b.addEventListener("click", e => { if (e.detail === 0) { press(b.dataset.key, true); press(b.dataset.key, false); } }));
    // The small buttons along the top. The page can still be scrolled from them.
    all("#base .more-keys [data-key]").forEach(b => {
      // "down": told the screen. "wait": a finger is there, and may still turn out to be scrolling the page.
      let timer = 0, state = "", from = 0;
      const name = b.dataset.key;
      const down = () => {
        clearTimeout(timer);
        state = "down";
        press(name, true);
      };
      const up = () => { clearTimeout(timer); b.classList.remove("down"); if (state === "down") { state = ""; press(name, false); } state = ""; };
      b.addEventListener("pointerdown", e => {
        if (e.button) return;
        up();
        b.classList.add("down");
        try { b.setPointerCapture(e.pointerId); } catch (x) { /* it left already */ }
        // The page never scrolls from the D-pad or a face button (site.css), so those answer at once.
        if (e.pointerType !== "touch" || b.closest(".dpad, .faces")) { down(); return; }
        state = "wait"; from = e.clientY;
        timer = setTimeout(down, 90);
      });
      b.addEventListener("pointermove", e => { if (state === "wait" && Math.abs(e.clientY - from) > 6) up(); });
      b.addEventListener("pointerup", () => {
        if (state !== "wait") { up(); return; }
        // Shorter than the wait: a tap. The look gets a moment to see it.
        down();
        clearTimeout(timer);
        timer = setTimeout(up, 60);
      });
      b.addEventListener("pointercancel", up);
    });
  }

  // ---------- Looks ----------
  const FIRST = ["weaver", "gannet", "tumbler", "finch", "courser", "nuthatch", "nightingale", "condor", "roadrunner", "kingfisher", "goshawk", "bowerbird", "magpie", "birdcube", "jay", "waxwing", "shrike", "cockatoo", "wheelbird"];
  const TAGS = [["games", "Games first"], ["dark", "Dark"], ["light", "Light"], ["calm", "Calm"], ["old", "Retro"], ["big", "Big"], ["kids", "For children"]];
  const KINDS = { places: "Places and nature", tiles: "Tiles and grids", cards: "Cards and covers", tech: "Old tech", lists: "Clear lists", friends: "Characters" };
  // How a theme organizes the menu. Picked first, then a theme of that layout. "Special" is a world of its own.
  const LAYOUTS = [["shelf", "Shelf"], ["row", "Row"], ["carousel", "Carousel"], ["wall", "Console wall"], ["tabs", "Console tabs"], ["pages", "Console pages"], ["tiles", "Tiles"], ["sections", "Section tabs"], ["cards", "Big cards"], ["list", "List and picture"], ["cross", "Cross"], ["strip", "Strip"], ["wheel", "Click wheel"], ["special", "Special"]];
  const STEP = 12;
  let few = 7, tag = "", allTag = "", layout = "", allLayout = "";
  const layoutName = id => (LAYOUTS.find(l => l[0] === B.look(id).layout) || ["", ""])[1];
  const hasTag = (id, t) => KINDS[t] ? B.look(id).kind === t : t === "kids" ? parseInt(B.look(id).ages, 10) < 13 : (B.look(id).tags || []).includes(t);
  const front = id => (FIRST.indexOf(id) + 1 || 99);
  const sorted = () => B.looks().sort((a, b) => front(a) - front(b) || B.pkgs[a].name.localeCompare(B.pkgs[b].name));
  function lookWords(id) {
    const l = B.look(id);
    return [B.pkgs[id].name, id, l.about, l.like, KINDS[l.kind], layoutName(id), l.words, TAGS.filter(t => hasTag(id, t[0])).map(t => t[1]).join(" "), l.moves ? "moving" : "still"].join(" ").toLowerCase();
  }
  // A tile is made once, so its picture doesn't blink when a choice changes.
  const tiles = {};
  function kept(k, on, make) { const t = tiles[k] = tiles[k] || make(); t.setAttribute("aria-pressed", String(on)); return t; }
  // Picked with a mouse, a look has the keyboard at once.
  function wear(id, e) {
    if (e && e.detail && matchMedia("(hover: hover)").matches) $("screen").focus({ preventScroll: true });
    if (!B.wear(id)) { said = "There\u2019s no room for this theme with so many apps. Remove an app first."; drawSays(); }
  }
  const found = (q, t, l) => sorted().filter(id => (!t || hasTag(id, t)) && (!l || B.look(id).layout === l) && q.split(/\s+/).every(w => lookWords(id).includes(w)));
  const chips = (box, t, pick) => redraw(box, TAGS.concat(KINDS[t] ? [[t, KINDS[t]]] : []).map(c => h("button", { type: "button", class: "chip", "data-k": "t-" + c[0], "aria-pressed": String(t === c[0]), onclick: () => pick(t === c[0] ? "" : c[0]) }, c[1])));
  const layouts = (box, l, pick) => redraw(box, [["", "Every layout"]].concat(LAYOUTS.filter(c => B.looks().some(id => B.look(id).layout === c[0]))).map(c => h("button", { type: "button", class: "chip", "data-k": "y-" + (c[0] || "all"), "aria-pressed": String(l === c[0]), onclick: () => pick(c[0]) }, c[1])));
  const noThemes = () => h("p", null, "No themes match your search. ", h("a", Object.assign({ href: DISCORD_URL }, ext), "Request one"));
  // On a phone the handheld fills the first screen, so the search goes right under its picture. While a search or
  // a tag is on, its buttons make way and the themes found come next.
  const NARROW = matchMedia("not all and (min-width: 56rem)");
  function placeFind() {
    const find = $("find"), under = NARROW.matches && step === "look" && $("console").closest("#make");
    if (under ? $("lid").nextElementSibling === find : find.parentNode === $("looks")) return;
    if (under) $("lid").after(find); else $("looks").prepend(find);
  }
  function drawLooks() {
    const q = $("look-find").value.trim().toLowerCase();
    $("make").classList.toggle("filtering", !!(q || tag || layout));
    const list = found(q, tag, layout);
    const asked = q || tag || layout, on = B.S.look, shown = list.slice(0, asked ? undefined : few);
    // The one that is on is always among them.
    if (on && !asked && !shown.includes(on) && B.isLook(on)) shown.splice(-1, 1, on);
    const tile = (id, name, src) => kept("l-" + id, on === id, () => h("button", { type: "button", class: "tile", "data-k": "l-" + id, onclick: e => wear(id, e) },
      h("img", { src, alt: "", width: 360, height: 240, loading: "lazy" }), h("span", null, name), id && B.look(id).art && h("small", null, "Art: " + B.look(id).art)));
    redraw($("look-tiles"), !asked && tile("", "Original", "menu.png"), shown.map(id => tile(id, B.pkgs[id].name, B.look(id).picture)),
      !list.length && noThemes());
    $("look-more").hidden = asked || few >= list.length;
    layouts($("look-layouts"), layout, l => { layout = l; drawLooks(); });
    chips($("look-tags"), tag, t => { tag = t; drawLooks(); });
  }
  function moreLooks() {
    const from = $("look-tiles").children.length;
    few += STEP;
    drawLooks();
    const next = $("look-tiles").children[from];
    if (next) next.focus({ preventScroll: true });
  }

  // ---------- The themes page ----------
  // Every theme, to look at. "" is the menu birdOS starts with.
  const allTiles = {};
  const themeName = id => id ? B.pkgs[id].name : "Original";
  function drawThemes() {
    const q = $("all-find").value.trim().toLowerCase(), list = found(q, allTag, allLayout);
    if (!q && !allTag && !allLayout) list.unshift("");
    const tile = id => allTiles[id] = allTiles[id] || h("a", { class: "tile", href: "#theme-" + (id || "original"), "data-k": "a-" + id },
      h("img", { src: id ? B.look(id).picture : "menu.png", alt: "", width: 360, height: 240, loading: "lazy" }), h("span", null, themeName(id)),
      h("small", null, id ? B.look(id).about : "The menu birdOS starts with"));
    redraw($("all-tiles"), list.map(tile), !list.length && noThemes());
    $("all-count").textContent = plural(list.length, "theme");
    layouts($("all-layouts"), allLayout, l => { allLayout = l; drawThemes(); });
    chips($("all-tags"), allTag, t => { allTag = t; drawThemes(); });
  }
  let one_ = "";
  function drawTheme() {
    const id = one_, l = id ? B.look(id) : {}, pic = id ? l.picture : "menu.png", name = themeName(id);
    $("one-name").textContent = name;
    const film = l.clip && h("video", { class: "shot", src: l.clip, poster: pic, muted: true, loop: true, playsinline: true, autoplay: !STILL, controls: STILL, width: 720, height: 480, "aria-label": name + " in motion" });
    const link = location.href.split("#")[0] + "#theme-" + (id || "original");
    const copy = h("button", { type: "button", class: "btn quiet", onclick: () => {
      const no = () => copy.replaceWith(h("input", { type: "text", readonly: true, value: link, "aria-label": "Link to this theme", onfocus: e => e.target.select() }));
      if (!navigator.clipboard) return no();
      navigator.clipboard.writeText(link).then(() => { copy.textContent = "Link copied"; }, no);
    } }, "Copy link");
    $("one-in").replaceChildren(...[film || h("img", { class: "shot", src: pic, alt: name, width: 720, height: 480 }),
      h("p", null, id ? l.about : "The menu birdOS starts with"),
      l.art && h("p", { class: "fine" }, "Art: ", l.art_url ? h("a", Object.assign({ href: l.art_url }, ext), l.art) : l.art),
      h("p", { class: "acts" }, h("button", { type: "button", class: "btn", id: "one-use", onclick: () => { wear(id); location.hash = "make-look"; } }, "Use this theme"), copy)].filter(Boolean));
    // A video made by a script has to be told it is silent before it may start by itself.
    if (film) { film.muted = true; if (!STILL) film.play().catch(() => { film.controls = true; }); }
  }

  // ---------- What it plays ----------
  const LINES = { "ultra-minimal": "Classic consoles, music and video", standard: "Adds PSP, DS, arcade, ports and books", full: "Adds point-and-click adventure games", custom: "Choose every option" };
  const DESC = { books: "Read EPUB, PDF and comics", arcade: "Neo Geo, CPS, MAME and more", psp: "Uses the PPSSPP emulator", nds: "For your own copy of DraStic, which isn\u2019t included", "nds-dsperate": "Open-source DS emulator", portmaster: "PC games adapted for handhelds. Needs Wi-Fi", "port-compat": "Needed by some ports, such as Shovel Knight, Super Meat Boy and Iconoclasts", scummvm: "Point-and-click adventure games",
    "scummvm-cjk": "Fonts for ScummVM games in these languages", "scummvm-ultima": "Data for five of the Ultima games" };
  const NAMES = { books: "Books", nds: "DS with your own DraStic", "nds-dsperate": "DS with DSperate", portmaster: "Ports", "scummvm-cjk": "Japanese, Chinese, Korean", "scummvm-ultima": "Ultima" };
  let counted = 0, countTimer = 0, moreOpen = false;
  // The best known ones stay in sight, under their short names.
  const FRONT = { "core-gambatte": "Game Boy", "core-mgba": "Game Boy Advance", "core-nestopia": "NES", "core-snes9x": "SNES",
    "core-genesis-plus-gx": "Mega Drive", "core-mupen64plus-next": "Nintendo 64", "core-pcsx-rearmed": "PlayStation", "core-flycast2021": "Dreamcast" };
  function count(to) {
    clearTimeout(countTimer);
    if (!counted || STILL) counted = to; else if (counted !== to) { counted += Math.sign(to - counted); countTimer = setTimeout(() => count(to), 45); }
    $("count").textContent = counted;
  }
  const toggle = (k, name, desc, on, run, under) => h("label", { class: "switch" + (under ? " under" : "") }, h("span", null, h("b", null, name), h("small", null, desc)), h("input", { type: "checkbox", role: "switch", "data-k": k, checked: on, onchange: e => run(e.target.checked) }));
  function drawStart() {
    const now = B.chosen(), ids = B.catalog.presets.map(p => p.id).concat("custom");
    redraw($("choices"), ids.map(id => h("button", { type: "button", class: "choice", "data-k": "p-" + id, "aria-pressed": String(now === id), onclick: () => B.choose(id) },
      h("b", null, id === "custom" ? "Custom" : B.presetName(id)), h("span", null, LINES[id] || ""))));
    $("skipline").hidden = step !== "start" || now === "custom";
  }
  function drawPlays() {
    count(B.mySystems().length);
    const one = o => toggle("x-" + o.id, NAMES[o.id] || o.name, DESC[o.id] || o.desc || "", B.S.sel.has(o.id), on => B.part(o.id, on), B.UNDER[o.id]);
    const how = o => o.id === "nds" && h("p", { class: "fine how" }, h("a", { href: "#q-drastic" }, "How to add DraStic"));
    redraw($("extras"), B.catalog.options.filter(o => !B.UNDER[o.id] || B.S.sel.has(B.UNDER[o.id]) || B.S.sel.has(o.id)).flatMap(o => [one(o), how(o)]));
    // The small emulators are on every card: ticked, with nothing to press. "included" is for who can't see the tick.
    const all = B.catalog.emulators || [], mark = name => h("li", null, name, h("span", { class: "sr" }, ", included"));
    const marks = names => h("ul", { class: "included", "aria-label": "Included" }, names.map(mark));
    const front = Object.keys(FRONT).filter(id => all.some(e => e.id === id)).map(id => FRONT[id]);
    const rest = all.filter(e => !FRONT[e.id]).map(e => e.name).sort((a, b) => a.localeCompare(b));
    redraw($("always"), all.length && h("div", { id: "included" }, marks(front),
      h("details", { class: "included-more", open: moreOpen, ontoggle: e => { moreOpen = e.target.open; } },
        h("summary", { "data-k": "more-included" }, h("span", null, "Show " + rest.length + " more"), h("span", null, "Show fewer")),
        marks(rest))));
  }

  // ---------- Apps and preferences ----------
  const GROUPS = [["play", "Games"], ["listen", "Music"], ["watch", "Video"], ["read", "Reading"], ["create", "Creative"], ["tools", "Tools"], ["manage", "Saves, files and settings"]];
  function drawApps() {
    const S = B.S, ids = B.apps();
    const set = (id, on) => { const ok = B.app(id, on); $("app-warn").textContent = ok ? "" : "You\u2019ve reached the limit for apps. Remove one first."; if (!ok) drawApps(); };
    const tile = id => {
      const p = B.pkgs[id], wifi = p.needs.includes("wifi");
      return kept("a-" + id, S.apps.has(id), () => h("button", { type: "button", class: "tile", "data-k": "a-" + id, onclick: () => set(id, !B.S.apps.has(id)) },
        p.picture ? h("img", { src: p.picture, alt: "", width: 720, height: 480, loading: "lazy" }) : h("i", { class: "blank", "aria-hidden": "true" }, p.name),
        h("span", null, p.name), h("small", null, p.about + (wifi && !/Wi-Fi/.test(p.about) ? ". Needs Wi-Fi" : ""))));
    };
    const known = GROUPS.map(g => g[0]);
    redraw($("app-groups"), GROUPS.map(([root, title]) => {
      const mine = ids.filter(id => (known.includes(B.pkgs[id].roots[0]) ? B.pkgs[id].roots[0] : "tools") === root).sort((a, b) => B.pkgs[a].name.localeCompare(B.pkgs[b].name));
      if (!mine.length) return null;
      const t = groups[root] = groups[root] || h("section", null, h("h2", null, title), h("div", { class: "tiles" }));
      redraw(t.lastChild, mine.map(tile));
      return t;
    }));
  }
  const groups = {};
  function drawPrefs() {
    const S = B.S, mine = B.myApps();
    const roots = new Set(mine.flatMap(id => B.pkgs[id].roots)), root = id => B.catalog.menu.roots.find(r => r.id === id).name;
    $("home-screen").hidden = !B.offer.parts.menu;
    $("tiles-reset").hidden = B.usual();
    // Games first or systems first has its own Home, so the tiles are only for Everything.
    $("own-home").hidden = !!S.home;
    redraw($("homes"), [""].concat(B.catalog.menu.homes).map(id => h("button", { type: "button", class: "choice", "data-k": "h-" + (id || "all"), "aria-pressed": String(S.home === id), onclick: () => { S.home = id; B.changed(); } }, h("b", null, HOMES[id][0]), h("span", null, HOMES[id][1]))));
    // Every place there is. The first ones are on the home screen, the rest are not.
    const must = B.catalog.menu.fixed;
    const many = S.tiles.length, all = S.tiles.concat(B.catalog.menu.roots.map(r => r.id).filter(id => !S.tiles.includes(id)));
    redraw($("tiles"), all.map((id, i) => h("li", { class: i < many ? "" : "off" },
      h("span", { class: "grip", "aria-hidden": "true", onpointerdown: e => drag(e, all, i) }),
      h("span", { class: "what" }, h("b", null, root(id)), h("small", null, i >= many ? "Not shown" : ["create", "tools"].includes(id) && !roots.has(id) ? "Empty" : "")),
      h("button", { type: "button", "data-k": "u-" + id, "aria-label": root(id) + " up", disabled: !i || i > many, onclick: () => place(all, i, i - 1) }, "\u2191"),
      h("button", { type: "button", "data-k": "d-" + id, "aria-label": root(id) + " down", disabled: i >= many || i === many - 1 && (all.length === many || must.includes(id)), onclick: () => place(all, i, i + 1) }, "\u2193"),
      h("button", { type: "button", "data-k": "t-" + id, "aria-label": (i < many ? "Take " + root(id) + " off Home" : "Add " + root(id) + " to Home"), disabled: i < many ? must.includes(id) || many <= 2 : many >= 18, onclick: () => shown(id, i >= many) }, i < many ? "\u2212" : "+"))));
    $("pads").hidden = !B.offer.parts.menu;
    const at = B.catalog.menu.controllers.find(c => c.id === S.buttons);
    const choice = (key, on, name, picture, act) => h("button", { type: "button", class: "choice", "data-k": key, "aria-pressed": String(on), onclick: () => { act(); B.changed(); } }, picture, h("b", null, name));
    redraw($("controllers"), B.catalog.menu.controllers.map(c => choice("c-" + c.id, c === at, PADS[c.id].name, pad(c.id, c.styles[0]), () => { if (c !== at) { S.buttons = c.id; S.letters = c.styles[0]; } })));
    redraw($("button-styles"), at.styles.map(id => choice("y-" + id, S.letters === id, STYLES[id], pad(at.id, id), () => { S.letters = id; })));
    $("yes-back").textContent = "Press the " + PADS[at.id].open + " button to open and the " + PADS[at.id].back + " button to go back.";
    // The SD card's speed, for a build whose card list offers both.
    $("sd-speed").hidden = !(B.image && B.image.fast);
    redraw($("speeds"), Object.keys(SPEEDS).map(id => h("button", { type: "button", class: "choice", "data-k": "sd-" + (id || "standard"), "aria-pressed": String(S.speed === id), onclick: () => { S.speed = id; B.changed(); } },
      h("b", null, SPEEDS[id][0]), id ? FAST.map(([title, lines]) => h("span", { class: "points" }, h("strong", null, title), lines.map(line => h("span", null, line))))
        : h("small", null, SPEEDS[id][1]))));
    const can = B.tongues();
    $("language").hidden = !can.length;
    redraw($("tongues"), [""].concat(can).map(c => h("button", { type: "button", class: "choice", "data-k": "s-" + c, lang: c || "en", "aria-pressed": String(S.start === c), onclick: () => B.speak(c) }, h("b", null, B.tongue(c)))));
  }
  // The four face buttons as they sit on the handheld: top, right, bottom, left. Each is its letter and its color.
  const RED = "#d63639", BLUE = "#2e5bcc", GREEN = "#47bd69", YELLOW = "#ffd43d", GREY = "#b0b2bd", PINK = "#ea80bc";
  const PADS = {
    nintendo: { name: "Nintendo", open: "right", back: "bottom", letters: ["X", "A", "B", "Y"], colors: [BLUE, RED, YELLOW, GREEN] },
    xbox: { name: "Xbox", open: "bottom", back: "right", letters: ["Y", "B", "A", "X"], colors: [YELLOW, RED, GREEN, BLUE] },
    playstation: { name: "PlayStation", open: "bottom", back: "right", letters: ["\u25b3", "\u25cb", "\u2715", "\u25a1"], colors: [GREEN, RED, BLUE, PINK] },
    dreamcast: { name: "Dreamcast", open: "bottom", back: "right", letters: ["Y", "B", "A", "X"], colors: [GREEN, BLUE, RED, YELLOW] },
    gamecube: { name: "GameCube", open: "bottom", back: "left", letters: ["Y", "X", "A", "B"], colors: [GREY, GREY, GREEN, RED] },
    neogeo: { name: "Neo Geo", open: "bottom", back: "right", letters: ["D", "B", "A", "C"], colors: [BLUE, YELLOW, RED, GREEN] }
  };
  const HOMES = { "": ["Everything", "A tile for each section of the menu"], games: ["Games", "Recent and favorite games first"], systems: ["Systems", "A tile for each system with games"] };
  const SPEEDS = { "": ["Standard (3.3 V)", "Safe stock speed every OS uses"], fast: ["Fast (1.8 V), experimental"] };
  // Both sides of the fast speed, on the choice itself, in the owner's words (December 29). The times are
  // build 44's; the starts are those of the development handhelds up to then.
  const FAST = [["Benefits", ["3x read speeds, 24 MB/s \u2192 74 MB/s", "Faster loading times",
      "Apps ready sooner after a restart (30\u2013\u206040\u00a0ms)", "Menu opens ~5 ms sooner"]],
    ["Risks", ["Anbernic turns this mode off on this handheld, and we don\u2019t know why.",
      "1 out of 290+ starts had a read failure. We are still looking for the cause.",
      "It could damage the card or the handheld, because parts of the board may still use 3.3 V while the card runs at 1.8 V.",
      "Tested on 3 handhelds, with 290+ starts over 2 days."]]];
  const FAST_WARNING = "Fast (1.8 V) is experimental. It could damage the card or the handheld.";
  // Chosen, and offered by the build the card is made from.
  const fast = () => !!(B.image && B.image.fast) && B.S.speed === "fast";
  const STYLES = { plain: "Plain", colour: "Color", purple: "Purple", "no-letters": "No letters" };
  function pad(id, style) {
    const p = PADS[id], purple = ["#b3a5da", "#6046a1", "#6046a1", "#b3a5da"];
    const colors = style === "plain" ? null : style === "purple" ? purple : p.colors;
    return h("span", { class: "pad", "aria-hidden": "true" }, p.letters.map((l, i) => {
      const dot = h("i", null, style === "no-letters" ? "" : l);
      if (colors) { dot.style.background = colors[i]; dot.style.color = [YELLOW, GREEN, GREY, PINK, "#b3a5da"].includes(colors[i]) ? "#16181d" : "#fff"; }
      return dot;
    }));
  }
  // A new tile goes just before Settings, as on the handheld.
  function shown(id, on) {
    const tiles = B.S.tiles.filter(t => t !== id), at = tiles.indexOf("manage");
    if (on) tiles.splice(at < 0 ? tiles.length : at, 0, id);
    B.S.tiles = tiles;
    B.changed();
  }
  // What has to stay on the home screen takes its last place rather than fall off.
  function place(all, from, to) {
    const now = all.slice(), many = B.S.tiles.length, must = B.catalog.menu.fixed;
    now.splice(to, 0, ...now.splice(from, 1));
    const top = now.slice(0, many);
    must.filter(id => !top.includes(id)).forEach(id => { const i = top.findLastIndex(t => !must.includes(t) && t !== all[from]); top.splice(i, 1); top.push(id); });
    if (top.join() === B.S.tiles.join()) { drawMore(); return; }
    B.S.tiles = top;
    B.changed();
  }
  function drag(e, all, from) {
    if (e.button) return;
    e.preventDefault();
    const grip = e.currentTarget, row = grip.parentNode, rows = [...row.parentNode.children], step = rows[1].offsetTop - rows[0].offsetTop, y = e.clientY;
    let to = from;
    grip.setPointerCapture(e.pointerId);
    row.classList.add("held");
    const move = ev => {
      const by = Math.max(-from * step, Math.min((rows.length - 1 - from) * step, ev.clientY - y));
      to = from + Math.round(by / step);
      rows.forEach((r, i) => { r.style.translate = "0 " + (i === from ? by : i > from && i <= to ? -step : i < from && i >= to ? step : 0) + "px"; });
    };
    const end = ev => {
      grip.removeEventListener("pointermove", move);
      ["pointerup", "pointercancel"].forEach(n => grip.removeEventListener(n, end));
      row.classList.remove("held");
      rows.forEach(r => { r.style.translate = ""; });
      if (ev.type === "pointerup" && to !== from) place(all, from, to);
    };
    grip.addEventListener("pointermove", move);
    ["pointerup", "pointercancel"].forEach(n => grip.addEventListener(n, end));
  }
  // ---------- Your build ----------
  const buildName = () => B.S.name || B.kind() + (B.S.look && B.pkgs[B.S.look] ? " with " + B.pkgs[B.S.look].name : "");
  let posterTurn = 0;
  function drawPoster() {
    const c = $("poster"), x = c.getContext("2d"), turn = ++posterTurn, id = B.S.look && B.look(B.S.look).picture ? B.S.look : "", l = id && B.look(id);
    const line = [plural(B.mySystems().length, "system"), B.myApps().length && plural(B.myApps().length, "app")].filter(Boolean).join(", ");
    c.setAttribute("aria-label", "Your handheld: " + buildName() + ", " + line);
    const draw = pic => {
      if (turn !== posterTurn) return;
      const css = getComputedStyle(document.documentElement), hue = css.getPropertyValue("--h"), k = Number(css.getPropertyValue("--c")) || 1;
      const color = (light, chroma, or) => { x.fillStyle = or; x.fillStyle = "oklch(" + light + " " + chroma * k + " " + hue + ")"; };
      const round = (a, b, w, t, r) => { x.beginPath(); x.roundRect(a, b, w, t, r); x.fill(); };
      const text = (s, px, y) => { do { x.font = px + "px Launcher, monospace"; px -= 4; } while (x.measureText(s).width > 1040 && px > 20); x.fillText(s, 600, y); };
      color(.3, .09, "#232B52"); x.fillRect(0, 0, 1200, 1500);
      color(.74, .11, "#8FA0E0"); round(150, 80, 900, 650, [44, 44, 8, 8]); round(150, 742, 900, 400, [8, 8, 56, 56]);
      color(.6, .11, "#6A7BC2"); round(150, 716, 900, 18, 4); round(270, 742, 660, 18, [0, 0, 12, 12]);
      x.fillStyle = "#0B0D15"; round(184, 112, 832, 566, 24);
      x.drawImage(pic, 198, 126, 804, 538);
      color(.28, .05, "#1D2440"); round(300, 790, 92, 280, 20); round(206, 884, 280, 92, 20);
      [[880, 860], [720, 990]].forEach(p => { x.beginPath(); x.arc(p[0], p[1], 66, 0, 7); x.fill(); });
      x.textAlign = "center"; x.textBaseline = "alphabetic"; x.fillStyle = "#FFF6E6";
      x.font = "64px Launcher, monospace"; x.fillText("A", 883, 885); x.fillText("B", 723, 1015);
      text(buildName(), 96, 1300);
      color(.85, .07, "#C5CEF2");
      text(line, 46, 1372);
      text(l && l.art ? "Art: " + l.art.normalize("NFD").replace(/[^ -~]/g, "") : "For the RG34XX-SP", 30, 1444);
    };
    const fonts = document.fonts ? document.fonts.load("40px Launcher").catch(() => {}) : Promise.resolve();
    const still = birdMenu.make(menuData, art, () => {});
    still.set(B.menuState());
    Promise.all([id ? pictureOf(id) : still.canvas, fonts]).then(got => { draw(got[0]); paintLater(draw, got[0]); }).catch(() => {});
  }
  // The colour is still on its way when the picture is there first.
  let later = 0;
  const paintLater = (draw, pic) => { clearTimeout(later); later = setTimeout(() => draw(pic), 700); };
  function savePicture() {
    const failed = () => { $("build-warn").textContent = "Your browser didn\u2019t allow saving. You can take a screenshot instead."; };
    const done = b => {
      if (!b) { failed(); return; }
      const file = new File([b], "my-build.png", { type: "image/png" });
      if (PHONE && navigator.canShare && navigator.canShare({ files: [file] })) { navigator.share({ files: [file] }).catch(e => { if (e.name !== "AbortError") failed(); }); return; }
      const url = URL.createObjectURL(b), a = h("a", { href: url, download: "my-build.png" });
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 10000);
    };
    try { $("poster").toBlob(done, "image/png"); } catch (e) { failed(); }
  }
  function showLink(link) { $("link-row").hidden = false; $("share-link").value = link; $("share-link").focus(); $("share-link").select(); }
  function copy(from, link) {
    let p;
    try { p = navigator.clipboard.writeText(link); } catch (e) { p = Promise.reject(e); }
    // The button itself says it worked. Nothing lies over the page.
    p.then(() => { from.classList.add("copied"); clearTimeout(from.timer); from.timer = setTimeout(() => from.classList.remove("copied"), 2500); }, () => showLink(link));
  }
  function share(from) {
    if (!navigator.share) { copy(from, B.link()); return; }
    let p;
    try { p = navigator.share({ title: buildName(), text: "Here\u2019s my birdOS setup. Open it and change anything you like.", url: B.link() }); } catch (e) { p = Promise.reject(e); }
    p.catch(e => { if (e.name !== "AbortError") copy(from, B.link()); });
  }

  // Making the card file. The parts and their checks are compose.js's.
  const job = { state: "ready", done: 0, total: 1, of: "", url: "", why: "" };
  let imageProblem = "";
  const notYet = id => !!B.image && !(B.image.apps && B.image.apps[id]);
  function cannot() {
    if (typeof CompressionStream !== "function" || !(window.crypto && crypto.subtle)) return "This browser can\u2019t create the card file. Use the latest Chrome, Edge, Firefox or Safari.";
    if (!B.image) return imageProblem || "The files for your card aren\u2019t available right now.";
    return room() < 0 ? "This setup is too big for the SD card size chosen below." : "";
  }
  // A development build for a few testers (configurator/README.md). Its files in testers/
  // are encrypted, and the key is in the link they were sent. Without it they are noise,
  // and offer.download stays null for everyone else.
  const TESTERS = "birdos-testers", KEY = /(^#|&)testers=([A-Za-z0-9_-]{43})(?=&|$)/;
  let testKey = "", crypt = null, testFailed = false;
  function takeKey() {
    const m = KEY.exec(location.hash);
    if (m) {
      birdBuild.stored(TESTERS, m[2]);
      // Out of the address bar, so that it isn't passed on with a link or a picture of the screen.
      const rest = location.hash.replace(KEY, m[1] === "#" ? "#" : "").replace(/^#&/, "#");
      history.replaceState(history.state, "", location.pathname + location.search + (rest === "#" ? "" : rest));
    }
    testKey = m ? m[2] : birdBuild.stored(TESTERS) || "";
  }
  const length = chunks => chunks.reduce((n, c) => n + c.byteLength, 0);
  // The bytes of an answer. got() hears how many have arrived while they do, out of how many where the server
  // says, and can end it by throwing. What arrived stays in kept, so that a new try can ask for the rest.
  function received(r, got, kept) {
    if (!got || !r.body) return r.arrayBuffer();
    const reader = r.body.getReader(), chunks = kept || [];
    const total = Number((r.headers.get("content-range") || "").split("/")[1] || r.headers.get("content-length")) || 0;
    let n = length(chunks);
    const next = step => {
      if (step.done) return new Blob(chunks).arrayBuffer();
      chunks.push(step.value);
      n += step.value.byteLength;
      try { got(n, total); } catch (e) { reader.cancel(); throw e; }
      return reader.read().then(next);
    };
    return reader.read().then(next);
  }
  // One file of testers/: 12 bytes of nonce, then AES-256-GCM, tied to the file's name.
  function unlock(name, got, kept) {
    crypt = crypt || Promise.resolve().then(() => crypto.subtle.importKey("raw",
      Uint8Array.from(atob(testKey.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0)), "AES-GCM", false, ["decrypt"]));
    // Joined from two tries, a file that doesn't open is fetched whole before it counts as damaged.
    const at = kept ? length(kept) : 0;
    const gone = e => { if (kept) kept.length = 0; e.final = !at; throw e; };
    // The browser asks for a range uncompressed, so it counts the same bytes as were kept.
    return fetch("testers/" + name, at ? { headers: { Range: "bytes=" + at + "-" } } : {}).then(r => {
      const rest = r.status === 206 && (r.headers.get("content-range") || "").startsWith("bytes " + at + "-");
      if (at && !rest) kept.length = 0;
      if (r.ok && (r.status !== 206 || rest)) return received(r, got, kept);
      const e = new Error("A file couldn\u2019t be downloaded (" + r.status + ").");
      e.final = !at && r.status < 500 && r.status !== 429;
      throw e;
    }).then(buf => crypt.then(key => crypto.subtle.decrypt({ name: "AES-GCM", iv: buf.slice(0, 12), additionalData: new TextEncoder().encode(name) }, key, buf.slice(12))).catch(gone));
  }
  function testBuild() {
    takeKey();
    if (!testKey) return Promise.resolve(null);
    return unlock("build").then(buf => JSON.parse(new TextDecoder().decode(buf)))
      .then(build => updates().then(u => { channel = "bird-testers 1 " + UPDATES + " " + u.word; return build; }))
      .catch(e => { testFailed = !!e.final; return null; });
  }
  // Later builds (publish-update.py). A tester's card holds a second key, made from the link's: it opens
  // updates and nothing else. The handheld reads the channel from its room on the card (wireless.py).
  const UPDATES = "https://github.com/danielbuva/birdOS/releases/download/update-files";
  let channel = "", derived = null;
  const bytesOf = text => new TextEncoder().encode(text);
  function updates() {
    const hmac = (raw, text) => crypto.subtle.importKey("raw", raw, { name: "HMAC", hash: "SHA-256" }, false, ["sign"])
      .then(k => crypto.subtle.sign("HMAC", k, bytesOf(text)));
    derived = derived || hmac(Uint8Array.from(atob(testKey.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0)), "birdOS testers updates")
      .then(raw => crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["decrypt"]).then(key => ({
        key: key,
        word: btoa(String.fromCharCode.apply(null, new Uint8Array(raw))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""),
        source: sha => hmac(raw, sha).then(mac => "source-" + Array.from(new Uint8Array(mac), b => b.toString(16).padStart(2, "0")).join("").slice(0, 32))
      })));
    return derived;
  }
  const openPiece = (key, name, buf) => crypto.subtle.decrypt({ name: "AES-GCM", iv: buf.slice(0, 12), additionalData: bytesOf(name) }, key, buf.slice(12));
  const openSmall = name => fetch("testers/" + name, { cache: "no-store" }).then(r => { if (!r.ok) throw new Error(r.status); return r.arrayBuffer(); })
    .then(buf => updates().then(u => openPiece(u.key, name, buf))).then(buf => new TextDecoder().decode(buf));
  // A downloaded file, piece by piece: each one knows its number and how many there are.
  async function openBig(file, what, size, piece) {
    const count = Math.ceil(size / piece), out = [], u = await updates();
    if (file.size !== size + 28 * count) throw new Error("size");
    for (let n = 0; n < count; n++) {
      const buf = await file.slice(n * (piece + 28), (n + 1) * (piece + 28)).arrayBuffer();
      out.push(new Blob([await openPiece(u.key, what + " " + n + " " + count, buf)]));
    }
    return new Blob(out);
  }
  // Takes the file that was downloaded and offers the real one to save.
  function opener(what, size, piece, name) {
    const out = h("p", { class: "acts", role: "status" });
    const input = h("input", { type: "file", "aria-label": "The downloaded file", onchange: () => {
      const file = input.files[0];
      if (!file) return;
      out.textContent = "Opening it\u2026";
      openBig(file, what, size, piece).then(
        blob => out.replaceChildren(h("a", { class: "btn", href: URL.createObjectURL(blob), download: name }, "Save " + name)),
        () => { out.textContent = "That file is damaged, incomplete or another one. Download it again."; });
    } });
    return [h("p", null, "Then choose the downloaded file here:"), input, out];
  }
  function drawUpdates() {
    const box = $("updates");
    box.replaceChildren(h("p", null, "Looking\u2026"));
    openSmall("builds").then(JSON.parse).then(builds => {
      const b = builds[0], link = h("a", { class: "btn", href: UPDATES + "/update-" + b.build }, "Download the update");
      const files = h("div");
      box.replaceChildren(
        h("p", null, "Your handheld can get updates itself: Settings > System > Updater. To copy one by hand instead, follow these steps."),
        h("p", { class: "acts" }, link),
        ...opener("update " + b.build, b.bytes, b.piece, "birdOS-" + b.release + ".birdupdate"),
        h("p", null, "Copy the saved file to the top of the BIRD-DATA drive. Put the card back and open Updater."),
        h("h2", null, "What changed"),
        h("ul", null, builds.map(x => h("li", null, x.release + ": " + x.line))),
        h("details", { ontoggle: e => { if (e.target.open && !files.firstChild) drawSources(files, b); } }, h("summary", null, "Source code of this build"), files));
    }).catch(() => box.replaceChildren(h("p", null, "There\u2019s no newer build yet.")));
  }
  function drawSources(box, b) {
    box.textContent = "Looking\u2026";
    Promise.all([openSmall("manifest-" + b.build), updates()]).then(([text, u]) => {
      const rows = text.trim().split("\n").slice(1).map(line => line.split("\t")).filter(r => r[1]);
      return Promise.all(rows.map(r => u.source(r[1]))).then(names => box.replaceChildren(
        h("p", { class: "fine" }, "A file that hasn\u2019t changed since your first card isn\u2019t repeated here."),
        h("ul", null, rows.map((r, i) => h("li", null, h("a", { href: UPDATES + "/" + names[i] }, r[0]), " ",
          h("details", null, h("summary", null, "Open the download"), ...opener("source " + r[1], Number(r[2]), b.piece, r[0].split("/").pop())))))));
    }).catch(() => { box.textContent = "The list of sources can\u2019t be downloaded right now."; });
  }
  const card = (name, got) => B.testing ? unlock(name, got) : fetch("card/" + name).then(r => {
    if (r.ok) return received(r, got);
    const e = new Error("A file couldn\u2019t be downloaded (" + r.status + ").");
    e.final = r.status < 500 && r.status !== 429;
    throw e;
  });
  const version = () => B.testing || B.offer.version;
  // The changed bootloader source, which its license gives everyone who gets the card.
  let sourceName = "", sourceApart = false;  // Apart: not online, whoever sends the link sends the file.
  function getSource(e) {
    const from = e.currentTarget, says = from.textContent;
    from.disabled = true;
    from.textContent = "Getting it\u2026";
    const done = text => { from.disabled = false; from.textContent = text; };
    const mb = n => Math.round(n / 1e6), kept = [];
    const shown = (n, total) => {
      from.textContent = "Getting it\u2026 " + (total ? mb(Math.min(n, total)) + " of " + mb(total) : mb(n)) + " MB";
    };
    // The same tries as a part of the card, and each one asks only for what is still missing.
    const get = tries => unlock("source", shown, kept).catch(e => {
      if (e.final || tries < 1) throw e;
      return new Promise(ok => setTimeout(ok, 1000 * (3 - tries))).then(() => get(tries - 1));
    });
    get(2).then(buf => {
      const url = URL.createObjectURL(new Blob([buf]));
      h("a", { href: url, download: sourceName }).click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      done(says);
    }).catch(() => done("It didn\u2019t download. Try again"));
  }
  const sourceButton = () => h("button", { type: "button", class: "linkish", "data-k": "boot-source", onclick: getSource }, "Download the bootloader source");
  function getImage() {
    imageProblem = "";
    const { offer, catalog } = B, hex = buf => Array.from(new Uint8Array(buf), b => b.toString(16).padStart(2, "0")).join("");
    return card("card.json").then(buf => crypto.subtle.digest("SHA-256", buf).then(hash => {
      if (hex(hash) !== offer.download.sha256) throw new Error();
      const plan = JSON.parse(new TextDecoder().decode(buf));
      if (plan.name !== offer.download.release || !plan.tiles || !Object.keys(catalog.packs).every(p => plan.packs[p])) throw new Error();
      // Real sizes take the place of the estimates.
      const sizes = plan.sizes = { "": 0 };
      plan.parts.forEach(p => { sizes[p.pack || ""] = (sizes[p.pack || ""] || 0) + p.bytes; });
      catalog.sizes.base_download = sizes[""];
      Object.keys(catalog.packs).forEach(p => { catalog.packs[p].download_bytes = sizes[p]; });
      Object.keys(plan.apps || {}).forEach(id => { plan.apps[id].size = sizes["app:" + id]; });
      B.image = plan;
    })).catch(() => { imageProblem = "The files for your card can\u2019t be downloaded right now."; });
  }
  // A dropped connection or a busy server gets two more tries.
  function getPart(file, tries) {
    if (job.cancelled) return Promise.reject(new Error("cancelled"));
    // Parts come one at a time, so this is the one in flight. A new try starts from nothing.
    job.part = 0;
    return card(file, n => {
      if (job.cancelled) throw new Error("cancelled");
      job.part = n;
      drawJob();
    }).catch(e => {
      if (e.final || tries < 1 || job.cancelled) throw e;
      return new Promise(ok => setTimeout(ok, 1000 * (3 - tries))).then(() => getPart(file, tries - 1));
    });
  }
  function compose() {
    const S = B.S, image = B.image, packs = B.parts(), apps = [...S.apps].filter(id => image.apps && image.apps[id] && B.pkgs[id]).sort();
    const texts = { choices: birdPlans.choiceFile(Object.keys(image.packs), packs, B.hidden()), tiles: S.tiles.join(" ") + "\n" };
    if (image.languages) texts.language = S.start;
    if (image.apps) texts.list = birdCompose.apps(image, apps);
    Object.entries(B.words()).forEach(([file, word]) => { if (image[file]) texts[file] = word; });
    if (image.look) texts.look = apps.includes(S.look) ? S.look : "";
    // A tester's card says where later builds are; every other card leaves the room blank.
    if (image.testers) texts.testers = B.testing ? channel : "";
    const chosen = packs.concat(apps.map(id => "app:" + id), image.languages ? [...S.langs].map(c => "lang:" + c) : []);
    return birdCompose.compose(image, chosen, texts, file => getPart(file, 2), (done, total) => { job.done = done; job.part = 0; job.total = total; drawJob(); }, fast());
  }
  const keepOpen = e => { e.preventDefault(); e.returnValue = ""; };
  function makeCard() {
    if (!B.real() || cannot() || job.state === "making") return;
    if (job.url) URL.revokeObjectURL(job.url);
    Object.assign(job, { state: "making", done: 0, part: 0, total: B.total().file, of: B.text(), url: "", cancelled: false });
    window.addEventListener("beforeunload", keepOpen);
    drawBuild();
    compose().then(blob => {
      if (job.cancelled) throw new Error("cancelled");
      job.url = URL.createObjectURL(blob); job.state = "done";
    }).catch(e => {
      window.removeEventListener("beforeunload", keepOpen);
      job.of = "";
      job.state = job.cancelled ? "ready" : "failed";
      job.why = /has the wrong size|is damaged/.test(e.message) ? "A part arrived damaged, so the file was not made." : /^A part/.test(e.message) ? e.message : e instanceof TypeError ? "The connection was lost." : e.message.replace(/\.?$/, ".");
    }).then(() => { drawBuild(); });
  }
  function drawJob() {
    $("progress").hidden = job.state !== "making";
    // What is checked and joined, and what has arrived of the next part.
    const got = Math.min(job.done + (job.part || 0), job.total);
    $("progress").value = job.total ? got / job.total : 0;
    // In whole MB however big the file is: in GB to one place it would stand still for a long time.
    const text = (got >= 1e6 ? Math.round(got / 1e6) + " MB" : size(got)) + " of " + size(job.total) + ". Keep this page open.";
    if (job.state === "making" && $("build-fine").textContent !== text) $("build-fine").textContent = text;
  }

  const room = () => B.room(Number($("card-size").value));
  const btn = (k, label, run, quiet) => h("button", { type: "button", class: "btn" + (quiet ? " quiet" : ""), "data-k": k, onclick: run }, label);
  // Both words are in the button from the start, so nothing moves when they change.
  const twice = label => h("span", { class: "twice" }, h("span", null, label), h("span", null, "Link copied"));
  // The smallest card that takes this build and can still be updated.
  const smallest = () => [8, 16, 32, 64, 128].find(g => B.room(g) >= B.updateRoom()) || 128;
  function experimental() {
    const sys = B.mySystems().filter(o => !B.tried(o.id)).length, apps = B.myApps().length, look = B.S.look ? 1 : 0;
    return [sys && plural(sys, "system"), apps && plural(apps, "app"), look && "the theme"].filter(Boolean);
  }
  function drawReview() {
    const S = B.S;
    $("build-title").textContent = B.guest ? "Shared setup" : "Summary";
    document.querySelector(".name").hidden = B.guest;
    if (document.activeElement !== $("build-name")) $("build-name").value = S.name;
    $("link-row").hidden = true;
    const others = B.myLooks().filter(id => id !== S.look).map(id => B.pkgs[id].name), n = B.hidden().length;
    const have = B.myExtras().filter(id => !B.UNDER[id]), trying = experimental();
    const row = (what, says, to) => [h("dt", null, what), h("dd", null, says), h("dd", { class: "edit" }, to && h("a", { href: "#make-" + to, "aria-label": "Change " + what.toLowerCase() }, "Change"))];
    $("what-list").replaceChildren(...[
      row("Handheld", "Anbernic RG34XX-SP"),
      row("Preset", B.kind(), "start"),
      row("Theme", (S.look ? B.pkgs[S.look].name : "Original") + (others.length ? ", and " + words(others) : ""), "look"),
      row("Systems", plural(B.mySystems().length, "system") + ", music and video" + (have.length ? ". Also " + words(have.map(id => NAMES[id] || B.byId[id].name)) : ""), "games"),
      S.sel.has("nds") && [h("dt", null, "DraStic"), h("dd", null, "Not included. " + (S.sel.has("nds-dsperate") ? "DS games open with DSperate until you add your own copy to the card."
        : "Add your own copy to the card, or choose DSperate to play DS games.")), h("dd", { class: "edit" }, h("a", { href: "#q-drastic", "aria-label": "How to add DraStic" }, "How"))],
      row("Apps", words(B.myApps().map(id => B.pkgs[id].name)) || "None", "apps"),
      row("Home screen", (S.home ? HOMES[S.home][0] + " first" : B.usual() ? "Default order" : "Custom order") + (n ? ", " + n + " menu items hidden" : "") + ". " + B.tongue(S.start), "prefs"),
      (S.buttons !== B.catalog.menu.controllers[0].id || S.letters !== "plain") && row("Button layout", PADS[S.buttons].name + ", " + STYLES[S.letters].toLowerCase(), "prefs"),
      fast() && row("SD card speed", SPEEDS.fast[0], "prefs"),
      row("Size", (B.image ? "" : "About ") + size(B.total().file) + ". Needs a card of " + smallest() + " GB or more"),
      trying.length && [h("dt", null, "Experimental"), h("dd", null, words(trying) + " not fully tested yet. "), h("dd", { class: "edit" }, h("a", { href: "#q-experimental" }, "What does this mean?"))]
    ].filter(Boolean).flat());
    if (n) $("what-list").append(h("dd", null, h("button", { type: "button", class: "linkish", onclick: () => { S.hide.clear(); B.changed(); } }, "Show hidden menu items")));
    const left = room();
    $("room").textContent = left < 0 ? "This card is " + size(-left) + " too small for your setup." : "About " + (left / 1e9).toFixed(left < 1e11 ? 1 : 0) + " GB will be free.";
    redraw($("review-acts"), B.guest ? btn("keep", "Change this setup", B.changed) : [btn("share", twice("Copy link"), e => copy(e.currentTarget, B.link()), true)],
      btn("save", "Save image", savePicture, true));
  }
  // The code to type on the computer. code.js gives it; without it the link does the work.
  const code = () => { try { return window.birdCode && codes ? window.birdCode.encode(B.text(), codes) : ""; } catch (e) { return ""; } };
  function ticket() {
    const c = code();
    return h("div", { class: "ticket" }, c && h("small", null, "Your code"), c && h("strong", null, c),
      h("p", { class: "acts" }, btn("copy", twice(c ? "Copy the link instead" : "Copy link"), e => copy(e.currentTarget, B.link()), true)));
  }
  function drawReady() {
    const real = B.real(), acts = [], fine = [];
    $("ready-says").textContent = PHONE ? "Open this page on your computer. birdOS Installer will ask for " + (code() ? "your code." : "your link.") : "Download birdOS Installer and enter " + (code() ? "your code." : "your link.");
    if (B.testing) $("ready-says").textContent = PHONE ? "Send this setup to your computer and make the card file there."
      : "Make the card file and download it. Then write it to a new SD card.";
    redraw($("ticket"), B.testing ? [] : ticket());
    if (PHONE) acts.push(btn("send", twice("Send to my computer"), e => send(e.currentTarget)));
    else if (!B.testing) acts.push(CONVERTER_URL ? h("a", { class: "btn", "data-k": "installer", href: CONVERTER_URL }, "Download the installer")
      : btn("installer", "Download the installer", () => { $("build-fine").replaceChildren("Coming soon. We\u2019ll announce it on ", h("a", Object.assign({ href: DISCORD_URL }, ext), "Discord"), "."); }));
    if (real) {
      const no = cannot(), stale = job.state === "done" && job.of !== B.text();
      if (job.state === "making") acts.push(btn("stop", "Cancel", () => { job.cancelled = true; }, true));
      else if (!B.image) { fine.push(no); acts.push(btn("again", "Try again", () => getImage().then(() => { B.refresh(); draw(); }), true)); }
      else if (job.state === "done" && !stale) acts.push(h("a", { class: "btn" + (B.testing ? "" : " quiet"), "data-k": "get", href: job.url, download: "birdOS-" + version() + ".img.gz", onclick: () => window.removeEventListener("beforeunload", keepOpen) }, "Download card file"));
      else {
        if (job.state === "failed") fine.push(job.why + " Your choices are saved. ");
        if (no) fine.push(no);
        else {
          const out = [...B.S.apps].filter(id => B.pkgs[id] && notYet(id)).map(id => B.pkgs[id].name);
          acts.push(btn("make", stale ? "Create the card file again" : B.testing ? "Create the card file" : "Create the card file only", makeCard, !B.testing));
          fine.push("The card file is " + size(B.total().file) + "." + (out.length ? " Not included in this release yet: " + words(out) + "." : ""));
        }
      }
    }
    redraw($("ready-warn"), fast() ? [FAST_WARNING + " ", h("a", { href: "#make-prefs" }, "Benefits and risks")] : []);
    redraw($("build-acts"), acts);
    if (B.testing) fine.push(" ", sourceApart ? "The bootloader\u2019s source is the file " + sourceName + ", sent to you with your link." : sourceButton());
    $("build-fine").replaceChildren(...fine);
    redraw($("test-how"), B.testing && !PHONE ? testHow() : []);
    drawJob();
  }
  // Writing the card without the installer, under the button that makes the file (docs/INSTALL.md).
  const testHow = () => [
    h("h2", null, "Write it to your SD card"),
    h("ol", null,
      h("li", null, "Don\u2019t unzip the card file."),
      h("li", null, "Open ", h("a", Object.assign({ href: "https://www.raspberrypi.com/software/" }, ext), "Raspberry Pi Imager"), ". For the device, choose No filtering."),
      h("li", null, "For the operating system, choose Use custom and pick your card file."),
      h("li", null, "Choose your SD card. Everything on it will be erased."),
      h("li", null, "If Imager asks to change settings, choose No."),
      h("li", null, "If your computer offers to repair the card, choose Ignore or Eject.")),
    h("h2", null, "Known problems"),
    h("ul", null, h("li", null, "After you hold Power for 10 seconds, the battery percentage can be wrong for a while."))
  ];
  function drawBuild() { if (step === "ready") drawReady(); else drawReview(); }
  // The phone's own way to send a link, to oneself.
  function send(from) {
    const link = B.link() + "&to=me" + (B.testing ? "&testers=" + testKey : "");
    if (!navigator.share) { copy(from, link); return; }
    navigator.share({ title: buildName(), url: link }).catch(e => { if (e.name !== "AbortError") copy(from, link); });
  }
  function drawHello() {
    const back = B.before(), box = $("guest");
    box.hidden = !B.guest && !B.gone;
    if (B.guest) redraw(box, h("p", null, (B.S.name ? B.S.name + ". " : "") + "Someone shared this setup with you. You can change anything in it."), h("p", { class: "acts" }, h("button", { type: "button", class: "btn", "data-k": "mine", onclick: B.changed }, "Make it mine"),
      back && h("button", { type: "button", class: "btn quiet", "data-k": "back", onclick: B.goBack }, "Back to my own")));
    else if (B.gone) redraw(box, h("p", null, plural(B.gone, "choice") + " in that link " + (B.gone === 1 ? "is" : "are") + " no longer available."));
  }
  // Everything that shows a choice, after one changed.
  let worn = null;
  function draw() {
    menu.set(B.menuState());
    if (worn !== B.S.look) { worn = B.S.look; said = ""; screen.show(worn); repaint(); }
    drawHello(); drawStep();
    // The card's list can arrive after the text is open.
    if (reading === "q-update") drawUpdate();
  }
  // Only the step in sight is drawn.
  function drawStep() {
    if (step === "start") drawStart();
    else { $("skipline").hidden = true; }
    if (step === "look") drawLooks();
    else if (step === "games") drawPlays();
    else if (step === "apps") drawApps();
    else if (step === "prefs") drawPrefs();
    else if (step === "review") { drawPoster(); drawReview(); }
    else if (step === "ready") drawReady();
    if (place_ === "install") drawInstall();
  }

  // ---------- We convert your card ----------
  function wireMove() {
    const from = ["muOS", "Knulli", "ROCKNIX", "Anbernic", "Any games"], box = $("cards");
    let turn = 0, timer = 0;
    const go = () => {
      $("old-card").textContent = from[turn % from.length];
      // Back at once, then across.
      box.classList.remove("moved");
      void box.offsetWidth;
      clearTimeout(timer);
      timer = setTimeout(() => { box.classList.add("moved"); timer = setTimeout(() => { turn++; go(); }, 2400); }, 600);
    };
    $("old-card").textContent = from[0];
    if (STILL) { box.classList.add("moved"); return; }
    new IntersectionObserver(all => { if (all[all.length - 1].isIntersecting) go(); else clearTimeout(timer); }, { threshold: .4 }).observe(box);
  }

  // ---------- Short texts ----------
  const MAKERS = [["Nintendo", "fc snes n64 gb gbc gba nds gw sgb vb pokemini"], ["Sega", "md ms gg 32x segacd saturn dreamcast segapico sg1000"], ["Atari", "a2600 a5200 a7800 lynx atari800 atarist"], ["NEC", "pce pcecd supergrafx"],
    ["SNK", "neogeo neocd ngp"], ["Arcade", "mame fbneo cps1 cps2 cps3 atomiswave naomi hbmame"], ["Other consoles and handhelds", "coleco intv odyssey2 channelf vectrex ws supervision megaduck arduboy uzebox"],
    ["Home computers", "amiga c64 cpc dos msx x68000 zx81 zxs"], ["Small made-up consoles", "pico tic80 wasm4 vircon32 chip8"], ["Games and engines", "doom quake cavestory scummvm easyrpg openbor portmaster"]];
  const SYS_NAMES = { "sys-atarist": "Atari ST", "sys-easyrpg": "RPG Maker", "sys-scummvm": "ScummVM", "sys-supergrafx": "SuperGrafx", "sys-wasm4": "WASM-4", "sys-zx81": "ZX81", psp: "PSP", nds: "Nintendo DS" };
  // What a person has to know before copying a game, in place of the catalog's words for builders.
  const SYS_SAYS = { "sys-amiga": "Most games need a Kickstart ROM.", "sys-atarist": "Needs a TOS ROM. You can use the free EmuTOS.", "sys-cavestory": "Copy the free game\u2019s folder here, including Doukutsu.exe.", "sys-doom": "Copy a WAD file here. You can use the free game Freedoom.",
    "sys-easyrpg": "Plays RPG Maker 2000 and 2003 games, one file for each game.", "sys-neocd": "Needs the Neo Geo CD BIOS in the folder neocd.", "sys-ps": "Works without a BIOS, but you can add a real one.", "sys-quake": "Copy the game\u2019s id1 folder here.",
    "sys-saturn": "Most Saturn games are too demanding for this handheld. Some 2D games are playable, but most 3D games aren\u2019t.", "sys-segacd": "Needs a Sega CD BIOS for each region you play.", "sys-sgb": "Plays Game Boy games with their borders and colors.", "sys-vb": "Games are shown in red and black, like on the original.",
    "sys-j2me": "Each game is a single .jar file.", "sys-daphne": "Add each game\u2019s files in the usual Daphne folders (roms, vldp, framefile). Some recorded arcade sounds aren\u2019t played.", "sys-apple2": "Add these Apple II ROM files to bios/apple2: Apple2e_Enhanced.rom, Apple2e_Enhanced_Video.rom and DISK2.rom.", "sys-3do": "Only some games run well. Needs a 3DO BIOS.", "sys-wolf": "Add a copy of Wolfenstein 3D or Spear of Destiny, each in its own folder. The free shareware episode also works.", "sys-outrun": "Add Out Run arcade ROM files in a separate folder.", "sys-onscripter": "Use one folder for each game, with a font named default.ttf in it.", "sys-pc88": "Add the computer\u2019s ROM files to the folder quasi88.", "sys-pc98": "Add the computer\u2019s ROM and font files to the folder np2kai.",
    psp: "", nds: "Needs DSperate, an optional emulator, or your copy of DraStic, which isn\u2019t included.", portmaster: "PC games adapted for handhelds. Downloading them needs Wi-Fi." };
  // What else people call them. Spaces, hyphens and accents don't matter.
  const ALSO = { "sys-md": "genesis,sega", "sys-j2me": "java,j2me,mobile", "sys-daphne": "daphne,laser disc", "sys-apple2": "apple 2,apple ii,//e", "sys-pc88": "nec,pc 8801", "sys-pc98": "nec,pc 9801", "sys-x1": "x1", "sys-plus4": "c16,plus4", "sys-pet": "pet", "sys-ps": "ps1,psx,psone,playstation 1", "sys-fc": "nintendo entertainment system", "sys-snes": "super nes,super nintendo,super famicom,sfc", "sys-n64": "n64", nds: "ds,drastic",
    psp: "ppsspp,playstation portable", "sys-pce": "turbografx,tg16", "sys-pcecd": "turbografx cd", "sys-ms": "sms,sega", "sys-gg": "sega", "sys-segacd": "mega cd,scd", "sys-32x": "mega 32x", "sys-dreamcast": "dc,sega", "sys-ngp": "ngpc,snk",
    "sys-neogeo": "snk,aes,mvs", "sys-a2600": "vcs", "sys-zxs": "spectrum,sinclair", "sys-zx81": "sinclair", "sys-ws": "wsc,swan", "sys-gw": "gnw,game and watch", "sys-mame": "arcade", "sys-fbneo": "fba,arcade", "sys-cps1": "arcade,cps1",
    "sys-cps2": "arcade,cps2", "sys-cps3": "arcade,cps3", "sys-naomi": "arcade", "sys-atomiswave": "arcade", "sys-hbmame": "arcade", "sys-dos": "msdos,pc", portmaster: "ports,pc" };
  // Asked for often, and not played. What isn't here gets an answer that also holds for a misspelt name.
  const NOT_PLAYED = { "PlayStation 2": "ps2", "PlayStation 3": "ps3", "PlayStation 4": "ps4", "PlayStation 5": "ps5", "PlayStation Vita": "ps vita,vita,psv", GameCube: "gamecube,nintendo gamecube,gc,ngc", Wii: "wii,nintendo wii", "Wii U": "wii u,wiiu",
    "Nintendo 3DS": "3ds,n3ds,new 3ds", "Nintendo Switch": "switch,nsw,switch 2", Xbox: "xbox,original xbox", "Xbox 360": "xbox 360,x360", "Atari Jaguar": "jaguar,jag", "PC-FX": "pcfx", "CD-i": "cdi" };
  const sysName = o => SYS_NAMES[o.id] || o.name;
  function drawSystems() {
    const part = {}, q0 = $("sys-find").value, plain = s => s.toLowerCase().normalize("NFD").replace(/[^a-z0-9]/g, ""), q = plain(q0), systems = B.systems;
    B.extras.forEach(c => c.covers.forEach(i => { part[i] = c; }));
    // "ps2" is also in CPS2. Whoever types it means the console.
    const not = Object.keys(NOT_PLAYED).find(n => [n].concat(NOT_PLAYED[n].split(",")).some(t => plain(t) === q));
    const list = not ? [] : systems.filter(o => !q || [o.name, sysName(o), o.folder].concat((ALSO[o.id] || "").split(",")).some(t => plain(t).includes(q)));
    $("sys-count").replaceChildren(...(q ? [list.length ? plural(list.length, "system") : not ? not + " isn\u2019t supported." : "No system called \u201c" + q0.trim() + "\u201d was found. ", !list.length && !not && h("a", Object.assign({ href: DISCORD_URL }, ext), "Request it")]
      : ["birdOS supports " + systems.length + " systems. A dot marks the " + systems.filter(o => B.tried(o.id)).length + " we\u2019ve tested on a real handheld. ", h("a", { href: "#q-experimental" }, "About the others")]).filter(Boolean));
    const item = o => h("details", { class: "sys" + (B.tried(o.id) ? " tried" : ""), open: q !== "" && list.length < 4 }, h("summary", null, sysName(o), B.tried(o.id) && h("span", { class: "sr" }, ", tested by us")), h("div", null,
      h("p", null, "Put games in ", h("code", null, "ROMS/" + o.folder), ".", (o.types || []).length > 0 && " File types: " + words(o.types) + "."),
      (SYS_SAYS[o.id] || !(o.id in SYS_SAYS) && !/^(RetroArch .* core|Standalone \w+)\.$/.test(o.desc) && o.desc) && h("p", null, SYS_SAYS[o.id] || o.desc),
      o.bios.length > 0 && h("p", null, "BIOS file: ", h("code", null, o.bios.join(", "))),
      part[o.id] && h("p", null, "Optional. ", h("a", { href: "#parts" }, "Add " + part[o.id].name.replace(/ \(.*/, "")))));
    const known = MAKERS.map(m => [m[0], m[1].split(" ").map(i => list.find(o => o.id === "sys-" + i || o.id === i)).filter(Boolean)]), had = known.flatMap(m => m[1]);
    $("sys-list").replaceChildren(...known.concat([["More", list.filter(o => !had.includes(o))]]).filter(m => m[1].length).map(m => h("section", null, h("h2", null, m[0]), m[1].map(item))));
  }
  function drawTried() {
    const yes = B.systems.filter(o => B.tried(o.id)), no = B.systems.filter(o => !B.tried(o.id)), names = l => words(l.map(sysName).sort((a, b) => a.localeCompare(b))) + ".", pk = ids => words(ids.map(id => B.pkgs[id].name).sort((a, b) => a.localeCompare(b))) + ".";
    $("exp-counts").textContent = "We\u2019ve tested " + yes.length + " of the " + B.systems.length + " systems on our own handhelds, along with the menu, music, films and books. " + words([plural(no.length, "system"), plural(B.looks().length, "theme"), plural(B.apps().length, "app")]) + " haven\u2019t been tested yet.";
    const more = (name, says) => h("details", { class: "sys" }, h("summary", null, name), h("p", null, says));
    $("exp-lists").replaceChildren(more("Tested by us", names(yes)), more("Untested systems", names(no)), more("Untested themes", pk(B.looks())), more("Untested apps", pk(B.apps())));
  }
  // What a look on this page is made of: #licenses for all, #license-weaver for one.
  let licensed = "";
  const LICENSE = file => { const n = file.replace(/\.txt$/, ""), f = /^(?:OFL-(.+)|(.+)-OFL)$/.exec(n); return f ? "The font " + (f[1] || f[2]).replace(/-/g, " ") + ", OFL" : n; };
  function drawLicenses() {
    const id = licensed, l = id && B.look(id);
    $("licenses-title").textContent = id ? "About " + B.pkgs[id].name : "Themes on this page";
    const link = (name, href) => h("li", null, h("a", Object.assign({ href }, ext), name));
    $("licenses-in").replaceChildren(h("p", null, (id ? "This is" : "The themes here are") + " the real menu, running in your browser instead of on a handheld. " + "The games and files shown are examples. There\u2019s no sound, games and apps don\u2019t open, and your home screen order and language aren\u2019t shown."),
      ...id ? [l.art && h("h2", null, "Art"), l.art && h("p", null, h("a", Object.assign({ href: l.art_url }, ext), l.art)),
        h("h2", null, "Licenses"), h("ul", { class: "list" }, birdLooks.licenses(id).map(f => link(LICENSE(f.file), f.url))),
        h("h2", null, "Source"), h("ul", { class: "list" }, link("The menu", birdLooks.source("launcher")), link("This theme", birdLooks.source("apps/" + id)), link("How it runs in the browser", birdLooks.source("tools/look-web"))),
        h("p", null, h("a", { href: "#licenses" }, "See other themes"))].filter(Boolean)
      : [h("ul", { class: "list" }, birdLooks.looks().filter(B.isLook).sort((a, b) => B.pkgs[a].name.localeCompare(B.pkgs[b].name)).map(i => h("li", null, h("a", { href: "#license-" + i }, B.pkgs[i].name))))]);
  }
  // An update by copying: the update file, and a new version of each theme on the card (docs/ONE_BUILD_UPDATE.md).
  let updateThemes = null;
  function drawUpdate() {
    // Art Book Next's art may not be passed on, so it has no file.
    const given = id => B.isLook(id) && id !== "artbook" && !B.look(id).off, name = id => B.pkgs[id].name;
    const mine = (updateThemes || B.myLooks()).filter(given), get = B.testing ? null : B.offer.download, build = get && get.build;
    const set = ids => { updateThemes = ids; drawUpdate(); };
    const file = (label, named, asset) => h("li", null, h("span", null, h("b", null, label), h("small", null, named)),
      !get ? h("small", null, "Coming soon") : h("a", { href: REPO + "/releases/" + (build ? "download/" + encodeURIComponent(get.release) + "/" + asset : "tag/" + encodeURIComponent(get.release)) }, "Get"));
    const update = file("The update", build ? "birdOS-" + get.release.slice(1) + "-build" + build + ".birdupdate" : "ends in .birdupdate", build && "birdOS-" + get.release.slice(1) + "-build" + build + ".birdupdate");
    redraw($("update-files"), update, mine.map(id => {
      const asset = build && id + "-" + build + ".birdapp", row = file(name(id), asset || "ends in .birdapp", asset);
      row.append(h("button", { type: "button", "data-k": "drop-" + id, "aria-label": "Leave out " + name(id), onclick: () => set(mine.filter(i => i !== id)) }, "\u00D7"));
      return row;
    }));
    const add = $("add-theme");
    add.replaceChildren(h("option", { value: "" }, mine.length ? "Add another theme" : "Choose a theme on your card"),
      ...B.looks().filter(id => given(id) && !mine.includes(id)).sort((a, b) => name(a).localeCompare(name(b))).map(id => h("option", { value: id }, name(id))));
    add.onchange = () => { if (add.value) set(mine.concat(add.value)); };
  }
  const PAGE = {
    updates: drawUpdates,
    "q-update": drawUpdate,
    themes: drawThemes,
    theme: drawTheme,
    licenses: drawLicenses,
    systems: drawSystems,
    "q-experimental": drawTried,
    about() {
      $("credits").replaceChildren(...B.looks().filter(id => B.look(id).art).map(id => h("li", null, h("strong", null, B.pkgs[id].name + ": "), h("a", Object.assign({ href: B.look(id).art_url }, ext), B.look(id).art))));
    }
  };

  // ---------- The installation guide ----------
  const use = (id, x, y, w, t, cls) => '<use href="#i-' + id + '" x="' + x + '" y="' + y + '" width="' + w + '" height="' + t + '"' + (cls ? ' class="' + cls + '"' : "") + "/>";
  const arrow = (d, head) => '<path class="move" d="' + d + '"/><path class="move" d="' + head + '"/>';
  const win = inner => '<rect x="60" y="16" width="240" height="168" rx="12"/><path d="M60 46h240"/><circle cx="76" cy="31" r="4"/><circle cx="90" cy="31" r="4"/><circle cx="104" cy="31" r="4"/>' + inner;
  const ART = {
    download: () => use("pc", 84, 40, 192, 140) + arrow("M180 56v44", "M164 86l16 16 16-16"),
    off: () => use("hand", 130, 6, 100, 138) + '<circle cx="180" cy="172" r="16" class="move"/><path class="move" d="M180 160v12"/>',
    out: () => use("hand", 70, 16, 120, 165) + use("card", 250, 70, 54, 68, "lit") + arrow("M200 104h38", "M226 92l13 12-13 12"),
    reader: () => use("card", 40, 66, 54, 68, "lit") + arrow("M108 100h40", "M136 88l13 12-13 12") + use("pc", 160, 40, 170, 124),
    code: () => win('<text x="180" y="96">Your code</text><rect x="100" y="108" width="160" height="40" rx="8" class="lit"/><text x="180" y="135" class="big">' + "\u2022 \u2022 \u2022 \u2022" + "</text>"),
    review: () => win([72, 102, 132].map((y, i) => '<path class="move" d="M86 ' + y + 'l6 6 12-13"/><text x="120" y="' + (y + 6) + '" class="left">' + ["Games", "Saves", "Favorites"][i] + "</text>").join("")),
    write: () => win('<text x="180" y="92">Backup, check, install</text><rect x="90" y="110" width="180" height="16" rx="8"/><rect x="90" y="110" width="120" height="16" rx="8" class="lit bar-fill"/>'),
    back: () => use("card", 46, 68, 54, 68, "lit") + arrow("M114 102h40", "M142 90l13 12-13 12") + use("hand", 178, 16, 120, 165),
    on: () => use("hand", 115, 10, 130, 179, "lit") + '<path class="play" d="M169 34v30l27-15z"/>',
    games: () => use("card", 40, 66, 54, 68, "lit") + win("").replace(/x="60"/, 'x="130"').replace(/M60 46h240/, "M130 46h170").replace(/width="240"/, 'width="170"').replace(/cx="(76|90|104)"/g, (m, n) => 'cx="' + (Number(n) + 70) + '"') + '<text x="215" y="90">BIRD-DATA</text><text x="215" y="122">ROMS</text><path class="move" d="M180 140h70"/>'
  };
  const ways = {
    keep: [
      [2, "download", "Download birdOS Installer", ["Download it on your computer and open it. Keep your setup code handy."], "installer"],
      [2, "off", "Turn off your handheld", ["Use the power off option, and wait until the screen is dark."]],
      [2, "out", "Remove the SD card", ["It\u2019s in slot TF1. Leave a second card in slot TF2 where it is."]],
      [2, "reader", "Insert it into your computer", ["Use a card reader. If your computer offers to repair or format the card, say no."]],
      [3, "code", "Enter your code", ["The installer prepares your setup automatically."], "code"],
      [3, "review", "Check what will be transferred", ["The installer lists your games and saves, and anything it can\u2019t transfer. Nothing has changed yet."]],
      [3, "write", "Click Install", ["Enter your computer password if asked. The installer backs up your entire card to a file, verifies it, installs birdOS with your games and saves, and checks the card.", "You need as much free space on your computer as the size of your card. Keep the computer on and the card inserted."]],
      [4, "back", "Put the card back", ["The installer has ejected it. Insert it into slot TF1."]],
      [4, "on", "Turn it on and play", ["Your games are under Play.", "To go back to your old system, open the installer with the same card and choose Go back to my old system."], "look"]
    ],
    fresh: [
      [2, "download", "Download birdOS Installer", ["Download it on your computer and open it. Keep your setup code handy."], "installer"],
      [2, "reader", "Insert a new card into your computer", ["Use a card of at least 8 GB in a card reader. Everything on it will be erased."]],
      [3, "code", "Enter your code", ["The installer prepares your setup automatically."], "code"],
      [3, "write", "Click Install", ["If the installer finds games, choose Start fresh. Enter your computer password if asked. It installs birdOS, checks the card and ejects it.", "The installer backs up the card first. If you don\u2019t need anything on it, tick Nothing on this card is needed and click Erase and install. This needs no free space, and it can\u2019t be undone."]],
      [4, "back", "Insert the card into your handheld", ["With the handheld turned off, put the card in slot TF1. Keep your old card somewhere safe."]],
      [4, "on", "Turn it on", ["When you see the menu, it\u2019s ready."], "look"],
      [4, "games", "Add your games", ["Choose Quit, then Shutdown. Put the card in your computer and copy your games into each system\u2019s folder under ROMS on the BIRD-DATA drive. Don\u2019t change the drive called BIRD.", "Eject the card, put it back and turn your handheld on."], "games"]
    ]
  };
  // A testers' build is no release, so the installer can't fetch it: docs/INSTALL.md's way.
  ART.image = () => win('<text x="180" y="92">Writing your card</text><rect x="90" y="110" width="180" height="16" rx="8"/><rect x="90" y="110" width="120" height="16" rx="8" class="lit bar-fill"/>');
  ways.test = [
    [2, "download", "Get your card file", ["On your computer, make the card file and download it. Don\u2019t unzip it."], "card"],
    [2, "reader", "Put a new card in your computer", ["Use a card of at least 8 GB in a card reader. Everything on it will be erased."]],
    [3, "image", "Write the card", ["Open Raspberry Pi Imager. For the device choose No filtering. For the operating system choose Use custom and pick your card file. Then choose your card, Next and Write.", "If it offers to change settings, say no. If your computer offers to repair the card, choose Ignore or Eject. On a Mac, don\u2019t open or change the drive called BIRD."], "imager"],
    [4, "back", "Put the card in your handheld", ["Turn the handheld off. Take out its card and keep it safe. Put the new card in slot TF1 and leave the other slot empty."]],
    [4, "on", "Turn it on", ["The first start takes a little longer. When you see the menu, it\u2019s ready."], "look"],
    ways.fresh[ways.fresh.length - 1]
  ];
  const PHASES = [["configure", "Configure"], ["prepare", "Prepare"], ["install", "Install"], ["play", "Play"]];
  const phaseBar = (now, links) => h("ol", { class: "bar four" }, PHASES.map(([k, name], i) => h("li", { class: "p" + (i + 1) + (i + 1 === now ? " now" : i + 1 < now ? " done" : "") }, links[i] ? h("a", { href: links[i] }, name) : name)));
  let way = "", at_ = 0;
  function drawInstall() {
    const list = B.testing ? ways.test : ways[way], pick = !list, name = B.testing ? "fresh" : way;
    $("install-pick").hidden = !pick; $("install-step").hidden = pick;
    const now = pick ? 2 : list[at_][0];
    $("install-bar").replaceChildren(phaseBar(now, ["#make-review", "#install"]));
    $("install-prev").href = pick ? "#make-ready" : at_ ? "#install-" + name + "-" + at_ : B.testing ? "#make-ready" : "#install";
    const last = !pick && at_ === list.length - 1;
    $("install-next").hidden = pick;
    if (pick) return;
    const [phase, pic, title, texts, extra] = list[at_];
    $("install-next").href = last ? "#" : "#install-" + name + "-" + (at_ + 2);
    $("install-next").textContent = last ? "Done" : "Continue";
    $("install-n").textContent = "Step " + (at_ + 1) + " of " + list.length;
    $("install-title").textContent = title;
    $("install-art").className = "p" + phase;
    $("install-art").innerHTML = '<svg viewBox="0 0 360 200">' + ART[pic]() + "</svg>";
    const more = [];
    if (extra === "installer") more.push(h("p", { class: "acts" }, CONVERTER_URL ? h("a", { class: "btn", href: CONVERTER_URL }, "Download the installer") : btn("get", "Download the installer", e => { e.currentTarget.replaceWith(h("span", null, "Coming soon.")); })), ticket());
    if (extra === "code") more.push(ticket());
    if (extra === "card") more.push(h("p", { class: "acts" }, h("a", { class: "btn", href: "#make-ready" }, "Go to your setup")));
    if (extra === "imager") more.push(h("p", { class: "acts" }, h("a", Object.assign({ class: "btn", href: "https://www.raspberrypi.com/software/" }, ext), "Get Raspberry Pi Imager")));
    // A card with the theme's own first start shows it at once (compose.js).
    const there = B.image && B.image.first && Object.hasOwn(B.image.first.looks, B.S.look);
    if (extra === "look" && B.S.look && B.pkgs[B.S.look] && !there) more.push(h("p", null, "The first time, you\u2019ll see the original menu. " + B.pkgs[B.S.look].name + " appears after you choose Quit, then Shutdown or Restart. That first restart takes longer, so let it finish."));
    if (extra === "games" && B.S.sel.has("nds")) more.push(h("p", null, "DraStic isn\u2019t included. To use your own copy, make a folder named DraStic on BIRD-DATA, next to ROMS, and copy your DraStic files into it."));
    if (extra === "games") more.push(h("p", null, h("a", { href: "#systems" }, "Which folder?"), " ", h("a", { href: "#q-drastic" }, "Nintendo DS"), " ", h("a", { href: "#q-games" }, "Games not showing?")));
    redraw($("install-text"), texts.map((t, i) => h("p", { class: i ? "fine" : "" }, t)), more);
  }

  // ---------- Which place ----------
  const STEPS = [["start", "Preset"], ["look", "Theme"], ["games", "Systems"], ["apps", "Apps"], ["prefs", "Settings"], ["review", "Summary"]];
  // A step with nothing to choose is left out: a card can come without apps or themes.
  const live = () => STEPS.filter(([id]) => !B.image || (id !== "apps" || B.apps().length) && (id !== "look" || B.looks().length));
  function passBy() {
    if (!step || step === "ready" || live().some(s => s[0] === step)) return false;
    location.replace("#make-" + live().find(s => STEPS.findIndex(t => t[0] === s[0]) > STEPS.findIndex(t => t[0] === step))[0]);
    return true;
  }
  // Every name an earlier page had, and where it is now. A question that is gone opens Help.
  const OLD = { home: "", top: "", start: "make-start", plays: "make-games", add: "make-games", parts: "make-games", looks: "make-look", look: "make-look", apps: "make-apps", "home-screen": "make-prefs", language: "make-prefs",
    languages: "make-prefs", "fine-tune": "make-prefs", tiles: "make-prefs", "menu-layout": "make-prefs", build: "make-review", get: "make-review", make: "make-review", summary: "make-review", card: "make-review", share: "make-review", send: "make-ready", source: "make-review",
    converter: "moving", "q-move": "moving", folders: "systems", included: "systems", speed: "q-speed", "update-file": "q-update", making: "roadmap", "good-to-know": "about" };
  const TITLE = document.title;
  let step = "", place_ = "home", reading = "", port = 0;

  function drawBar() {
    const steps = live(), i = steps.findIndex(s => s[0] === step), ready = step === "ready";
    $("progressbar").replaceChildren(...[phaseBar(ready ? 2 : 1, ready ? ["#make-review"] : ["", "#make-ready"]),
      !ready && h("ol", { class: "steps", "aria-label": "Step " + (i + 1) + " of " + steps.length }, steps.map(([id, name], n) => h("li", { class: n === i ? "now" : n < i ? "done" : "" }, h("a", { href: "#make-" + id, "aria-current": n === i ? "step" : false }, name))))].filter(Boolean));
    const prev = ready ? "#make-review" : i ? "#make-" + steps[i - 1][0] : "#setup";
    $("prev").href = prev;
    const next = $("next");
    next.textContent = ready ? "Show me how to install" : step === "review" ? "Get birdOS" : "Continue";
    next.href = ready ? port ? "http://127.0.0.1:" + port + "/" + B.text() : "#install" : step === "review" ? "#make-ready" : "#make-" + steps[i + 1][0];
    if (ready && port) next.textContent = "Back to the installer";
  }
  function show(view) {
    place_ = view;
    ["home", "setup", "make", "install", "read"].forEach(v => { $(v).hidden = v !== view; });
    document.body.dataset.view = view;
    // The one handheld goes where it is shown.
    const slot = document.querySelector('[data-slot="' + view + '"]');
    if (slot && $("console").parentNode !== slot) slot.append($("console"));
    placeFind();
  }
  function read(name) {
    reading = name; step = "";
    show("read");
    all("[data-page]").forEach(a => { a.hidden = a.dataset.page !== name; });
    if (PAGE[name]) PAGE[name]();
    const t = document.querySelector('[data-page="' + name + '"] h1');
    document.title = t.textContent + " \u00B7 " + TITLE;
    t.tabIndex = -1;
    t.focus({ preventScroll: true });
  }
  let homeAt = 0, themesAt = 0;
  window.addEventListener("scroll", () => { if (place_ === "home") homeAt = window.scrollY; if (reading === "themes") themesAt = window.scrollY; }, { passive: true });
  function go(first) {
    let id = location.hash.slice(1);
    try { id = decodeURIComponent(id); } catch (e) { /* as it is */ }
    const before = reading;
    reading = "";
    // A theme's video stops when its page is left.
    all("#one-in video").forEach(v => v.pause());
    document.title = TITLE;
    const from = /(?:^|&)installer=(\d{1,5})(?:&|$)/.exec(id);
    if (from) {
      port = Number(from[1]) % 65536;
      try { sessionStorage.setItem("birdos-installer", port); } catch (e) { /* no storage */ }
      id = id.replace(/(^|&)installer=\d{1,5}/, "").replace(/^&/, "") || "setup";
    }
    if (/=/.test(id)) {
      const hash = "#" + id;
      const fresh = !/^(source|languages|options)=/.test(id) && hash !== B.text();
      if (fresh && !(first && history.state && history.state.c === hash)) B.arrive(hash);
      id = /&to=me\b/.test(hash) ? "make-ready" : "make-review";
      keep({ c: B.text() }, "#" + id);
    }
    // The testers' pages are there only with their link.
    if (!B.testing && (id === "testers" || id === "updates")) id = "";
    const asked = id;
    if (Object.hasOwn(OLD, id)) id = OLD[id];
    const kind = /^looks-([a-z]+)$/.exec(id), one = /^look-([a-z0-9-]+)$/.exec(id), its = /^license-([a-z0-9-]+)$/.exec(id);
    licensed = its && B.isLook(its[1]) && birdLooks.has(its[1]) ? its[1] : "";
    if (its) id = "licenses";
    if (kind) { if (KINDS[kind[1]]) tag = kind[1]; id = "make-look"; }
    const shown = /^theme-([a-z0-9-]+)$/.exec(id);
    if (shown) { one_ = B.isLook(shown[1]) ? shown[1] : ""; id = one_ || shown[1] === "original" ? "theme" : "themes"; }
    if (one) { if (B.isLook(one[1])) wear(one[1]); id = "make-look"; }
    if (/^q-/.test(id) && !document.querySelector('[data-page="' + CSS.escape(id) + '"]')) id = "help";
    const make = /^make-(start|look|games|apps|prefs|review|ready)$/.exec(id), inst = /^install(?:-(keep|fresh)-(\d+))?$/.exec(id);
    const was = place_;
    if (make) {
      step = make[1];
      if (step !== "ready") stored("birdos-step", step);
      $("make").dataset.step = step;
      all("[data-step]", $("make")).forEach(s => { if (s !== $("make")) s.hidden = s.dataset.step !== step; });
      if (passBy()) return;
      show("make"); drawBar(); drawStep(); drawHello();
    } else if (inst) {
      step = "";
      way = inst[1] || "";
      at_ = way ? Math.max(0, Math.min((B.testing ? ways.test : ways[way]).length - 1, Number(inst[2]) - 1)) : 0;
      show("install"); drawInstall();
    } else if (id === "setup") {
      step = "";
      show("setup");
      const last = stored("birdos-step");
      $("begin").href = "#make-" + (last && last !== "start" ? last : "start");
      $("begin").textContent = last && last !== "start" ? "Continue setting up" : "Get started";
    } else if (Object.hasOwn(PAGE, id) || id && document.querySelector('[data-page="' + CSS.escape(id) + '"]')) {
      const at = id === "themes" && before === "theme" ? themesAt : 0;
      read(id);
      window.scrollTo({ top: at, behavior: "instant" });
      const to = asked === "update-file" && $(asked);
      if (to) to.scrollIntoView();
      return;
    } else {
      step = "";
      show("home");
      const to = id && $(id) && $("home").contains($(id)) ? $(id) : null;
      if (to) to.scrollIntoView({ behavior: first || was !== "home" || STILL ? "instant" : "smooth" });
      else window.scrollTo({ top: was === "read" && !first ? homeAt : 0, behavior: "instant" });
      return;
    }
    if (!first || asked !== id) window.scrollTo(0, 0);
    const title = document.querySelector("#" + place_ + " h1:not([hidden])");
    if (!first && title) { const h1 = all("#" + place_ + " h1").find(n => n.offsetParent); if (h1) h1.focus({ preventScroll: true }); }
  }

  function wire() {
    wireConsole(); wireMove();
    $("look-more").addEventListener("click", moreLooks);
    $("look-find").addEventListener("input", drawLooks);
    $("all-find").addEventListener("input", drawThemes);
    NARROW.addEventListener("change", placeFind);
    const dice = e => { const l = B.looks().filter(id => id !== B.S.look); wear(l[Math.floor(Math.random() * l.length)], e); };
    $("dice").addEventListener("click", dice);
    $("home-dice").addEventListener("click", dice);
    $("tiles-reset").addEventListener("click", () => { B.S.tiles = B.catalog.menu.tiles.slice(); B.changed(); });
    $("build-name").addEventListener("input", () => B.rename($("build-name").value));
    $("card-size").addEventListener("change", drawReview);
    $("share-link").addEventListener("focus", () => $("share-link").select());
    $("sys-find").addEventListener("input", drawSystems);
    $("back").addEventListener("click", e => { if (history.state && history.state.inside) { e.preventDefault(); history.back(); } });
    window.addEventListener("hashchange", () => { if (KEY.test(location.hash)) { location.reload(); return; } go(false); keep({ inside: true }); });
  }
  function marks() {
    const real = B.real();
    all("[data-out]").forEach(e => { e.hidden = !real || !!B.testing; });
    all("[data-public]").forEach(e => { e.hidden = !!B.testing; });
    all("[data-testers]").forEach(e => { e.hidden = !B.testing; });
    all("[data-converter]").forEach(a => { a.hidden = !CONVERTER_URL; if (CONVERTER_URL) a.href = CONVERTER_URL; });
    if (real) $("soon").hidden = true;
    if (B.testing || testFailed) {
      const leave = h("button", { type: "button", class: "linkish", onclick: () => { birdBuild.stored(TESTERS, null); location.reload(); } }, "Leave test mode");
      $("soon").replaceChildren(h("p", null, B.testing ? "Development build " + B.testing + " for testers. Expect faults. Please don\u2019t share your link. " : "This test link doesn\u2019t work any more. ", leave,
        B.testing ? [" \u00B7 ", h("a", { href: "#testers" }, "Testers\u2019 guide"), " \u00B7 ", h("a", { href: "#updates" }, "Updates"), ...(sourceApart ? [] : [" \u00B7 ", sourceButton()])] : []));
      $("soon").setAttribute("aria-label", "Development build");
      $("soon").hidden = false;
    }
  }
  $("soon-close").addEventListener("click", () => { $("soon").hidden = true; stored("birdos-soon", "closed"); keep({ shut: true }); });
  all("[data-discord]").forEach(a => { a.href = DISCORD_URL; });
  all('a[href^="http"], a[href="credits.txt"]').forEach(a => Object.assign(a, ext));
  all("[data-form]").forEach(a => {
    const set = () => {
      const q = new URLSearchParams({ template: a.dataset.form });
      if (B) { q.set("config", B.link()); if (B.real()) q.set("release", version()); }
      a.href = REPO + "/issues/new?" + q;
    };
    ["pointerdown", "focus", "click"].forEach(ev => a.addEventListener(ev, set));
  });
  $("film").replaceChildren(FILM_URL ? h("a", Object.assign({ href: FILM_URL }, ext), "Watch them side by side") : "A video comparing birdOS with other systems on the same handheld is coming.");
  try { history.scrollRestoration = "manual"; } catch (e) { /* the browser decides */ }
  try { port = Number(sessionStorage.getItem("birdos-installer")) || 0; } catch (e) { /* no storage */ }

  // ---------- Start ----------
  let menuData, codes;
  const getJSON = u => fetch(u).then(r => { if (!r.ok) throw new Error(u); return r.json(); });
  Promise.all([getJSON("catalog.json"), getJSON("apps.json").catch(() => ({})), getJSON("menu-data.json"), birdMenu.load("backdrop.png"), birdMenu.load("menu.png"), birdLooks.made(), getJSON("codes.json").catch(() => null), testBuild()]).then(got => {
    B = birdBuild.make(got[0], got[1]);
    menuData = got[2]; codes = got[6]; art = { backdrop: got[3], shot: got[4] };
    if (got[7]) {
      B.offer.download = { release: got[7].release, sha256: got[7].sha256 };
      B.testing = got[7].label;
      sourceName = got[7].source;
      sourceApart = !!got[7].apart;
    }
    return B.real() ? getImage() : null;
  }).then(() => {
    B.start();
    menu = birdMenu.make(menuData, art, t => { said = t; });
    menu.tiles(t => { B.S.tiles = t; B.changed(); });
    show("home");
    screen = birdScreen.make($("screen"), menu, id => B.look(id), m => { mode = m; drawSays(); },
      name => { said = name ? name + " opens on the handheld, not here." : "That works on the handheld, not here."; drawSays(); $("says-sr").textContent = said; });
    B.on(() => { draw(); if (step && !passBy()) drawBar(); });
    marks();
    wire();
    menu.set(B.menuState()); worn = B.S.look; screen.show(worn); repaint();
    go(true);
    document.body.classList.add("ready");
  }).catch(e => {
    $("keep").hidden = false;
    $("screen").replaceChildren(h("button", { type: "button", class: "btn", onclick: () => location.reload() }, "Try again"));
    document.body.classList.add("ready");
    if (window.console) console.error(e);
  });
})();

