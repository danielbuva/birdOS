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
  // Restart to menu, in milliseconds (site/CLAIMS.md, Numbers).
  const RESTART = 1056;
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
      text.replaceChildren(said || "It works. Press the buttons, or the screen.");
      note.replaceChildren();
      return;
    }
    // One line. What a press did takes its place for as long as it holds.
    const line = mode === "clip" ? "A recording. " + (STILL ? "A plays it." : "A pauses it.") : said || l.about.replace(/\.+$/, "") + ".";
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
  // On a phone the lid stays while the looks go by, and its buttons are out of sight.
  const away = () => $("base").getBoundingClientRect().bottom < $("lid").getBoundingClientRect().bottom + 60;
  const toTop = () => window.scrollTo({ top: 0, behavior: STILL ? "auto" : "smooth" });
  function wireConsole() {
    const KEYS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right", Enter: "a", " ": "a", Backspace: "b", Escape: "b", x: "x", y: "y", l: "l1", r: "r1" };
    const box = $("screen");
    ["keydown", "keyup"].forEach(ev => box.addEventListener(ev, e => {
      const key = KEYS[e.key], down = ev === "keydown";
      if (!key || e.altKey || e.ctrlKey || e.metaKey || down && e.repeat && (key === "a" || key === "b")) return;
      const b = document.querySelector('[data-key="' + key + '"]');
      if (b) b.classList.toggle("down", down);
      press(key, down);
      e.preventDefault();
    }));
    // Out of sight of its buttons, the lid says so and all of it goes back up to them, with the strip above it.
    const pinned = () => { $("up").hidden = !away(); };
    window.addEventListener("scroll", pinned, { passive: true });
    window.addEventListener("resize", pinned);
    pinned();
    $("lid").addEventListener("click", () => { if (away()) toTop(); });
    box.addEventListener("click", e => {
      if (away()) return;
      const r = box.getBoundingClientRect();
      if (said) { said = ""; drawSays(); }
      screen.tap((e.clientX - r.left) * 720 / r.width, (e.clientY - r.top) * 480 / r.height);
      if (mode === "menu") { drawSays(); $("says-sr").textContent = menu.says(); }
    });
    // A button answers when it goes down. Held, a direction repeats.
    all("[data-key]").forEach(b => {
      // "down": told the screen. "wait": a finger is there, and may still turn out to be scrolling the page.
      let timer = 0, state = "", from = 0;
      const name = b.dataset.key;
      const down = () => {
        clearTimeout(timer);
        state = "down";
        press(name, true);
        if (mode === "menu" && /^(up|down|left|right)$/.test(name)) { const again = () => { press(name, true); timer = setTimeout(again, 110); }; timer = setTimeout(again, 380); }
      };
      const up = () => { clearTimeout(timer); b.classList.remove("down"); if (state === "down") { state = ""; press(name, false); } state = ""; };
      b.addEventListener("pointerdown", e => {
        if (e.button) return;
        up();
        b.classList.add("down");
        try { b.setPointerCapture(e.pointerId); } catch (x) { /* it left already */ }
        if (e.pointerType !== "touch") { down(); return; }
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
      b.addEventListener("contextmenu", e => e.preventDefault());
      // From the keyboard or a screen reader there is only a click.
      b.addEventListener("click", e => { if (e.detail === 0) { press(name, true); press(name, false); } });
    });
  }

  // ---------- Looks ----------
  const FIRST = ["weaver", "gannet", "tumbler", "finch", "courser", "nuthatch", "nightingale", "condor", "roadrunner", "kingfisher", "goshawk", "bowerbird", "magpie", "birdcube", "jay", "waxwing", "shrike", "cockatoo", "wheelbird"];
  const TAGS = [["dark", "Dark"], ["light", "Light"], ["calm", "Calm"], ["old", "Retro"], ["big", "Big"], ["kids", "For children"]];
  const KINDS = { places: "Places and nature", tiles: "Tiles and grids", cards: "Cards and covers", tech: "Old tech", lists: "Clear lists", friends: "Characters" };
  const STEP = 12;
  let few = 7, tag = "";
  const hasTag = (id, t) => KINDS[t] ? B.look(id).kind === t : t === "kids" ? parseInt(B.look(id).ages, 10) < 13 : (B.look(id).tags || []).includes(t);
  const front = id => (FIRST.indexOf(id) + 1 || 99);
  const sorted = () => B.looks().sort((a, b) => front(a) - front(b) || B.pkgs[a].name.localeCompare(B.pkgs[b].name));
  function lookWords(id) {
    const l = B.look(id);
    return [B.pkgs[id].name, id, l.about, l.like, KINDS[l.kind], l.words, TAGS.filter(t => hasTag(id, t[0])).map(t => t[1]).join(" "), l.moves ? "moving" : "still"].join(" ").toLowerCase();
  }
  // A tile is made once, so its picture doesn't blink when a choice changes.
  const tiles = {};
  function kept(k, on, make) { const t = tiles[k] = tiles[k] || make(); t.setAttribute("aria-pressed", String(on)); return t; }
  // Picked with a mouse, a look has the keyboard at once.
  function wear(id, e) {
    if (e && e.detail && matchMedia("(hover: hover)").matches) $("screen").focus({ preventScroll: true });
    if (!B.wear(id)) { said = "Too many apps for this theme. Take one off first."; drawSays(); }
  }
  function drawLooks() {
    const q = $("look-find").value.trim().toLowerCase(), open = !$("find").hidden;
    const list = sorted().filter(id => (!tag || hasTag(id, tag)) && q.split(/\s+/).every(w => lookWords(id).includes(w)));
    const asked = q || tag, on = B.S.look, shown = list.slice(0, asked ? undefined : few);
    // The one that is on is always among them.
    if (on && !asked && !shown.includes(on) && B.isLook(on)) shown.splice(-1, 1, on);
    const tile = (id, name, src) => kept("l-" + id, on === id, () => h("button", { type: "button", class: "tile", "data-k": "l-" + id, onclick: e => wear(id, e) },
      h("img", { src, alt: "", width: 360, height: 240, loading: "lazy" }), h("span", null, name), id && B.look(id).art && h("small", null, "Art: " + B.look(id).art)));
    redraw($("look-tiles"), !asked && tile("", "Original", "menu.png"), shown.map(id => tile(id, B.pkgs[id].name, B.look(id).picture)),
      !list.length && h("p", null, "No theme like that. ", h("a", Object.assign({ href: DISCORD_URL }, ext), "Ask for it")));
    $("look-more").hidden = asked || few >= list.length;
    $("look-more").textContent = open ? "More" : "All " + (B.looks().length + 1);
    redraw($("look-tags"), TAGS.concat(KINDS[tag] ? [[tag, KINDS[tag]]] : []).map(t => h("button", { type: "button", class: "chip", "data-k": "t-" + t[0], "aria-pressed": String(tag === t[0]), onclick: () => { tag = tag === t[0] ? "" : t[0]; drawLooks(); } }, t[1])));
  }
  function moreLooks() {
    const from = $("look-tiles").children.length;
    $("find").hidden = false;
    few += STEP;
    drawLooks();
    const next = $("look-tiles").children[from];
    if (next) next.focus({ preventScroll: true });
  }

  // ---------- What it plays ----------
  const LINES = { "ultra-minimal": "The classics, music and video", standard: "Also PSP, DS, arcade, ports and books", full: "Also point-and-click adventures", custom: "Pick one by one" };
  const DESC = { books: "EPUB and PDF", arcade: "Neo Geo, CPS, MAME and more", psp: "With PPSSPP", nds: "Add your own DraStic", portmaster: "PC games made to fit. Needs Wi-Fi", "port-compat": "Some need it: Shovel Knight, Super Meat Boy, Iconoclasts", scummvm: "Point-and-click adventures",
    "scummvm-cjk": "Letters for games in these languages", "scummvm-ultima": "For five of the Ultima games" };
  const NAMES = { books: "Books", portmaster: "Ports", "scummvm-cjk": "Japanese, Chinese, Korean", "scummvm-ultima": "Ultima" };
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
  function drawPlays() {
    const now = B.chosen(), ids = B.catalog.presets.map(p => p.id).concat("custom"), mine = B.mySystems();
    count(mine.length);
    redraw($("choices"), ids.map(id => h("button", { type: "button", class: "choice", "data-k": "p-" + id, "aria-pressed": String(now === id), onclick: () => B.choose(id) }, h("b", null, id === "custom" ? "Custom" : B.presetName(id)), h("span", null, LINES[id] || ""))));
    $("extras").hidden = now !== "custom";
    $("see-all").hidden = now === "custom";
    if (now !== "custom") return;
    const one = o => toggle("x-" + o.id, NAMES[o.id] || o.name, DESC[o.id] || o.desc || "", B.S.sel.has(o.id), on => B.part(o.id, on), B.UNDER[o.id]);
    const how = o => o.id === "nds" && h("p", { class: "fine how" }, h("a", { href: "#q-drastic" }, "How to add DraStic"));
    // The small emulators are on every card: ticked, with nothing to press. "included" is for who can't see the tick.
    const all = B.catalog.emulators || [], mark = name => h("li", null, name, h("span", { class: "sr" }, ", included"));
    const marks = names => h("ul", { class: "included", "aria-label": "Included" }, names.map(mark));
    const front = Object.keys(FRONT).filter(id => all.some(e => e.id === id)).map(id => FRONT[id]);
    const rest = all.filter(e => !FRONT[e.id]).map(e => e.name).sort((a, b) => a.localeCompare(b));
    redraw($("extras"), B.catalog.options.filter(o => !B.UNDER[o.id] || B.S.sel.has(B.UNDER[o.id]) || B.S.sel.has(o.id)).flatMap(o => [one(o), how(o)]),
      all.length && h("div", { id: "included" }, marks(front),
        h("details", { class: "included-more", open: moreOpen, ontoggle: e => { moreOpen = e.target.open; } },
          h("summary", { "data-k": "more-included", "aria-label": rest.length + " more included" }, h("span", null, "+" + rest.length), h("span", null, "\u2212" + rest.length)),
          marks(rest))));
  }

  // ---------- A little more ----------
  const START = ["photos", "playtime", "radio", "scraper", "clock", "file-transfer"];
  let allApps = false;
  function drawMore() {
    const S = B.S, mine = B.myApps(), ids = B.apps(), good = START.filter(id => ids.includes(id) && B.pkgs[id].picture);
    $("apps-is").textContent = mine.length ? mine.length < 3 ? words(mine.map(id => B.pkgs[id].name)) : mine.length + " picked" : "None yet";
    const set = (id, on) => { const ok = B.app(id, on); $("app-warn").textContent = ok ? "" : "That is as many as one card holds. Take one off first."; if (!ok) drawMore(); };
    redraw($("app-tiles"), good.map(id => kept("a-" + id, S.apps.has(id), () => h("button", { type: "button", class: "tile", "data-k": "a-" + id, onclick: () => set(id, !B.S.apps.has(id)) },
      h("img", { src: B.pkgs[id].picture, alt: "", width: 720, height: 480, loading: "lazy" }), h("span", null, B.pkgs[id].name), h("small", null, B.pkgs[id].about)))));
    const rest = ids.filter(id => !good.includes(id)).sort((a, b) => B.pkgs[a].name.localeCompare(B.pkgs[b].name));
    redraw($("app-rest"), (allApps ? rest : rest.filter(id => S.apps.has(id))).map(id => toggle("a-" + id, B.pkgs[id].name, B.pkgs[id].about + (B.pkgs[id].needs.includes("wifi") ? ". Uses Wi-Fi" : ""), S.apps.has(id), on => set(id, on))));
    $("app-more").hidden = allApps || !rest.length;
    $("app-more").textContent = "All " + ids.length + " apps";

    const roots = new Set(mine.flatMap(id => B.pkgs[id].roots)), root = id => B.catalog.menu.roots.find(r => r.id === id).name;
    $("home").hidden = !B.offer.parts.menu;
    $("home-is").textContent = B.usual() ? "Usual order" : root(S.tiles[0]) + " first";
    $("tiles-reset").hidden = B.usual();
    // Every place there is. The first ones are on the home screen, the rest are not.
    const many = S.tiles.length, all = S.tiles.concat(B.catalog.menu.roots.map(r => r.id).filter(id => !S.tiles.includes(id)));
    redraw($("tiles"), all.map((id, i) => h("li", { class: i < many ? "" : "off" },
      h("span", { class: "grip", "aria-hidden": "true", onpointerdown: e => drag(e, all, i) }),
      h("span", { class: "what" }, h("b", null, root(id)), h("small", null, i >= many ? "Not shown" : ["create", "tools"].includes(id) && !roots.has(id) ? "Empty" : "")),
      h("button", { type: "button", "data-k": "u-" + id, "aria-label": root(id) + " up", disabled: !i || i > many, onclick: () => place(all, i, i - 1) }, "\u2191"),
      h("button", { type: "button", "data-k": "d-" + id, "aria-label": root(id) + " down", disabled: i >= many || i === many - 1 && (all.length === many || B.catalog.menu.fixed.includes(id)), onclick: () => place(all, i, i + 1) }, "\u2193"))));

    const can = B.tongues();
    $("language").hidden = !can.length;
    $("language-is").textContent = B.tongue(S.start);
    redraw($("tongues"), [""].concat(can).map(c => h("button", { type: "button", class: "choice", "data-k": "s-" + c, lang: c || "en", "aria-pressed": String(S.start === c), onclick: () => B.speak(c) }, h("b", null, B.tongue(c)))));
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
  // One group at a time. What was pressed stays under the finger when a long one above it closes.
  function wireFolds() {
    const folds = all(".folds > details");
    folds.forEach(d => d.firstElementChild.addEventListener("click", e => {
      if (d.open) return;
      e.preventDefault();
      const was = d.getBoundingClientRect().top;
      folds.forEach(o => { o.open = o === d; });
      window.scrollBy({ top: d.getBoundingClientRect().top - was, behavior: "instant" });
    }));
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
    const failed = () => { $("build-warn").textContent = "This browser didn't allow it. A screenshot works too."; };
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
    try { p = navigator.share({ title: buildName(), text: "My handheld. Open it, change it, make it yours.", url: B.link() }); } catch (e) { p = Promise.reject(e); }
    p.catch(e => { if (e.name !== "AbortError") copy(from, B.link()); });
  }

  // Making the card file. The parts and their checks are compose.js's.
  const job = { state: "ready", done: 0, total: 1, of: "", url: "", why: "" };
  let imageProblem = "";
  const notYet = id => !!B.image && !(B.image.apps && B.image.apps[id]);
  function cannot() {
    if (typeof CompressionStream !== "function" || !(window.crypto && crypto.subtle)) return "This browser can't make the card file. Use a current Chrome, Edge, Firefox or Safari.";
    if (!B.image) return imageProblem || "The card's parts aren't available right now.";
    return room() < 0 ? "Too big for the card size you picked, below." : "";
  }
  function getImage() {
    imageProblem = "";
    const { offer, catalog } = B, hex = buf => Array.from(new Uint8Array(buf), b => b.toString(16).padStart(2, "0")).join("");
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
      B.image = plan;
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
    const S = B.S, image = B.image, packs = B.parts(), apps = [...S.apps].filter(id => image.apps && image.apps[id] && B.pkgs[id]).sort();
    const texts = { choices: birdPlans.choiceFile(Object.keys(image.packs), packs, B.hidden()), tiles: S.tiles.join(" ") + "\n" };
    if (image.languages) texts.language = S.start;
    if (image.apps) texts.list = birdCompose.apps(image, apps);
    if (image.look) texts.look = apps.includes(S.look) ? S.look : "";
    const chosen = packs.concat(apps.map(id => "app:" + id), image.languages ? [...S.langs].map(c => "lang:" + c) : []);
    return birdCompose.compose(image, chosen, texts, file => getPart(file, 2), (done, total) => { job.done = done; job.total = total; drawJob(); });
  }
  const keepOpen = e => { e.preventDefault(); e.returnValue = ""; };
  function makeCard() {
    if (!B.real() || cannot() || job.state === "making") return;
    if (job.url) URL.revokeObjectURL(job.url);
    Object.assign(job, { state: "making", done: 0, total: B.total().file, of: B.text(), url: "", cancelled: false });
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
    $("progress").value = job.total ? job.done / job.total : 0;
    if (job.state === "making") $("build-fine").textContent = size(job.done) + " of " + size(job.total) + ". Keep this page open.";
  }

  const room = () => B.room(Number($("card-size").value));
  function drawBuild() {
    const S = B.S, real = B.real(), acts = [], fine = [], warn = $("build-warn");
    const btn = (k, label, run, quiet) => h("button", { type: "button", class: "btn" + (quiet ? " quiet" : ""), "data-k": k, onclick: run }, label);
    // Both words are in the button from the start, so nothing moves when they change.
    const twice = label => h("span", { class: "twice" }, h("span", null, label), h("span", null, "Link copied"));
    const about = size(B.total().file);
    warn.textContent = "";
    $("build-title").textContent = B.guest ? "Theirs" : "Yours";
    document.querySelector(".name").hidden = B.guest;
    if (document.activeElement !== $("build-name")) $("build-name").value = S.name;
    $("link-row").hidden = true;
    // The one place that says it with the notice closed.
    if (!real) fine.push("Not out yet. Most of it has only run on computers. ", h("a", { href: "#q-experimental" }, "What we've tried"), " ", h("a", Object.assign({ href: DISCORD_URL }, ext), "Tell me when"));
    if (B.guest) acts.push(btn("keep", "Make it mine", B.changed));
    else if (!real) {
      acts.push(btn("share", twice("Share it"), e => share(e.currentTarget)));
      acts.push(PHONE ? btn("send", twice("Send to my computer"), e => send(e.currentTarget), true) : btn("save", "Save the picture", savePicture, true));
    } else {
      const no = cannot(), stale = job.state === "done" && job.of !== B.text();
      if (job.state === "making") acts.push(btn("stop", "Cancel", () => { job.cancelled = true; }, true));
      else if (job.state === "done" && !stale) {
        acts.push(h("a", { class: "btn", "data-k": "get", href: job.url, download: "birdOS-" + B.offer.version + ".img.gz", onclick: () => window.removeEventListener("beforeunload", keepOpen) }, "Download my card"));
        fine.push("Then ", h("a", { href: "#install" }, "put it on a card"), ".");
      } else {
        if (job.state === "failed") warn.textContent = job.why + " Your choices are kept.";
        if (no) { warn.textContent = no; acts.push(btn("again", "Look again", () => getImage().then(() => { B.refresh(); draw(); }))); }
        else if (PHONE) acts.push(btn("send", twice("Send to my computer"), e => send(e.currentTarget)), btn("make", "Make it here", makeCard, true));
        else acts.push(btn("make", stale ? "Make it again" : "Make my card", makeCard));
        const out = [...S.apps].filter(id => B.pkgs[id] && notYet(id)).map(id => B.pkgs[id].name);
        if (!no) fine.push(h("a", { href: "#q-experimental" }, "What we've tried"), " One file, " + about + "." + (out.length ? " Not in this release yet: " + words(out) + "." : ""));
      }
      if (job.state !== "making") acts.push(btn("share", twice("Share it"), e => share(e.currentTarget), true));
    }
    redraw($("build-acts"), acts);
    $("build-fine").replaceChildren(...fine);
    drawJob();
    // What is in it, one tap away.
    const others = B.myLooks().filter(id => id !== S.look).map(id => B.pkgs[id].name), n = B.hidden().length;
    const have = B.myExtras().filter(id => !B.UNDER[id]);
    const row = (what, says, to) => [h("dt", null, what), h("dd", null, says, to && " ", to && h("a", { href: "#" + to }, "Change"))];
    $("what-list").replaceChildren(...[row("Theme", (S.look ? B.pkgs[S.look].name : "Original") + (others.length ? ", and " + words(others) : ""), "looks"),
      row("Plays", plural(B.mySystems().length, "system") + ", music and video" + (have.length ? ". With " + words(have.map(id => NAMES[id] || B.byId[id].name)) : ""), "plays"),
      row("Apps", words(B.myApps().map(id => B.pkgs[id].name)) || "None", "apps"),
      row("Home", (B.usual() ? "Usual order" : "Your order") + (n ? ", " + plural(n, "menu entry").replace("entrys", "entries") + " hidden" : ""), "home-screen"),
      row("Language", B.tongue(S.start), "language"),
      row("Size", (B.image ? "" : "About ") + about + (!B.image && S.apps.size ? ", and a little for themes and apps" : ""))].flat());
    if (n) $("what-list").append(h("dd", null, h("button", { type: "button", class: "linkish", onclick: () => { S.hide.clear(); B.changed(); } }, "Show hidden entries again")));
    const left = room();
    $("room").textContent = left < 0 ? "Too big by " + size(-left) + "." : "leaves about " + (left / 1e9).toFixed(left < 1e11 ? 1 : 0) + " GB. Keep " + (B.updateRoom() / 1e9).toFixed(1) + " GB free for updates.";
  }
  // The phone's own way to send a link, to oneself.
  function send(from) {
    const link = B.link() + "&to=me";
    if (!navigator.share) { copy(from, link); return; }
    navigator.share({ title: buildName(), url: link }).catch(e => { if (e.name !== "AbortError") copy(from, link); });
  }
  function drawHello() {
    $("hello").textContent = B.guest ? B.S.name || "Somebody made you this" : HELLO;
    const back = B.before(), box = $("guest");
    box.hidden = !B.guest;
    if (B.guest) redraw(box, h("p", null, "Sent to you. Change anything and it's yours."), h("p", { class: "acts" }, h("button", { type: "button", class: "btn", "data-k": "mine", onclick: B.changed }, "Make it mine"),
      back && h("button", { type: "button", class: "btn quiet", "data-k": "back", onclick: B.goBack }, "Back to my own")));
    else if (B.gone) { box.hidden = false; redraw(box, h("p", null, plural(B.gone, "choice") + " in that link " + (B.gone === 1 ? "isn't" : "aren't") + " here any more.")); }
  }
  const HELLO = $("hello").textContent;

  // Everything that shows a choice, after one changed.
  let worn = null;
  function draw() {
    menu.set(B.menuState());
    if (worn !== B.S.look) { worn = B.S.look; said = ""; screen.show(worn); repaint(); }
    drawHello(); drawLooks(); drawPlays(); drawMore(); drawPoster(); drawBuild();
    // The card's list can arrive after the text is open.
    if (reading === "q-update") drawUpdate();
  }

  // ---------- Bring your games ----------
  function wireMove() {
    const from = ["muOS", "Knulli", "ROCKNIX", "Anbernic\u2019s own"], box = $("cards");
    let turn = 0;
    const go = name => {
      $("old-card").textContent = name.replace("\u2019s own", "");
      redraw($("from"), from.map(n => h("button", { type: "button", class: "chip", "data-k": n, "aria-pressed": String(n === name), onclick: () => go(n) }, n)));
      const mine = ++turn;
      box.classList.remove("moved");
      setTimeout(() => { if (mine === turn) box.classList.add("moved"); }, STILL ? 0 : 700);
    };
    go(from[0]);
    box.classList.remove("moved"); turn++;
    seen(box, () => go(from[0]));
  }
  function seen(box, run) {
    const o = new IntersectionObserver(all => { if (all.some(e => e.isIntersecting)) { o.disconnect(); run(); } }, { threshold: .6 });
    o.observe(box);
  }

  // ---------- Restart it ----------
  function wireSpeed() {
    const x = $("race").getContext("2d"), clock = $("clock"), b = $("restart"), m = birdMenu.make(menuData, art, () => {});
    // The time was measured with the original menu, so that is what comes up, whatever look is on.
    const on = () => { m.set(B.menuState()); m.go(""); x.drawImage(m.canvas, 0, 0); };
    on();
    const run = () => {
      if (b.disabled) return;
      b.disabled = true;
      x.fillStyle = "#000"; x.fillRect(0, 0, 720, 480);
      const from = performance.now();
      const tick = () => {
        const t = performance.now() - from;
        clock.textContent = (Math.min(t, RESTART) / 1000).toFixed(2);
        if (t < RESTART) { requestAnimationFrame(tick); return; }
        on();
        b.disabled = false;
        b.focus({ preventScroll: true });
      };
      requestAnimationFrame(tick);
    };
    clock.textContent = (RESTART / 1000).toFixed(2);
    b.addEventListener("click", run);
  }

  // ---------- Short texts ----------
  const MAKERS = [["Nintendo", "fc snes n64 gb gbc gba nds gw sgb vb pokemini"], ["Sega", "md ms gg 32x segacd saturn dreamcast segapico sg1000"], ["Atari", "a2600 a5200 a7800 lynx atari800 atarist"], ["NEC", "pce pcecd supergrafx"],
    ["SNK", "neogeo neocd ngp"], ["Arcade", "mame fbneo cps1 cps2 cps3 atomiswave naomi hbmame"], ["Other consoles and handhelds", "coleco intv odyssey2 channelf vectrex ws supervision megaduck arduboy uzebox"],
    ["Home computers", "amiga c64 cpc dos msx x68000 zx81 zxs"], ["Small made-up consoles", "pico tic80 wasm4 vircon32 chip8"], ["Games and engines", "doom quake cavestory scummvm easyrpg openbor portmaster"]];
  const SYS_NAMES = { "sys-atarist": "Atari ST", "sys-easyrpg": "RPG Maker", "sys-scummvm": "ScummVM", "sys-supergrafx": "SuperGrafx", "sys-wasm4": "WASM-4", "sys-zx81": "ZX81", psp: "PSP", nds: "Nintendo DS" };
  // What a person has to know before copying a game, in place of the catalog's words for builders.
  const SYS_SAYS = { "sys-amiga": "Most games need a Kickstart ROM.", "sys-atarist": "Needs a TOS ROM. The free EmuTOS works as one.", "sys-cavestory": "Copy the free game's folder here, with Doukutsu.exe in it.", "sys-doom": "Copy a WAD file here, for example the free Freedoom.",
    "sys-easyrpg": "For RPG Maker 2000 and 2003 games, one file for each game.", "sys-neocd": "Needs the Neo Geo CD BIOS, in the folder neocd.", "sys-ps": "Works without a BIOS. A real one is optional.", "sys-quake": "Copy the game's id1 folder here.",
    "sys-saturn": "Most Saturn games are too heavy for this handheld. Some 2D games are playable, 3D ones mostly are not.", "sys-segacd": "Needs a Sega CD BIOS for each region you play.", "sys-sgb": "Game Boy games with the border and colors they bring.", "sys-vb": "In red and black, as on the original.",
    "sys-j2me": "One .jar file for each game.", "sys-daphne": "You bring each game's own files, in the usual Daphne folders (roms, vldp, framefile). Some recorded arcade sounds are left out.", "sys-apple2": "You bring three Apple II ROM files: Apple2e_Enhanced.rom, Apple2e_Enhanced_Video.rom and DISK2.rom, in bios/apple2.", "sys-3do": "Only some games run well. You bring the 3DO BIOS.", "sys-wolf": "Your own copy of Wolfenstein 3D or Spear of Destiny, each in a folder of its own. The free shareware episode works too.", "sys-outrun": "Your own Out Run arcade ROM files, in a folder of their own.", "sys-onscripter": "One folder for each game, with a font named default.ttf in it.", "sys-pc88": "You bring the computer's ROM files, in the folder quasi88.", "sys-pc98": "You bring the computer's ROM and font files, in the folder np2kai.",
    psp: "", nds: "Needs your own DraStic, which is not included.", portmaster: "PC games that people have made fit. Getting them needs Wi-Fi." };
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
    $("sys-count").replaceChildren(...(q ? [list.length ? plural(list.length, "system") : not ? not + " is not supported." : "Nothing here is called \u201c" + q0.trim() + "\u201d. ", !list.length && !not && h("a", Object.assign({ href: DISCORD_URL }, ext), "Ask for it")]
      : [systems.length + " in all. We have played " + systems.filter(o => B.tried(o.id)).length + " on a real console, marked with a dot. ", h("a", { href: "#q-experimental" }, "And the others?")]).filter(Boolean));
    const item = o => h("details", { class: "sys" + (B.tried(o.id) ? " tried" : ""), open: q !== "" && list.length < 4 }, h("summary", null, sysName(o), B.tried(o.id) && h("span", { class: "sr" }, ", played by us")), h("div", null,
      h("p", null, "Games go in ", h("code", null, "ROMS/" + o.folder), (o.types || []).length > 0 && ", as " + words(o.types), "."),
      (SYS_SAYS[o.id] || !(o.id in SYS_SAYS) && !/^(RetroArch .* core|Standalone \w+)\.$/.test(o.desc) && o.desc) && h("p", null, SYS_SAYS[o.id] || o.desc),
      o.bios.length > 0 && h("p", null, "BIOS file: ", h("code", null, o.bios.join(", "))),
      part[o.id] && h("p", null, "An extra, not in every build. ", h("a", { href: "#parts" }, "Add " + part[o.id].name.replace(/ \(.*/, "")))));
    const known = MAKERS.map(m => [m[0], m[1].split(" ").map(i => list.find(o => o.id === "sys-" + i || o.id === i)).filter(Boolean)]), had = known.flatMap(m => m[1]);
    $("sys-list").replaceChildren(...known.concat([["More", list.filter(o => !had.includes(o))]]).filter(m => m[1].length).map(m => h("section", null, h("h2", null, m[0]), m[1].map(item))));
  }
  function drawTried() {
    const yes = B.systems.filter(o => B.tried(o.id)), no = B.systems.filter(o => !B.tried(o.id)), names = l => words(l.map(sysName).sort((a, b) => a.localeCompare(b))) + ".", pk = ids => words(ids.map(id => B.pkgs[id].name).sort((a, b) => a.localeCompare(b))) + ".";
    $("exp-counts").textContent = "We play " + yes.length + " of the " + B.systems.length + " systems on our own consoles, and the menu, music, films and books. " + words([plural(no.length, "system"), plural(B.looks().length, "theme"), plural(B.apps().length, "app")]) + " are waiting for their first players.";
    const more = (name, says) => h("details", { class: "sys" }, h("summary", null, name), h("p", null, says));
    $("exp-lists").replaceChildren(more("Played by us", names(yes)), more("Systems nobody has tried", names(no)), more("Themes nobody has tried", pk(B.looks())), more("Apps nobody has tried", pk(B.apps())));
  }
  // What a look on this page is made of: #licenses for all, #license-weaver for one.
  let licensed = "";
  const LICENSE = file => { const n = file.replace(/\.txt$/, ""), f = /^(?:OFL-(.+)|(.+)-OFL)$/.exec(n); return f ? "The font " + (f[1] || f[2]).replace(/-/g, " ") + ", OFL" : n; };
  function drawLicenses() {
    const id = licensed, l = id && B.look(id);
    $("licenses-title").textContent = id ? "About " + B.pkgs[id].name : "Themes on this page";
    const link = (name, href) => h("li", null, h("a", Object.assign({ href }, ext), name));
    $("licenses-in").replaceChildren(h("p", null, (id ? "This is" : "The themes here are") + " the real menu, running in your browser and not on a console. " + (B.real() ? "" : "No theme but the original has run on a real console yet. ") + "The games are made up. There is no sound, games and apps don't open, and your home order and language don't show."),
      ...id ? [l.art && h("h2", null, "Art"), l.art && h("p", null, h("a", Object.assign({ href: l.art_url }, ext), l.art)),
        h("h2", null, "Licenses"), h("ul", { class: "list" }, birdLooks.licenses(id).map(f => link(LICENSE(f.file), f.url))),
        h("h2", null, "Source"), h("ul", { class: "list" }, link("The menu", birdLooks.source("launcher")), link("This theme", birdLooks.source("apps/" + id)), link("How it is made for a page", birdLooks.source("tools/look-web"))),
        h("p", null, h("a", { href: "#licenses" }, "The other themes"))].filter(Boolean)
      : [h("ul", { class: "list" }, birdLooks.looks().filter(B.isLook).sort((a, b) => B.pkgs[a].name.localeCompare(B.pkgs[b].name)).map(i => h("li", null, h("a", { href: "#license-" + i }, B.pkgs[i].name))))]);
  }
  // An update by copying: the update file, and a new version of each theme on the card (docs/ONE_BUILD_UPDATE.md).
  let updateThemes = null;
  function drawUpdate() {
    // Art Book Next's art may not be passed on, so it has no file.
    const given = id => B.isLook(id) && id !== "artbook" && !B.look(id).off, name = id => B.pkgs[id].name;
    const mine = (updateThemes || B.myLooks()).filter(given), get = B.offer.download, build = get && get.build;
    const set = ids => { updateThemes = ids; drawUpdate(); };
    const file = (label, named, asset) => h("li", null, h("span", null, h("b", null, label), h("small", null, named)),
      !get ? h("small", null, "coming soon") : h("a", { href: REPO + "/releases/" + (build ? "download/" + encodeURIComponent(get.release) + "/" + asset : "tag/" + encodeURIComponent(get.release)) }, "Get"));
    const update = file("The update", build ? "birdOS-" + get.release.slice(1) + "-build" + build + ".birdupdate" : "ends in .birdupdate", build && "birdOS-" + get.release.slice(1) + "-build" + build + ".birdupdate");
    redraw($("update-files"), update, mine.map(id => {
      const asset = build && id + "-" + build + ".birdapp", row = file(name(id), asset || "ends in .birdapp", asset);
      row.append(h("button", { type: "button", "data-k": "drop-" + id, "aria-label": "Leave out " + name(id), onclick: () => set(mine.filter(i => i !== id)) }, "\u00D7"));
      return row;
    }));
    const add = $("add-theme");
    add.replaceChildren(h("option", { value: "" }, mine.length ? "Add another theme" : "Add a theme on your card"),
      ...B.looks().filter(id => given(id) && !mine.includes(id)).sort((a, b) => name(a).localeCompare(name(b))).map(id => h("option", { value: id }, name(id))));
    add.onchange = () => { if (add.value) set(mine.concat(add.value)); };
  }
  const PAGE = {
    "q-update": drawUpdate,
    licenses: drawLicenses,
    systems: drawSystems,
    "q-experimental": drawTried,
    install() {
      const l = B.S.look && B.pkgs[B.S.look];
      $("install-look").hidden = !l;
      if (l) $("install-look").textContent = "The first time it is the original menu. " + l.name + " takes over after you first use Quit > Shutdown or Restart. That one time takes longer, with the screen dark, so let it finish.";
    },
    about() {
      $("credits").replaceChildren(...B.looks().filter(id => B.look(id).art).map(id => h("li", null, h("strong", null, B.pkgs[id].name + ": "), h("a", Object.assign({ href: B.look(id).art_url }, ext), B.look(id).art))));
    }
  };

  // ---------- Which place ----------
  // Every name the earlier page had, and where it is now. A question that is gone opens Help.
  const OLD = { "": "top", home: "top", start: "plays", get: "build", make: "build", summary: "build", card: "build", share: "build", send: "build", source: "build", add: "plays", parts: "plays", themes: "looks", look: "looks", converter: "move", "q-move": "moving",
    folders: "systems", included: "systems", languages: "language", "fine-tune": "home", tiles: "home", "menu-layout": "home", "home-screen": "home", "update-file": "q-update", making: "roadmap", "good-to-know": "about" };
  const TITLE = document.title;
  let flowAt = 0, clicked = false, reading = "";
  window.addEventListener("scroll", () => { if (!reading) flowAt = window.scrollY; }, { passive: true });
  function read(name) {
    reading = name;
    document.body.classList.toggle("reading", !!name);
    $("flow").hidden = !!name; $("read").hidden = !name;
    all("[data-page]").forEach(a => { a.hidden = a.dataset.page !== name; });
    document.title = TITLE;
    if (!name) return;
    if (PAGE[name]) PAGE[name]();
    const t = document.querySelector('[data-page="' + name + '"] h1');
    document.title = t.textContent + " \u00B7 " + TITLE;
    t.tabIndex = -1;
    t.focus({ preventScroll: true });
  }
  function go(first) {
    let id = location.hash.slice(1);
    const meant = clicked || first, was = reading;
    clicked = false;
    try { id = decodeURIComponent(id); } catch (e) { /* as it is */ }
    if (/=/.test(id)) {
      const fresh = !/^(source|languages|options)=/.test(id) && location.hash !== B.text();
      if (fresh && !(first && history.state && history.state.c === location.hash) && !B.arrive(location.hash)) said = "";
      read("");
      draw();
      window.scrollTo(0, 0);
      return;
    }
    const asked = id;
    if (Object.hasOwn(OLD, id)) id = OLD[id];
    const kind = /^looks-([a-z]+)$/.exec(id), one = /^look-([a-z0-9-]+)$/.exec(id), its = /^license-([a-z0-9-]+)$/.exec(id);
    licensed = its && B.isLook(its[1]) && birdLooks.has(its[1]) ? its[1] : "";
    if (its) id = "licenses";
    if (/^q-/.test(id) && !document.querySelector('[data-page="' + CSS.escape(id) + '"]')) id = "help";
    if (kind) { if (KINDS[kind[1]]) { tag = kind[1]; $("find").hidden = false; drawLooks(); } id = "looks"; }
    if (one) { if (meant && B.isLook(one[1])) wear(one[1]); id = "top"; }
    const page = Object.hasOwn(PAGE, id) || document.querySelector('[data-page="' + CSS.escape(id) + '"]') ? id : "";
    if (page) {
      read(page);
      const to = asked === "update-file" && $(asked);
      window.scrollTo(0, 0);
      if (to) to.scrollIntoView();
      return;
    }
    read("");
    const to = $(id) && $("flow").contains($(id)) ? $(id) : $("top");
    if (to.tagName === "DETAILS") to.open = true;
    if (asked === "parts" || asked === "add") B.choose("custom");
    // Back from a text, the page is where it was.
    if (was && !meant) { window.scrollTo({ top: flowAt, behavior: "instant" }); return; }
    if (first && !location.hash) return;
    if (to.id === "top") window.scrollTo(0, 0); else to.scrollIntoView();
  }

  function wire() {
    wireConsole(); wireFolds(); wireMove(); wireSpeed();
    $("look-more").addEventListener("click", moreLooks);
    $("look-find").addEventListener("input", drawLooks);
    $("dice").addEventListener("click", e => { const l = B.looks().filter(id => id !== B.S.look); wear(l[Math.floor(Math.random() * l.length)], e); });
    $("app-more").addEventListener("click", () => { allApps = true; drawMore(); });
    $("tiles-reset").addEventListener("click", () => { B.S.tiles = B.catalog.menu.tiles.slice(); B.changed(); });
    $("build-name").addEventListener("input", () => B.rename($("build-name").value));
    $("card-size").addEventListener("change", drawBuild);
    $("share-link").addEventListener("focus", () => $("share-link").select());
    $("sys-find").addEventListener("input", drawSystems);
    $("back").addEventListener("click", e => { if (history.state && history.state.inside) { e.preventDefault(); e.stopPropagation(); history.back(); } });
    // The address that is already there does its work again.
    document.addEventListener("click", e => {
      const a = e.target.closest && e.target.closest('a[href^="#"]');
      if (!a || e.defaultPrevented) return;
      clicked = true;
      if (a.getAttribute("href") === location.hash || a.getAttribute("href") === "#top" && !reading) {
        e.preventDefault();
        if (a.getAttribute("href") === "#top") { clicked = false; toTop(); } else go(false);
      }
    });
    window.addEventListener("hashchange", () => { const c = clicked; go(false); if (c) keep({ inside: true }); });
  }
  function marks() {
    const real = B.real();
    all("[data-soon]").forEach(e => { e.hidden = e.dataset.soon === "converter" ? !!CONVERTER_URL : real; });
    all("[data-out]").forEach(e => { e.hidden = !real; });
    all("[data-converter]").forEach(a => { a.hidden = !CONVERTER_URL; if (CONVERTER_URL) a.href = CONVERTER_URL; });
    if (real) { $("soon").hidden = true; all("[data-release]").forEach(a => { a.href = REPO + "/releases/tag/" + encodeURIComponent(B.offer.download.release); }); }
  }
  $("soon-close").addEventListener("click", () => { $("soon").hidden = true; stored("birdos-soon", "closed"); keep({ shut: true }); $("screen").focus({ preventScroll: true }); });
  all("[data-discord]").forEach(a => { a.href = DISCORD_URL; });
  all('a[href^="http"], a[href="credits.txt"]').forEach(a => Object.assign(a, ext));
  all("[data-form]").forEach(a => {
    const set = () => {
      const q = new URLSearchParams({ template: a.dataset.form });
      if (B) { q.set("config", B.link()); if (B.real()) q.set("release", B.offer.version); }
      a.href = REPO + "/issues/new?" + q;
    };
    ["pointerdown", "focus", "click"].forEach(ev => a.addEventListener(ev, set));
  });
  $("film").replaceChildren(FILM_URL ? h("a", Object.assign({ href: FILM_URL }, ext), "Watch them side by side") : "We will film it next to other systems on the same handheld. The film is still to come.");
  try { history.scrollRestoration = "manual"; } catch (e) { /* the browser decides */ }

  // ---------- Start ----------
  let menuData;
  const getJSON = u => fetch(u).then(r => { if (!r.ok) throw new Error(u); return r.json(); });
  Promise.all([getJSON("catalog.json"), getJSON("apps.json").catch(() => ({})), getJSON("menu-data.json"), birdMenu.load("backdrop.png"), birdMenu.load("menu.png"), birdLooks.made()]).then(got => {
    B = birdBuild.make(got[0], got[1]);
    menuData = got[2]; art = { backdrop: got[3], shot: got[4] };
    return B.real() ? getImage() : null;
  }).then(() => {
    B.start();
    menu = birdMenu.make(menuData, art, t => { said = t; });
    menu.tiles(t => { B.S.tiles = t; B.changed(); });
    screen = birdScreen.make($("screen"), menu, id => B.look(id), m => { mode = m; drawSays(); },
      name => { said = name ? name + " opens on the handheld, not here." : "That works on the handheld, not here."; drawSays(); $("says-sr").textContent = said; });
    B.on(draw);
    marks();
    // A link's build is there before anything of one's own is drawn.
    const fromLink = /^#p=|^#[^#]*&/.test(location.hash) && location.hash !== (history.state && history.state.c) && B.arrive(location.hash);
    draw();
    wire();
    if (fromLink) read(""); else go(true);
    // Reloaded, the page is where it was.
    const y = !reading && !fromLink && history.state && history.state.y;
    if (y) window.scrollTo({ top: y, behavior: "instant" });
    window.addEventListener("pagehide", () => keep({ y: flowAt }));
    document.body.classList.add("ready");
  }).catch(e => {
    $("screen").replaceChildren(h("button", { type: "button", class: "btn", onclick: () => location.reload() }, "Try again"));
    document.body.classList.add("ready");
    if (window.console) console.error(e);
  });
})();
