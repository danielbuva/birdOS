// The menu's colours from a picture, for the page (docs/START_PICTURE.md).
// The same sums as kernel/rocknix/provision/themes.py, which explains them and
// does them on the handheld; test-start-picture.py compares the two. The idea of
// colouring the whole interface from the wallpaper is end-4's dots-hyprland
// (GPL-3.0). This is our own code and takes nothing from theirs.
(function (root) {
  "use strict";
  // (lightness as a grey of this value, how much colour of 256, which hue)
  var ROLES = [["background", 20, 150, 0], ["panel", 228, 70, 0], ["menu_panel", 30, 150, 0],
    ["menu_shadow", 12, 120, 0], ["selected", 228, 200, 1], ["primary", 228, 40, 0],
    ["muted", 180, 110, 0], ["inert", 112, 90, 0], ["sidebar", 228, 200, 1],
    ["ink", 30, 150, 0], ["charging", null, 0, 0], ["well", 44, 150, 0]];
  var CHARGING = 0x588968, BINS = 24, MAGIC = "BCOLORS1";
  function div(a, b) { return Math.floor(a / b); }
  function light(c) { return 2126 * c[0] * c[0] + 7152 * c[1] * c[1] + 722 * c[2] * c[2]; }
  function sqrtRound(n) { var r = Math.floor(Math.sqrt(n)); return r + (n - r * r > r ? 1 : 0); }
  function atLight(c, target) {
    var now = light(c);
    return c.map(function (v) {
      return now >= target ? sqrtRound(div(v * v * target, now))
        : sqrtRound(v * v + div((65025 - v * v) * (target - now), 650250000 - now));
    });
  }
  // data: a 720x480 picture as a canvas gives it, four bytes a pixel.
  function hues(data) {
    var bins = [], seen = 0, total = 0, x, y, i;
    for (i = 0; i < BINS; i++) bins.push([0, 0, 0, 0, 0]);
    for (y = 0; y < 480; y += 4) {
      for (x = 0; x < 720; x += 4) {
        var at = (y * 720 + x) * 4, r = data[at], g = data[at + 1], b = data[at + 2];
        var most = Math.max(r, g, b), chroma = most - Math.min(r, g, b);
        seen++;
        if (chroma < 24 || most < 40) continue;
        var hue = most === r ? div((g - b) * 256 + 1536 * chroma, chroma) % 1536
          : most === g ? div((b - r) * 256 + 512 * chroma, chroma)
          : div((r - g) * 256 + 1024 * chroma, chroma);
        var found = bins[div(hue, 64)];
        found[0] += chroma; found[1] += 1;
        found[2] += r * chroma; found[3] += g * chroma; found[4] += b * chroma;
        total += chroma;
      }
    }
    var grey = [[128, 128, 128], 0];
    if (total < seen * 6) return [grey, grey];
    var score = bins.map(function (b, n) { return bins[(n + BINS - 1) % BINS][0] + 2 * b[0] + bins[(n + 1) % BINS][0]; });
    function colour(n) {
      var sum = [0, 1, 2, 3, 4].map(function (k) {
        return bins[(n + BINS - 1) % BINS][k] + bins[n][k] + bins[(n + 1) % BINS][k];
      });
      var mean = [2, 3, 4].map(function (k) { return div(sum[k], sum[0]); });
      var low = Math.min.apply(null, mean), high = Math.max.apply(null, mean);
      var pure = high > low ? mean.map(function (c) { return div((c - low) * 255, high - low); }) : [128, 128, 128];
      return [pure, Math.min(256, div(sum[0], sum[1]) * 3)];
    }
    var main = score.indexOf(Math.max.apply(null, score)), second = -1;
    for (i = 0; i < BINS; i++) {
      var apart = Math.min((i - main + BINS) % BINS, (main - i + BINS) % BINS);
      if (apart >= 5 && score[i] >= Math.max(1, div(score[main], 5)) && (second < 0 || score[i] > score[second])) second = i;
    }
    return [colour(main), colour(second < 0 ? main : second)];
  }
  function menuColors(data) {
    var found = hues(data);
    return ROLES.map(function (role) {
      if (role[1] === null) return CHARGING;
      var pure = found[role[3]][0], mix = div(role[2] * found[role[3]][1], 256);
      var c = atLight(pure.map(function (v) { return div(128 * (256 - mix) + v * mix, 256); }),
        light([role[1], role[1], role[1]]));
      return c[0] * 65536 + c[1] * 256 + c[2];
    });
  }
  // What follows the picture in the file the menu reads, as hexadecimal.
  function trailerHex(colors) {
    var hex = "";
    for (var i = 0; i < MAGIC.length; i++) hex += MAGIC.charCodeAt(i).toString(16);
    colors.forEach(function (c) {
      [c & 255, (c >> 8) & 255, (c >> 16) & 255, 0].forEach(function (b) { hex += (256 + b).toString(16).slice(1); });
    });
    return hex;
  }
  var api = { roles: ROLES.map(function (r) { return r[0]; }), menuColors: menuColors, trailerHex: trailerHex };
  if (typeof module !== "undefined") module.exports = api; else root.birdColors = api;
})(this);
