// Put a card image together from published parts (docs/CHOICES.md).
//
// The parts are pieces of one finished image that holds every pack, made by
// kernel/rocknix/provision/card_parts.py. Gzip files can be joined end to end,
// so nothing is unpacked. A pack nobody chose becomes zeros. Only the clusters
// that list files or hold the choices and the home tiles are changed.
var birdCompose = (function () {
  "use strict";

  function fail(message) { throw new Error(message); }

  function gzip(stream) {
    return new Response(stream.pipeThrough(new CompressionStream("gzip"))).blob();
  }
  function zeros(size) {
    var block = new Uint8Array(1 << 20);
    return gzip(new ReadableStream({
      pull: function (c) {
        if (!size) return c.close();
        var n = Math.min(size, block.length);
        c.enqueue(block.subarray(0, n));
        size -= n;
      }
    }));
  }

  // Apps and languages are cut out of the image like packs, as app:ID and lang:CODE.
  function pieces(plan) {
    var all = Object.assign({}, plan.packs);
    Object.keys(plan.apps || {}).forEach(function (id) { all["app:" + id] = plan.apps[id]; });
    Object.keys(plan.languages || {}).forEach(function (id) { all["lang:" + id] = plan.languages[id]; });
    // In the image to make the card from, on no card (card_parts.py).
    Object.assign(all, plan.unused);
    return all;
  }

  // Bird/apps/installed.tsv for these apps (docs/APPS.md). A line nobody reads
  // fills the room, since the last one has to be the count. The page may offer more
  // apps than a card takes, so the limit is on what is chosen: APP_MOST in bird-app.h.
  function apps(plan, ids) {
    var lines = [].concat.apply([], ids.slice().sort().map(function (id) { return plan.apps[id].lines; }));
    if (Math.max(ids.length, lines.filter(function (line) { return line.startsWith("row"); }).length) > 64)
      fail("Too many apps and themes for one card. Remove some.");
    var text = "bird-apps 1\n" + lines.concat("pad\t").join("\n"), end = "\nend\t" + (lines.length + 1) + "\n";
    if (text.length + end.length > plan.list[1]) fail("Too many apps and themes for one card. Remove some.");
    return text.padEnd(plan.list[1] - end.length) + end;
  }

  // Edits one plain part in place. All offsets are the whole image's.
  function edit(bytes, at, plan, chosen, texts) {
    function inside(offset) { return offset >= at && offset < at + bytes.length; }
    var packs = pieces(plan);
    Object.keys(packs).forEach(function (id) {
      if (chosen.includes(id)) return;
      var pack = packs[id];
      // exFAT marks a removed file by clearing the top bit of each entry.
      pack.entries.forEach(function (offset) { if (inside(offset)) bytes[offset - at] &= 0x7f; });
      for (var i = 0, bit = pack.bits[1]; i < pack.bits[2]; i++, bit++) {
        var offset = pack.bits[0] + (bit >> 3);
        if (inside(offset)) bytes[offset - at] &= ~(1 << (bit & 7));
      }
    });
    Object.keys(texts).forEach(function (file) {
      var place = plan[file];
      if (!inside(place[0])) return;
      var room = bytes.subarray(place[0] - at, place[0] - at + place[1]);
      room.fill(32);
      room.set(texts[file]);
      room[room.length - 1] = 10;
    });
  }

  // The start archive's place in the boot drive's lists: ready bytes, and its
  // chain of clusters in both tables (kernel/rocknix/provision/first_start.py).
  function name(bytes, at, look) {
    function put(offset, value) { if (offset >= at && offset < at + bytes.length) bytes[offset - at] = value; }
    look.write.forEach(function (w) {
      for (var i = 0; i < w[1].length; i += 2) put(w[0] + i / 2, parseInt(w[1].slice(i, i + 2), 16));
    });
    look.chain.forEach(function (c) {
      for (var i = 0; i < c[2]; i++)
        for (var j = 0, next = i === c[2] - 1 ? 0x0fffffff : c[1] + i + 1; j < 4; j++) put(c[0] + 4 * i + j, next >> 8 * j & 255);
    });
  }

  // chosen: packs, apps as app:ID and languages as lang:CODE. texts is { choices, tiles, list, language, look, home, buttons, letters }: what
  // goes into those files of the card.
  // fast makes the card use the faster SD card speed. A build that offers it has the bytes to write for that
  // in plan.fast, as [offset, hex] like a look's write, and each first look has its own list.
  // read(file) resolves to an ArrayBuffer. Resolves to the .img.gz as a Blob.
  function compose(plan, chosen, texts, read, progress, fast) {
    if (plan.schema !== 1) fail("Unknown card format");
    var packs = pieces(plan);
    chosen.forEach(function (id) { if (!Object.hasOwn(packs, id)) fail(id + " isn't in this version"); });
    var bodies = {};
    Object.keys(texts).forEach(function (file) {
      bodies[file] = new TextEncoder().encode(texts[file]);
      if (bodies[file].length > plan[file][1]) fail("Too many choices for the card");
    });
    var wanted = plan.parts.filter(function (p) { return !p.pack || chosen.includes(p.pack); });
    var total = wanted.reduce(function (n, p) { return n + p.bytes; }, 0), done = 0;
    // The look for the first start, and what its files on the boot drive take.
    var id = new TextDecoder().decode(bodies.look || new Uint8Array()).trim(), first = plan.first;
    // Every new card greets its owner: where the build has the program that flies
    // him in, it starts in the look's place, and the look follows it (first_start.py).
    if (first && Object.hasOwn(first.looks, "welcome")) id = "welcome";
    var look = first && Object.hasOwn(first.looks, id) ? first.looks[id] : null;
    if (look) look.pieces.forEach(function (p) { if (p[0]) total += first.files[p[0]].bytes; });
    // Never a standard card for somebody who chose the fast speed: every byte of it has to have its place.
    var speed = !fast ? [] : (look || plan).fast;
    if (fast && (!speed || !speed.length) || !speed.every(function (w) {
      return wanted.some(function (p) { return p.at !== undefined && w[0] >= p.at && w[0] + w[1].length / 2 <= p.at + p.bytes; });
    })) fail("The fast SD card speed can\u2019t be set on this card. Choose Standard, or another theme.");

    function checked(part) {
      return read(part.file).then(function (body) {
        if (body.byteLength !== part.bytes) fail(part.file + " has the wrong size");
        return crypto.subtle.digest("SHA-256", body).then(function (hash) {
          var hex = Array.from(new Uint8Array(hash), function (b) { return b.toString(16).padStart(2, "0"); }).join("");
          if (hex !== part.sha256) fail(part.file + " is damaged");
          done += part.bytes;
          if (progress) progress(done, total);
          return body;
        });
      });
    }
    // The look's start archive, and zeros up to the end of its room.
    function start(room) {
      return look.pieces.concat([[null, room]]).reduce(function (before, p, i, all) {
        return before.then(function (blobs) {
          var size = i === all.length - 1 ? room : p[1];
          room -= size;
          if (!size) return blobs;
          return (p[0] ? checked(first.files[p[0]]) : zeros(size)).then(function (b) { return blobs.concat(b); });
        });
      }, Promise.resolve([])).then(function (blobs) { return new Blob(blobs); });
    }
    var out = [];
    return plan.parts.reduce(function (before, part) {
      return before.then(function () {
        if (!wanted.includes(part) || part.first && !look) return zeros(part.raw);
        if (part.first) return start(part.raw);
        return checked(part).then(function (body) {
          if (part.at === undefined) return new Blob([body]);
          var bytes = new Uint8Array(body);
          edit(bytes, part.at, plan, chosen, bodies);
          if (look) name(bytes, part.at, look);
          // Last, over what the look has written.
          name(bytes, part.at, { write: speed, chain: [] });
          return gzip(new Blob([bytes]).stream());
        });
      }).then(function (blob) { out.push(blob); });
    }, Promise.resolve()).then(function () { return new Blob(out, { type: "application/gzip" }); });
  }

  return { compose: compose, apps: apps };
})();
