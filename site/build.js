// What the person chose, as one short text that is also the shared link: #p=standard&add=...
// Links and stored builds of the earlier page read the same.
var birdBuild = (function () {
  "use strict";
  // The one that adds nothing untried (offer.tried). A build begins with it.
  const BEST = "ultra-minimal";
  const NAMES = { "ultra-minimal": "Minimal", standard: "Standard", full: "Full" };
  const LOOK_NAMES = { chorus: "Dawn Chorus" };
  // What is an addition to what. Where the catalog doesn't say that one needs the other, this does.
  const UNDER = { "port-compat": "portmaster", "scummvm-cjk": "scummvm", "scummvm-ultima": "scummvm" };
  // The menu reads at most 32 rows that apps and looks bring (docs/APPS.md).
  const ROWS = 32;
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
  const same = (a, b) => a.length === b.size && a.every(x => b.has(x));
  const cleanName = n => n.replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2066-\u2069]/g, "").trim().slice(0, 24);

  // Storage may be shut off, as in a sandboxed frame. The tab's history then keeps the choices.
  function stored(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value);
    } catch (e) { /* no storage */ }
    return null;
  }
  function keep(more, url) {
    try { history.replaceState(Object.assign({}, history.state, more), "", url); } catch (e) { /* the frame doesn't allow it */ }
  }

  function make(raw, meta) {
    if (raw.schema !== 1 || !raw.offer) throw new Error("Unknown catalog");
    // Loose packs are not offered. A card is always one file.
    raw.offer.parts = Object.assign({}, raw.offer.parts, { zip: false });
    const offer = raw.offer, catalog = birdPlans.offered(raw), byId = {};
    const systems = raw.options.filter(o => o.folder && !offer.hidden.includes(o.id) && ["supported", "untested"].includes(o.status));
    catalog.options.forEach(o => { byId[o.id] = o; });
    Object.keys(UNDER).forEach(id => { const o = byId[id]; if (o && byId[UNDER[id]] && !o.requires.includes(UNDER[id])) o.requires = o.requires.concat(UNDER[id]); });
    const extras = catalog.options;
    const base = systems.filter(o => !extras.some(c => c.covers.concat(c.also || []).includes(o.id)));
    const listeners = [];
    const B = { catalog, offer, byId, systems, extras, image: null, S: null, guest: false, gone: 0, UNDER, stored, keep,
      real: () => !!offer.download, tried: id => offer.tried.includes(id), on: f => listeners.push(f) };

    // ---------- Looks and apps ----------
    let pkgs = {};
    // Every look of the catalog and every app of apps.json (publish.py). What a card's own list says comes first.
    B.refresh = function () {
      const out = {}, card = B.image && B.image.apps || {}, looks = offer.looks || {};
      new Set([...Object.keys(meta), ...Object.keys(looks), ...Object.keys(card)]).forEach(id => {
        const l = looks[id], c = card[id], p = Object.assign({ needs: [], about: "", name: "", rows: [] }, l && { about: l.about, menu: 1 }, meta[id], c);
        // A release's offer has only the cleared looks, and a card's own list adds none.
        if (l && l.off || p.menu && !l && (!c || offer.download && !B.testing)) return;
        // A testers' build offers only what its card holds, cleared or not.
        if (B.testing && !c) return;
        // The card's list has the rows as lines (docs/APPS.md).
        if (c && c.lines) p.rows = c.lines.map(t => t.split("\t")).filter(t => t[0] === "row").map(t => [t[2], t[3]]);
        p.roots = p.rows.map(r => r[0].split(".")[0]);
        if (p.menu) p.name = LOOK_NAMES[id] || (["xmbird", "birdcube", "bladebird", "wheelbird"].includes(id) ? id : cap(p.name || id));
        out[id] = p;
      });
      pkgs = B.pkgs = out;
    };
    B.isLook = id => !!(id && Object.hasOwn(pkgs, id) && pkgs[id].menu);
    B.look = id => (offer.looks || {})[id] || {};
    B.looks = () => Object.keys(pkgs).filter(B.isLook);
    B.apps = () => Object.keys(pkgs).filter(id => !pkgs[id].menu);
    B.myLooks = () => [...B.S.apps].filter(B.isLook).sort();
    B.myApps = () => [...B.S.apps].filter(id => pkgs[id] && !pkgs[id].menu).sort();
    B.tongues = () => !offer.parts.menu ? [] : B.real() ? Object.keys(B.image && B.image.languages || {}) : catalog.menu.languages || [];
    B.tongue = function (code) {
      if (!code) return "English";
      const tag = code === "pt" ? "pt-BR" : code;
      try { return cap(new Intl.DisplayNames([tag], { type: "language" }).of(tag)); } catch (e) { return code; }
    };

    // ---------- A build, a link and back ----------
    const preset = id => catalog.presets.find(p => p.id === id);
    const first = preset(BEST) ? BEST : catalog.presets[0].id;
    const fresh = id => ({ preset: id, own: false, sel: new Set(preset(id).options), apps: new Set(), look: "", langs: new Set(), start: "",
      home: "", speed: "", buttons: catalog.menu.controllers[0].id, letters: catalog.menu.controllers[0].styles[0], tiles: catalog.menu.tiles.slice(), hide: new Set(), name: "" });
    B.hidden = function () {
      const S = B.S;
      if (B.myLooks().length) S.hide.delete("menu-manage-appearance");
      const above = r => catalog.menu.rows.some(x => S.hide.has(x.id) && r.id.startsWith(x.id + "-"));
      return catalog.menu.rows.filter(r => S.hide.has(r.id) && !above(r)).map(r => r.id);
    };
    const controller = id => catalog.menu.controllers.find(c => c.id === id);
    // The words for the card's files. Blank is what a card without them shows.
    B.words = () => ({ home: B.S.home, buttons: B.S.buttons === catalog.menu.controllers[0].id ? "" : B.S.buttons, letters: B.S.letters === "plain" ? "" : B.S.letters });
    const usual = () => B.S.tiles.join() === catalog.menu.tiles.join();
    B.usual = usual;
    B.text = function () {
      const S = B.S, exact = catalog.presets.find(p => same(p.options, S.sel));
      if (exact) S.preset = exact.id;
      const from = new Set(preset(S.preset).options), hidden = B.hidden();
      const more = [...S.sel].filter(i => !from.has(i)).sort(), less = [...from].filter(i => !S.sel.has(i)).sort();
      return "#p=" + S.preset + (S.own ? "&own=1" : "") + (more.length ? "&add=" + more : "") + (less.length ? "&del=" + less : "") +
        (!usual() ? "&tiles=" + S.tiles : "") + (hidden.length ? "&hide=" + hidden : "") +
        (S.apps.size ? "&apps=" + [...S.apps].sort() : "") + (S.look ? "&look=" + S.look : "") +
        (S.home ? "&home=" + S.home : "") + (S.speed ? "&sd=" + S.speed : "") + (S.buttons !== catalog.menu.controllers[0].id ? "&buttons=" + S.buttons : "") +
        (S.letters !== controller(S.buttons).styles[0] ? "&letters=" + S.letters : "") +
        (S.langs.size ? "&lang=" + [...S.langs].sort() + (S.start ? "&start=" + S.start : "") : "") + (S.name ? "&name=" + encodeURIComponent(S.name) : "");
    };
    // Returns the build and what had to be left out, or null when the link can't be read.
    function read(link) {
      const q = new URLSearchParams(link.replace(/^#/, "")), gone = [];
      const list = k => (q.get(k) || "").split(",").filter(Boolean);
      let id = q.get("p") || "standard";
      if (catalog.merged && Object.hasOwn(catalog.merged, id)) id = catalog.merged[id];
      if (!preset(id)) return null;
      const s = fresh(id), split = new Set((catalog.included || []).concat(catalog.emulators || []).map(o => o.id));
      // Old links name single systems. Several can be one part now, left out only if all of them were.
      function known(k) {
        const ids = list(k);
        return ids.map(i => {
          if (offer.hidden.includes(i)) { if (k === "add") gone.push(i); return null; }
          if (split.has(i)) return null;
          const part = catalog.alias && catalog.alias[i];
          if (part && part !== i && k === "del" && !byId[part].covers.every(c => ids.includes(c))) return null;
          if (part || Object.hasOwn(byId, i)) return part || i;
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
        if (catalog.menu.homes.includes(q.get("home"))) s.home = q.get("home");
        const c = controller(q.get("buttons")) || catalog.menu.controllers[0];
        s.buttons = c.id;
        s.letters = c.styles.includes(q.get("letters")) ? q.get("letters") : c.styles[0];
        const can = B.tongues(), blind = B.real() && !B.image;
        s.langs = new Set(list("lang").filter(c => blind || can.includes(c)));
        if (s.langs.has(q.get("start"))) s.start = q.get("start");
      }
      // Kept whatever the build offers: only one whose card list names the choice goes by it.
      if (q.get("sd") === "fast") s.speed = "fast";
      // With the card's list missing, nothing is known to be gone.
      list("apps").forEach(i => { if (Object.hasOwn(pkgs, i) || B.real() && !B.image) s.apps.add(i); else gone.push(i); });
      if (s.apps.has(q.get("look"))) s.look = q.get("look");
      s.name = cleanName(q.get("name") || "");
      s.own = q.get("own") === "1";
      return { s, gone };
    }
    function add(set, id) { if (set.has(id)) return; byId[id].requires.forEach(r => add(set, r)); set.add(id); }
    function remove(set, id) { if (!set.delete(id)) return; catalog.options.forEach(o => { if (o.requires.includes(id)) remove(set, o.id); }); }

    // ---------- Changing it ----------
    // Any change to somebody else's build makes a copy of it one's own. The one that was there is kept beside it.
    function changed() {
      if (B.guest) {
        const mine = stored("birdos-choices");
        if (mine && mine !== B.text()) stored("birdos-before", mine);
        B.guest = false;
      }
      stored("birdos-guest", null); stored("birdos-look", null);
      const now = B.text();
      stored("birdos-choices", now);
      // A link in the address would bring the old choices back with a reload.
      keep({ c: now, guest: "" }, /=/.test(location.hash) ? now : undefined);
      listeners.forEach(f => f());
    }
    B.changed = changed;
    const appRows = () => [...B.S.apps].reduce((n, id) => n + (pkgs[id] ? pkgs[id].rows.length || 1 : 0), 0);
    const fits = id => B.S.apps.has(id) || appRows() + (pkgs[id].rows.length || 1) <= ROWS;
    B.wear = function (id) {
      const S = B.S, was = S.look;
      if (id === was) return true;
      if (id && !S.apps.has(id)) {
        if (was) S.apps.delete(was);
        if (!fits(id)) { if (was) S.apps.add(was); return false; }
        S.apps.add(id);
      } else if (!id && was) S.apps.delete(was);
      S.look = id;
      changed();
      return true;
    };
    B.app = function (id, on) {
      if (on && !fits(id)) return false;
      if (on) B.S.apps.add(id); else B.S.apps.delete(id);
      changed();
      return true;
    };
    B.part = function (id, on) { (on ? add : remove)(B.S.sel, id); changed(); };
    // What was ticked for Custom comes back with Custom.
    let ownSel = null;
    B.chosen = () => B.S.own ? "custom" : (catalog.presets.find(p => same(p.options, B.S.sel)) || { id: "custom" }).id;
    B.choose = function (id) {
      const S = B.S;
      if (id === B.chosen()) return;
      if (B.chosen() === "custom") ownSel = new Set(S.sel);
      if (id === "custom") { if (ownSel) S.sel = new Set(ownSel); S.own = true; }
      else { S.sel = fresh(id).sel; S.own = false; S.preset = id; }
      changed();
    };
    B.rename = function (name) { B.S.name = cleanName(name); changed(); };
    B.speak = function (code) { B.S.langs = new Set(code ? [code] : []); B.S.start = code; changed(); };
    B.before = () => { const t = B.guest ? stored("birdos-choices") : stored("birdos-before"); return t && read(t) ? t : ""; };
    B.goBack = function () {
      const r = read(B.before());
      if (!r) return;
      B.S = r.s; B.guest = false;
      stored("birdos-before", null);
      changed();
    };

    // ---------- What it comes to ----------
    B.kind = function () {
      const exact = catalog.presets.find(p => same(p.options, B.S.sel));
      return B.S.own || !exact || B.myApps().length || B.S.langs.size || B.hidden().length || !usual() ? "Custom" : B.presetName(exact.id);
    };
    B.presetName = id => NAMES[id] || preset(id).name;
    const parts = set => { const out = new Set(); set.forEach(id => byId[id].packs.forEach(p => out.add(p))); return [...out]; };
    B.parts = () => parts(B.S.sel);
    const bytes = set => parts(set).reduce((n, p) => n + (catalog.packs[p].download_bytes || 0), catalog.sizes.base_download);
    B.total = function () {
      let n = bytes(B.S.sel), later = 0;
      B.S.apps.forEach(id => { if (pkgs[id]) { n += pkgs[id].size || 0; later += pkgs[id].later || 0; } });
      // The chosen theme's first start is a few files more in the card file (compose.js).
      const first = B.image && B.image.first, start = first && B.S.apps.has(B.S.look) && Object.hasOwn(first.looks, B.S.look) && first.looks[B.S.look];
      if (start) start.pieces.forEach(p => { if (p[0]) n += first.files[p[0]].bytes; });
      B.S.langs.forEach(c => { n += B.image && B.image.sizes["lang:" + c] || 0; });
      return { file: n, card: n + later };
    };
    // The start partition, then what is on the card.
    B.room = size => size * 1e9 - 140e6 - B.total().card;
    // As the updater counts (handheld.py): the update file with every extra in it, and two copies of what this card has.
    B.updateRoom = () => bytes(new Set(catalog.options.map(o => o.id))) + 2 * bytes(B.S.sel);
    B.mySystems = function (sel) {
      const covers = new Set(extras.filter(c => (sel || B.S.sel).has(c.id)).flatMap(c => c.covers.concat(c.also || [])));
      return systems.filter(o => base.includes(o) || covers.has(o.id));
    };
    B.myExtras = () => extras.filter(o => B.S.sel.has(o.id)).map(o => o.id);
    B.presetSystems = id => B.mySystems(new Set(preset(id).options));
    B.menuState = function () {
      const S = B.S;
      return { soon: !B.real(), tiles: S.tiles, lang: S.start, tongues: [...S.langs].sort(), hide: new Set([...S.hide].map(id => id.slice(5).replace(/-/g, "."))),
        apps: [...S.apps].filter(id => pkgs[id]).sort().map(id => ({ id, rows: pkgs[id].rows })), parts: new Set(["wifi", "bluetooth"].concat(B.parts())), systems: new Set(B.mySystems().map(o => o.folder)) };
    };
    B.link = () => (location.origin && location.origin !== "null" ? location.origin + location.pathname : location.href.split("#")[0]) + B.text();

    // ---------- Where it comes from ----------
    // A link greets whoever opens it with somebody else's build. to=me is one's own, sent from another device.
    B.arrive = function (hash) {
      const r = read(hash), toMe = /&to=me\b/.test(hash);
      if (!r) return false;
      B.S = r.s; B.gone = r.gone.length;
      const now = B.text(), mine = stored("birdos-choices");
      B.guest = !toMe && mine !== now;
      stored("birdos-guest", B.guest ? now : null);
      if (!B.guest) stored("birdos-choices", now);
      keep({ c: now, guest: B.guest ? now : "" });
      return true;
    };
    B.start = function () {
      B.refresh();
      const state = history.state || {}, seen = stored("birdos-guest") || state.guest, mine = seen || stored("birdos-choices") || state.c;
      const r = mine && /^#p/.test(mine) && read(mine);
      // Testers who choose nothing get more to try.
      B.S = r ? r.s : fresh(B.testing && preset("standard") ? "standard" : first);
      B.guest = !!r && !!seen;
      const tried = stored("birdos-look") || state.look;
      if (!r && B.isLook(tried)) { B.S.apps.add(tried); B.S.look = tried; }
    };
    return B;
  }
  return { make, stored, keep };
})();
