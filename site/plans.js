// A plan describes choices, never authorization to install or proof of a card's contents.
var birdPlans = (function () {
  "use strict";

  function requirePlan(ok, message) {
    if (!ok) throw new Error(message);
  }

  function parse(text) {
    var plan;
    try { plan = JSON.parse(text); }
    catch (e) { throw new Error("Expected a JSON settings file"); }
    requirePlan(plan && typeof plan === "object" && !Array.isArray(plan), "Expected a settings object");
    // Both formats are flat with string arrays. Count separators outside
    // string literals: JSON.parse alone would silently keep the last key.
    var keys = text.replace(/"(?:[^"\\]|\\.)*"/g, "").split(":").length - 1;
    requirePlan(keys === Object.keys(plan).length, "Duplicate or nested settings");
    return plan;
  }

  function choices(ids, allowed, ordered) {
    return Array.isArray(ids) && ids.length === new Set(ids).size &&
      ids.every(function (id, i) {
        return allowed.includes(id) && (!ordered || !i || ids[i - 1] < id);
      });
  }

  function checkDependencies(ids, catalog) {
    catalog.options.forEach(function (o) {
      if (ids.includes(o.id)) requirePlan(o.requires.every(function (id) { return ids.includes(id); }),
        o.name + " is missing a required option");
    });
  }

  function source(plan, catalog) {
    var schema = catalog.source;
    requirePlan(schema && schema.schema === "bird-selection-v1" && plan.schema === schema.schema &&
      Object.keys(plan).length === 4 && schema.profiles.includes(plan.profile), "Unknown source build plan");
    requirePlan(choices(plan.options, schema.options, true), "Expected distinct supported packs in sorted order");
    checkDependencies(plan.options, catalog);
    if (plan.profile === "packs") {
      requirePlan(plan.languages === "all", "The pack build has no selectable language resources");
    } else {
      requirePlan(!plan.options.length, "This build has a fixed set of apps");
      if (plan.languages !== "all") {
        var tags = typeof plan.languages === "string" ? plan.languages.split(",") : [];
        requirePlan(tags.includes("en") && choices(tags, Object.keys(schema.languages), true),
          "Expected distinct supported languages in sorted order, including English");
      }
    }
    return plan;
  }

  // The catalog without what the page doesn't offer yet. Links and files are
  // checked against this copy, so an old one can't bring a hidden choice back.
  function offered(catalog) {
    var offer = catalog.offer;
    function shown(id) { return !offer.hidden.includes(id); }
    var source = Object.assign({}, catalog.source, { options: catalog.source.options.filter(shown) });
    if (offer.parts.zip) return Object.assign({}, catalog, {
      options: catalog.options.filter(function (o) { return shown(o.id); }),
      presets: catalog.presets.map(function (p) {
        return Object.assign({}, p, { options: p.options.filter(shown) });
      }),
      source: source
    });
    // One build, any set of its parts (docs/CHOICES.md). Only a part can be
    // left out. Everything else is on every card, so it isn't a choice.
    var choices = offer.choices.filter(function (c) { return shown(c.id); }), alias = {}, packs = {}, seen = {}, merged = {};
    choices.forEach(function (c) {
      c.covers.forEach(function (id) { alias[id] = c.id; });
      packs[c.part] = { download_bytes: c.bytes, bytes: c.bytes };
    });
    // Parts with no row of their own: a choice that needs one brings it.
    Object.keys(offer.shared).forEach(function (p) {
      packs[p] = { download_bytes: offer.shared[p], bytes: offer.shared[p] };
    });
    // The small emulators are on every card and can only be switched off there.
    var switches = offer.switches || [];
    switches.forEach(function (c) { c.covers.forEach(function (id) { alias[id] = c.id; }); });
    var split = [].concat.apply([], offer.choices.concat(switches).map(function (c) { return c.covers; }));
    return Object.assign({}, catalog, {
      groups: [{ id: "choices", name: "Optional parts", note: "Left out, these make the card smaller." },
        { id: "switches", name: "Emulators", note: "Each is on every card. Switched off, they stay on the card, so it isn't any smaller. " +
          "To switch one back on, start one of its games on the handheld. Nothing has to be downloaded." }],
      options: choices.map(function (c) {
        return { id: c.id, name: c.name, desc: c.desc, group: "choices", status: "supported",
          packs: [c.part].concat(c.shared), requires: c.requires, bios: c.bios, covers: c.covers };
      }).concat(switches.map(function (c) {
        return { id: c.id, name: c.name, desc: "", group: "switches", status: "supported",
          packs: [], requires: [], bios: c.bios, covers: c.covers, untested: c.untested, off_only: true };
      })),
      packs: packs,
      sizes: { base: offer.base_bytes, base_download: offer.base_bytes },
      alias: alias,
      folders: catalog.options.filter(function (o) { return o.folder && !offer.hidden.includes(o.id); })
        .map(function (o) { return { name: o.name, folder: o.folder, types: o.types, bios: o.bios }; })
        .sort(function (a, b) { return a.name.localeCompare(b.name); }),
      included: catalog.options.filter(function (o) {
        return ["supported", "untested"].includes(o.status) && shown(o.id) && !split.includes(o.id);
      }),
      // Presets that come out the same are one preset.
      presets: catalog.presets.map(function (p) {
        var ids = p.options.map(function (id) { return alias[id]; });
        return Object.assign({}, p, { options: choices.map(function (c) { return c.id; })
          .filter(function (id) { return ids.includes(id); })
          // A preset never switches an emulator off: that saves no room.
          .concat(switches.map(function (c) { return c.id; })) });
      }).filter(function (p) {
        var key = p.options.join();
        merged[p.id] = seen[key] = seen[key] || p.id;
        return merged[p.id] === p.id;
      }),
      merged: merged,
      source: source
    });
  }

  // What the card remembers about the choice. Not signed: it can only leave
  // out parts of a signed build. Every part of the build has a line, -name when
  // left out: an update installs a part that has none (docs/CHOICES.md).
  // The menu's rows that this card hides follow (docs/MENU.md).
  function choiceFile(all, chosen, hidden) {
    return "bird-choices 1\n" + all.slice().sort().map(function (p) {
      return (chosen.includes(p) ? "" : "-") + p + "\n";
    }).join("") + hidden.map(function (row) { return "-" + row + "\n"; }).join("");
  }

  // As tiles_are_valid in the launcher.
  function validTiles(tiles, menu) {
    return choices(tiles, menu.roots.map(function (r) { return r.id; })) &&
      tiles.length === menu.tiles.length && menu.fixed.every(function (id) { return tiles.includes(id); });
  }
  // A tile takes a root. The tile that had it takes the old one.
  function changeTile(tiles, at, root) {
    return tiles.map(function (id, i) { return i === at ? root : id === root ? tiles[at] : id; });
  }

  function validRelease(id) {
    return typeof id === "string" && /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/.test(id);
  }

  function card(plan, catalog) {
    var fields = ["schema", "release", "preset", "add", "remove", "options", "packs",
      "dtb", "background", "backgroundColor", "menu", "tiles", "hide"];
    requirePlan(plan.schema === 1 && Object.keys(plan).every(function (k) { return fields.includes(k); }) &&
      (plan.release === null || validRelease(plan.release)) &&
      catalog.presets.some(function (p) { return p.id === plan.preset; }), "Unknown bird-config.json format or preset");
    var allowed = catalog.options.filter(function (o) {
      return o.status === "supported" || o.status === "untested";
    }).map(function (o) { return o.id; });
    requirePlan(choices(plan.options, allowed) &&
      (plan.add === undefined || choices(plan.add, allowed)) &&
      (plan.remove === undefined || choices(plan.remove, allowed)), "Unknown, duplicate or unavailable option");
    checkDependencies(plan.options, catalog);
    var packs = new Set(), dtb = "hdmi-off";
    catalog.options.forEach(function (o) {
      if (!plan.options.includes(o.id)) return;
      o.packs.forEach(function (p) { packs.add(p); });
      if (o.dtb) dtb = o.dtb;
    });
    requirePlan(choices(plan.packs, Array.from(packs)) && plan.packs.length === packs.size,
      "Pack list does not match the selected options");
    requirePlan(plan.dtb === undefined || plan.dtb === dtb, "HDMI setting does not match the selection");
    requirePlan(plan.background === undefined || ["default", "bird-theme"].includes(plan.background),
      "Unknown background");
    if (plan.backgroundColor !== undefined)
      requirePlan(plan.background === "bird-theme" && typeof plan.backgroundColor === "string" &&
        /^(none|#[a-fA-F0-9]{6})$/.test(plan.backgroundColor), "Invalid background color");
    requirePlan(plan.menu === undefined ||
      (typeof plan.menu === "string" && /^[a-z0-9][a-z0-9-]{0,95}$/.test(plan.menu)), "Invalid menu");
    requirePlan(catalog.offer.parts.background || !plan.background || plan.background === "default",
      "Menu backgrounds aren't available yet");
    requirePlan(!plan.menu || plan.menu === "list",
      "Other menu styles aren't available yet");
    requirePlan(plan.tiles === undefined || validTiles(plan.tiles, catalog.menu),
      "Home needs nine different tiles, Manage and Quit among them");
    requirePlan(plan.hide === undefined ||
      choices(plan.hide, catalog.menu.rows.map(function (r) { return r.id; })), "Unknown or repeated menu row");
    requirePlan(catalog.offer.parts.menu || !(plan.tiles || plan.hide), "The menu can't be changed here yet");
    return plan;
  }

  return { parse: parse, offered: offered, choiceFile: choiceFile,
    validTiles: validTiles, changeTile: changeTile, source: source, card: card, validRelease: validRelease };
})();
