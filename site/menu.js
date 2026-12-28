// The birdOS menu on the page: the same tree, dots, colours and places as launcher/bird-launcher.c.
// menu-data.json holds what it needs, made from launcher/ by publish.py.
var birdMenu = (function () {
  "use strict";
  const LIGHT = "#EFE2D9", INK = "#240A12", MUTED = "#CDAAA9", WELL = "#37121D", SHADOW = "#0F080C";
  const ROWS = 9, WIDE = 396;
  // Rows that hold a level. On the handheld they ask the program that keeps it.
  const LEVELS = ["brightness", "volume"];
  const load = src => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; });

  // art: { backdrop, shot }, two pictures. say(text) is told what a press did when no page opens.
  function make(data, art, say) {
    const canvas = document.createElement("canvas"), ctx = canvas.getContext("2d");
    canvas.width = 720; canvas.height = 480;
    const parentOf = id => id.includes(".") ? id.slice(0, id.lastIndexOf(".")) : "";
    const roots = data.nodes.filter(n => !n[0].includes(".")).map(n => n[0]);
    let S = { tiles: roots.slice(0, 9), lang: "", apps: [], hide: new Set(), parts: new Set(), systems: new Set(), tongues: [] };
    let page = "", at = 0, trail = [], off = false, values = {}, base = null, onTiles = null, onDraw = null;

    const tr = (text, id) => { const t = data.languages[S.lang] || {}; return t[id + ":" + text] || t[text] || text; };
    const word = id => tr(data.words[id], "word." + id);
    function nodes() {
      const known = data.nodes.map(n => ({ id: n[0], label: tr(n[1], n[0]), kind: LEVELS.includes(n[3]) ? "setting" : n[2], target: n[3], part: n[4], page: n[5] || parentOf(n[0]) })), ids = new Set(known.map(n => n.id));
      const extra = [];
      S.apps.forEach(a => a.rows.forEach(r => {
        let to = r[0];
        while (to && !ids.has(to)) to = parentOf(to);
        extra.push({ id: "app:" + a.id + "/" + r[1], label: r[1], kind: "app", page: to || "tools", app: a.id });
      }));
      return known.concat(extra);
    }
    // What is on the demo card. A folder, a system or a collection is a page of its own.
    const card = data.card, pages = {};
    const items = names => names.map(n => ({ id: "item:" + n, label: n.toUpperCase(), kind: "item" }));
    const folder = (id, label, names) => { pages[id] = { label: label.toUpperCase(), rows: items(names) }; return { id, label: label.toUpperCase(), kind: "folder" }; };
    ["listen", "read", "watch"].forEach(k => { pages[k] = { rows: card[k].map(f => folder(k + "/" + f[0], f[0], f[1])) }; });
    pages.collections = { rows: card.collections.map(c => folder("collections/" + c[0], c[0], c[1])) };
    pages.recent = { rows: items(card.recent) };
    pages.favorites = { rows: items(card.favorites) };
    data.systems.forEach(s => { if (card.systems[s[0]]) folder("system:" + s[0], s[1], card.systems[s[0]]); });
    // A row whose part is missing and a page without rows are not there.
    function rowsOf(id, list) {
      if (pages[id]) return pages[id].rows.concat(list.filter(n => n.id.includes(":") && n.page === id));
      if (id === "play.systems") return data.systems.filter(s => S.systems.has(s[0])).map(s => ({ id: "system:" + s[0], label: s[1], kind: "system" }));
      const mine = list.filter(n => n.id.includes(":") ? n.page === id : n.page === id && n.id.includes("."));
      const own = mine.filter(n => n.kind === "app"), fixed = mine.filter(n => n.kind !== "app" && shows(n, list));
      return ["listen", "read", "watch"].includes(id) ? own.concat(fixed) : fixed.concat(own);
    }
    function shows(n, list) {
      if (S.hide.has(n.id)) return false;
      if (n.part && !(n.part.startsWith("app:") ? S.apps.some(a => a.id === n.part.slice(4)) : S.parts.has(n.part))) return false;
      return n.kind !== "page" && n.kind !== "apps" || rowsOf(n.id, list).length > 0;
    }
    function rows(id) {
      const list = nodes();
      if (id) return rowsOf(id, list);
      return S.tiles.map(t => list.find(n => n.id === t)).filter(n => (n.id !== "create" && n.id !== "tools") || rowsOf(n.id, list).length);
    }

    const tileOf = n => /^tile-/.test(n.target) ? Number(n.target.slice(5)) - 1 : -1;
    function value(n) {
      const t = tileOf(n);
      if (t >= 0) return tr(data.nodes.find(x => x[0] === S.tiles[t])[1], S.tiles[t]);
      if (n.target === "charge-limit") return (values[n.target] === undefined ? 80 : values[n.target]) + "%";
      if (LEVELS.includes(n.target)) return (values[n.target] === undefined ? 50 : values[n.target]) + "%";
      if (n.target === "passthrough") return word(values[n.target] ? "on" : "off");
      if (n.target === "language") return S.lang ? data.settings.language[Math.max(0, ["", ...Object.keys(data.languages)].indexOf(S.lang))][0] : "ENGLISH";
      return tr(data.settings[n.target][values[n.target] || 0][0]);
    }
    const INFO = { reserve: ["61 MB", "reserve-note"], "time-left": ["--", "left-learning"], "second-card": ["NONE", "card-none-note"] };
    const shown = n => n.kind === "setting" ? n.label + "  " + value(n) : n.kind === "info" ? n.label + "  " + tr(INFO[n.target][0]) : n.label;
    function note(n) {
      if (page === "play.systems") return word("options-hint");
      if (!n) return "";
      if (n.kind === "info") return word(INFO[n.target][1]);
      if (n.kind !== "setting") return "";
      if (LEVELS.includes(n.target)) return "";
      if (n.target === "language") return data.settings.language[Math.max(0, ["", ...Object.keys(data.languages)].indexOf(S.lang))][1];
      const all = data.settings[n.target];
      return tr(all[(all.length > 1 && values[n.target]) || 0][1]);
    }
    function change(n, by) {
      const t = tileOf(n);
      if (t >= 0) {
        if (!base || base.row !== t) base = { row: t, tiles: S.tiles.slice() };
        let next = S.tiles[t], to;
        do {
          next = roots[(roots.indexOf(next) + by + roots.length) % roots.length];
          to = base.tiles.slice();
          const other = to.indexOf(next);
          if (other >= 0) to[other] = base.tiles[t];
          to[t] = next;
        } while (!to.includes("manage") || !to.includes("quit"));
        S.tiles = to;
        if (onTiles) onTiles(to.slice());
      } else if (n.target === "charge-limit") values[n.target] = 50 + ((((values[n.target] || 80) - 50) / 5 + by + 11) % 11) * 5;
      else if (LEVELS.includes(n.target)) values[n.target] = Math.max(0, Math.min(100, (values[n.target] === undefined ? 50 : values[n.target]) + by * 5));
      else if (n.target === "passthrough") values[n.target] = !values[n.target];
      else if (n.target === "language") { const all = [""].concat(S.tongues); S.lang = all[(all.indexOf(S.lang) + by + all.length) % all.length]; }
      else values[n.target] = ((values[n.target] || 0) + by + data.settings[n.target].length) % data.settings[n.target].length;
    }

    const box = (x, y, w, h, c) => { ctx.fillStyle = c; ctx.fillRect(x, y, w, h); };
    function letter(x, y, c, dot, color, turned) {
      const g = data.font[c];
      if (!g) return;
      ctx.fillStyle = color;
      g.forEach((bits, i) => {
        const row = i === 7 ? -1 : i;
        for (let col = 0; col < 5; col++) if (bits & 16 >> col) ctx.fillRect(turned ? x + row * dot : x + col * dot, turned ? y + (4 - col) * dot : y + row * dot, dot, dot);
      });
    }
    function text(x, y, s, dot, color) { for (const c of s) { letter(x, y, c, dot, color); x += 6 * dot; } return x; }
    function face(x, c, label) {
      [[4, 0, 6, 2], [2, 2, 10, 2], [0, 4, 14, 6], [2, 10, 10, 2], [4, 12, 6, 2]].forEach(r => box(x + r[0], 429 + r[1], r[2], r[3], LIGHT));
      letter(x + 5, 432, c, 1, INK);
      return text(x + 20, 429, label, 2, LIGHT);
    }
    function shoulder(x, c) {
      box(x + 2, 429, 16, 2, LIGHT); box(x, 431, 20, 10, LIGHT); box(x + 2, 441, 16, 2, LIGHT);
      letter(x + 5, 432, c, 1, INK); letter(x + 11, 432, "1", 1, INK);
    }
    let hints = [];
    function help(list, n) {
      const system = page === "play.systems", root = (n && (n.page || n.id) || "").split(".")[0];
      const act = !n || n.kind === "info" ? "" : system || n.kind === "folder" || n.kind === "item" ? word("open") : n.kind === "setting" ? word(n.target === "language" ? "open" : "change") : word("select");
      const fav = system || n && page && !["manage", "quit"].includes(root) && ["page", "list", "app", "apps", "open"].includes(n.kind);
      const dice = system || n && n.id === "play.systems";
      const groups = [act && ["A", act], fav && ["Y", word("add-to")], dice && ["X", word("random")], page && ["B", word("back")]].filter(Boolean);
      const paged = list.length > ROWS, wide = g => 20 + g[1].length * 12;
      let gap = 10, pageWord = paged ? 52 + word("page").length * 12 : 0;
      const total = () => groups.reduce((t, g) => t + wide(g) + gap, paged ? pageWord + gap : 0) - gap;
      if (total() > WIDE && paged) pageWord = 46;
      if (total() > WIDE) gap = 6;
      const drop = total() > WIDE && paged;
      const sum = drop ? total() - pageWord - gap : total();
      const x9 = groups.find(g => g[0] === "X");
      let x = 162 + Math.trunc((400 - (sum > WIDE && x9 ? sum - (x9[1].length - 1) * 12 : sum)) / 2);
      if (sum > WIDE && x9) x9[1] = "?";
      hints = [];
      if (paged && !drop) { shoulder(x, "L"); shoulder(x + 26, "R"); hints.push([x, x + 46, "page"]); if (pageWord > 46) text(x + 52, 429, word("page"), 2, LIGHT); x += pageWord + gap; }
      groups.forEach(g => { const from = x; x = face(x, g[0], g[1]) + gap; hints.push([from - 4, x - 4, g[0]]); });
    }
    function draw() {
      if (off) { box(0, 0, 720, 480, "#000"); if (onDraw) onDraw(); return; }
      const list = rows(page);
      at = Math.max(0, Math.min(at, list.length - 1));
      ctx.drawImage(art.backdrop, 0, 0);
      box(160, 36, 400, 40, LIGHT);
      ctx.drawImage(art.shot, 480, 36, 80, 40, 480, 36, 80, 40);
      box(160, 104, 32, 288, LIGHT); box(192, 104, 10, 288, WELL); box(202, 104, 358, 288, INK); box(163, 392, 397, 3, SHADOW);
      const find = id => pages[id] && pages[id].label || tr((data.nodes.find(n => n[0] === id) || [])[1] || "", id);
      let label = page ? find(page) : tr("HOME");
      if (label.length > 14) label = label.slice(0, 12) + "..";
      const high = (label.length - 1) * 20 + 15, top = 104 + Math.trunc((288 - high) / 2);
      [...label].forEach((c, i) => letter(165, top + (label.length - i - 1) * 20, c, 3, INK, true));
      let path = page.split(".").filter(Boolean).map((_, i, all) => find(all.slice(0, i + 1).join(".")));
      while (path.length > 1 && path.join(" / ").length > 23) path = path.slice(1);
      text(180, 49, path.join(" / ").slice(0, 23), 2, INK);
      const first = Math.floor(at / ROWS) * ROWS;
      list.slice(first, first + ROWS).forEach((n, i) => {
        const on = first + i === at, y = 104 + i * 32, tone = on ? INK : LIGHT, s = shown(n);
        if (on) box(202, y, 358, 32, LIGHT);
        // A value ends in one column at the right, and is cut where it meets its label.
        const cut = page ? s.indexOf("  ") : -1, all = s.slice(cut + 2);
        const room = cut < 0 ? 0 : Math.min(all.length, Math.max(6, 16 - cut)), from = 538 - room * 18;
        if (cut < 0) text(214, y + 5, s.length > 18 ? s.slice(0, 16) + ".." : s, 3, tone);
        else { text(214, y + 5, s.slice(0, Math.min(cut, 17 - room)), 3, tone); text(from, y + 5, all.slice(0, room), 3, tone); }
        if (n.kind === "setting") {
          const left = from - 18, right = 541;
          for (let r = 0; r < 5; r++) { const go = 3 * (r < 3 ? r : 4 - r); box(left + 6 - go, y + 8 + r * 3, 3, 3, on ? INK : MUTED); box(right + go, y + 8 + r * 3, 3, 3, on ? INK : MUTED); }
        }
      });
      text(180, 407 + (S.lang ? 2 : 0), note(list[at]), 2, MUTED);
      help(list, list[at]);
      if (onDraw) onDraw();
    }

    const LISTS = { listen: "Your music shows here.", read: "Your books show here.", watch: "Your films show here.", recent: "What you opened last shows here.", favorites: "Your favorites show here.",
      collections: "Your lists show here.", search: "Type a name with the buttons and the game is there.", ports: "The ports you installed show here." };
    // Not on a handheld yet (CLAIMS.md). Until the release the page says so when one is opened.
    const COMING = ["play.search", "play.together", "collections", "manage.players", "manage.appearance.picture", "manage.applications.store"];
    function act() {
      const n = rows(page)[at];
      if (!n) return;
      if (n.id === "play.ports") say(LISTS.ports);
      else if (n.kind === "page" || n.kind === "apps" || n.id === "play.systems") { trail.push([page, at]); page = n.id; at = 0; }
      else if (n.kind === "setting") change(n, 1);
      else if (pages[n.id] && rowsOf(n.id, nodes()).length) { trail.push([page, at]); page = n.id; at = 0; }
      else if (S.soon && (n.kind === "app" || COMING.includes(n.id))) say(n.label + " is still coming. It opens from here.");
      else if (n.kind === "list") say(LISTS[n.target]);
      else if (n.kind === "system") say("Your " + n.label + " games show here.");
      else if (n.kind === "item") say(n.label + " opens on the handheld, not here.");
      else if (n.kind === "power" && n.target === "shutdown" || n.target === "sleep") { off = true; say(n.target === "sleep" ? "Asleep. Press anything to wake it." : "Off. Press anything to turn it on."); }
      else if (n.kind === "power") { page = ""; at = 0; trail = []; }
      else if (n.kind === "app" || n.kind === "open") say(n.label + " opens from here.");
    }
    function press(key) {
      if (off) { off = false; page = ""; at = 0; trail = []; say(""); draw(); return true; }
      const list = rows(page), count = list.length, n = list[at];
      say("");
      if (key === "up" || key === "down") { base = null; at = (at + (key === "up" ? count - 1 : 1)) % count; }
      else if (key === "left" || key === "right") {
        const by = key === "left" ? -1 : 1;
        if (n && n.kind === "setting") change(n, by); else if (count > ROWS) at = Math.max(0, Math.min(count - 1, at + by * ROWS)); else return false;
      } else if (key === "page") at = Math.floor(at / ROWS + 1) * ROWS < count ? Math.floor(at / ROWS + 1) * ROWS : 0;
      else if (key === "a") act();
      else if (key === "b") { if (!page) return false; const back = trail.pop(); if (back) [page, at] = back; else { page = ""; at = 0; } }
      else return false;
      draw();
      return true;
    }
    // A press on the picture itself: a row opens, the hints under the list work.
    function tap(x, y) {
      if (off) return press("a");
      const hit = y > 415 && hints.find(b => x >= b[0] && x <= b[1]);
      if (hit) return press({ A: "a", B: "b", page: "page" }[hit[2]] || "");
      if (y < 104 && x > 160 && x < 480 || x >= 150 && x < 202) return press("b");
      const row = Math.floor((y - 104) / 32) + Math.floor(at / ROWS) * ROWS;
      if (x < 202 || x > 560 || y < 104 || y > 392 || row >= rows(page).length) return false;
      if (row !== at) base = null;
      at = row;
      return press("a");
    }
    // Opens the page a row is on, with that row chosen. Without one it is Home.
    function go(id, row) {
      off = false; trail = []; page = ""; at = 0;
      const steps = (id || "").split(".").filter(Boolean);
      steps.forEach((_, i) => {
        const to = steps.slice(0, i + 1).join("."), k = rows(page).findIndex(n => n.id === to);
        if (k < 0) return;
        trail.push([page, k]); page = to; at = 0;
      });
      if (row) at = Math.max(0, rows(page).findIndex(n => n.id === row));
      draw();
    }
    return {
      canvas, press, tap, go, draw,
      set(next) { Object.assign(S, next, { tiles: next.tiles.slice() }); if (page && !rows(page).length) { page = ""; at = 0; trail = []; } draw(); },
      watch(f) { onDraw = f; }, tiles(f) { onTiles = f; },
      where: () => page,
      // The middle of the chosen row in the picture.
      rowY: () => 120 + at % ROWS * 32,
      // What a screen reader is told.
      says() { if (off) return "The screen is off"; const n = rows(page)[at]; return n ? shown(n).replace(/  /, ": ") + ", " + (at + 1) + " of " + rows(page).length : ""; }
    };
  }
  return { make, load };
})();
