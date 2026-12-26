// A build as a short code to type into the installer, and back. The code holds the choices themselves, as the link does,
// so nothing is stored anywhere. converter/build.go reads the same codes.
//
// Letters are 0-9 and A-Z without I, L, O and U. The first is the preset, then two for each choice: its number in
// codes.json, which only grows. Number 1023 is followed by the tiles of Home, one letter each, with their count first.
// The last two are a check. The build's name is not in it.
var birdCode = (function () {
  "use strict";
  var LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ", TILES = 1023;

  // Keys with one value, beside look and start. A key that isn't here can't be told in a code.
  var WORDS = ["home", "buttons", "letters"];
  var KEYS = WORDS.concat("p", "own", "add", "del", "tiles", "hide", "apps", "look", "lang", "start", "name");

  function check(values) {
    var sum = values.reduce(function (n, v) { return (n * 33 + v + 1) % 1021; }, 7);
    return [sum >> 5, sum & 31];
  }
  function list(q, key) { return (q.get(key) || "").split(",").filter(Boolean); }

  // text is the link's part after the #. Returns "" when something in it has no number.
  function encode(text, codes) {
    var q = new URLSearchParams(text.replace(/^#/, "")), look = q.get("look"), start = q.get("start"), ok = true;
    var items = [].concat(q.get("own") === "1" ? ["own"] : [],
      look ? ["look " + look] : [], start ? ["start " + start] : []);
    ["add", "del", "apps", "hide", "lang"].forEach(function (key) {
      list(q, key).forEach(function (id) {
        // The chosen look is among the apps, and the language of the start among the languages.
        if (!(key === "apps" && id === look || key === "lang" && id === start)) items.push(key + " " + id);
      });
    });
    WORDS.forEach(function (key) { if (q.get(key)) items.push(key + " " + q.get(key)); });
    q.forEach(function (value, key) { if (!KEYS.includes(key)) ok = false; });
    function at(all, id) { var n = all.indexOf(id); if (n < 0) ok = false; return n; }
    var values = [at(codes.presets, q.get("p") || "standard")];
    items.map(function (i) { return at(codes.items, i); }).sort(function (a, b) { return a - b; })
      .forEach(function (n) { values.push(n >> 5, n & 31); });
    var tiles = list(q, "tiles");
    if (tiles.length) values.push(TILES >> 5, TILES & 31, tiles.length);
    tiles.forEach(function (id) { values.push(at(codes.roots, id)); });
    if (!ok || tiles.length > 31) return "";
    return values.concat(check(values)).map(function (v) { return LETTERS[v]; }).join("").replace(/(.{4})(?=.)/g, "$1-");
  }

  // Returns the text, or "" for a code with a mistake in it.
  function decode(code, codes) {
    var values = code.toUpperCase().replace(/O/g, "0").replace(/[IL]/g, "1").replace(/[\s-]/g, "").split("")
      .map(function (c) { return LETTERS.indexOf(c); });
    if (values.length < 3 || values.includes(-1)) return "";
    var end = values.splice(-2), sum = check(values), out = { add: [], del: [], tiles: [], hide: [], apps: [], lang: [] }, one = {};
    if (sum[0] !== end[0] || sum[1] !== end[1] || !codes.presets[values[0]]) return "";
    for (var i = 1; i < values.length; i += 2) {
      var n = values[i] * 32 + values[i + 1], item = codes.items[n];
      if (n === TILES) {
        var count = values[i + 2];
        if (i + 3 + count !== values.length) return "";
        out.tiles = values.slice(i + 3).map(function (v) { return codes.roots[v]; });
        if (out.tiles.includes(undefined)) return "";
        break;
      }
      if (!item) return "";
      var key = item.split(" ")[0], id = item.split(" ")[1];
      if (out[key]) out[key].push(id); else one[key] = id || "1";
      if (key === "look") out.apps.push(id);
      if (key === "start") out.lang.push(id);
    }
    return "#p=" + codes.presets[values[0]] + (one.own ? "&own=1" : "") +
      Object.keys(out).map(function (k) {
        var ids = k === "tiles" ? out[k] : out[k].sort();
        return (ids.length ? "&" + k + "=" + ids : "") + (k === "apps" && one.look ? "&look=" + one.look : "") +
          (k === "lang" && one.start ? "&start=" + one.start : "");
      }).join("") + WORDS.map(function (k) { return one[k] ? "&" + k + "=" + one[k] : ""; }).join("");
  }
  return { encode: encode, decode: decode };
})();
if (typeof module !== "undefined") module.exports = birdCode;
