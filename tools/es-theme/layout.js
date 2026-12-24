// SPDX-License-Identifier: GPL-2.0-or-later
// Turns the elements of one screen into what our program can draw at 720x480 (docs/ES_THEMES.md):
// a list from the bottom to the top. "still" things are painted into pictures by the converter,
// the others change with the selection and are drawn on the handheld. Whatever has no place in
// the small set is named in missing.
import { evaluate, inside } from './theme.js';

export const W = 720, H = 480;
const num = (v, d = 0) => { const n = parseFloat(v); return Number.isFinite(n) ? n : d; };
const pair = (v, d) => {
  if (v === undefined || v === '') return d;
  const p = String(v).trim().split(/[\s,]+/).map((x) => parseFloat(x));
  if (!Number.isFinite(p[0])) return d;
  return [p[0], Number.isFinite(p[1]) ? p[1] : p[0]];
};
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const yes = (v, d) => v === undefined ? d : /^(true|1)$/i.test(v);
// RRGGBB or RRGGBBAA as 0xAARRGGBB.
export function color(v, d) {
  if (v === undefined || !/^[0-9a-f]{6}([0-9a-f]{2})?$/i.test(String(v).trim())) return d === undefined ? 0xffffffff : d;
  v = String(v).trim();
  return ((v.length === 8 ? parseInt(v.slice(6), 16) : 255) * 0x1000000 + parseInt(v.slice(0, 6), 16)) >>> 0;
}
const alpha = (c) => c >>> 24;
const fade = (c, by) => (Math.round(alpha(c) * by) * 0x1000000 + (c & 0xffffff)) >>> 0;
const fontPx = (v, d) => clamp(num(v, d) * H, 6, 160);

function box(p, size, d = {}) {
  const at = pair(p.pos, d.pos || [0, 0]), o = pair(p.origin, d.origin || [0, 0]);
  const w = size[0] * W, h = size[1] * H;
  return { x: at[0] * W - o[0] * w, y: at[1] * H - o[1] * h, w, h, ox: o[0], oy: o[1], px: at[0] * W, py: at[1] * H };
}

const Z = { image: 30, video: 30, animation: 35, badges: 35, text: 40, datetime: 40, gamelistinfo: 45, rating: 45, carousel: 50, grid: 50, textlist: 50 };
const COVERS = /^(image|miximage|cover|3dbox|screenshot|titlescreen|fanart|video|backcover)$/;

export function layout(elements, view, ctx) {
  const missing = ctx.missing, ops = [];
  const miss = (what) => missing.set(what, (missing.get(what) || 0) + 1);
  let primary = null, help = null, status = null, clock = null;
  const pictures = [];
  elements.forEach((e, order) => {
    const p = e.props, kind = e.type;
    if (!yes(p.visible, true) || (p.opacity !== undefined && num(p.opacity, 1) <= 0)) return;
    if (['helpsystem', 'clock', 'systemstatus'].includes(kind) && ['none', 'menu'].includes(p.scope)) return;
    const z = num(p.zIndex, Z[kind] ?? 30), put = (op) => { op.z = z; op.order = order; ops.push(op); return op; };
    const opacity = clamp(num(p.opacity, 1), 0, 1);
    if (kind === 'image' || kind === 'video') image(e, p, kind, put, opacity);
    else if (kind === 'text' || kind === 'datetime' || kind === 'gamelistinfo') text(e, p, kind, put, opacity);
    else if (kind === 'badges') badges(p, put, opacity);
    else if (kind === 'carousel' || kind === 'grid' || kind === 'textlist') {
      if (primary) return;
      primary = put(kind === 'carousel' ? carousel(p) : kind === 'grid' ? grid(p) : list(p));
      primary.opacity = opacity;
      if (alpha(primary.back) || alpha(primary.backEnd))
        ops.push({ op: 'still', draw: 'fill', x: primary.x, y: primary.y, w: primary.w, h: primary.h, color: primary.back, colorEnd: primary.backEnd,
          vertical: primary.backVertical, z, order: order - 0.5 });
    } else if (kind === 'helpsystem') help = helpline(p);
    else if (kind === 'systemstatus') status = systemstatus(p);
    else if (kind === 'clock') clock = clockline(p);
    else if (kind === 'rating') { miss('star rating (birdOS has none)'); }
    else if (kind === 'animation') miss('animation (its place stays empty)');
    else if (!['gameselector', 'sound', 'transitions'].includes(kind)) miss(kind);
  });
  if (pictures.length) {
    // One picture per game: the box that asks for a box or a title first gets it.
    pictures.sort((a, b) => b.rank - a.rank || b.w * b.h - a.w * a.h);
    const [best, ...rest] = pictures;
    for (const other of rest) { ops.splice(ops.indexOf(other), 1); miss(`second picture of a game (${other.kind})`); }
    if (best.kind === 'fanart') miss('fan art (the game\'s one picture stands there)');
  }
  ops.sort((a, b) => a.z - b.z || a.order - b.order);
  for (const top of [help, status, clock]) if (top) { if (top.fill) ops.push({ ...top.fill, op: top.auto ? 'fill' : 'still' }); ops.push(top); }
  return { ops, primary };

  function image(e, p, kind, put, opacity) {
    const types = (p.imageType || '').split(/[\s,]+/).filter(Boolean);
    const size = pair(p.size), max = pair(p.maxSize ?? (kind === 'video' ? p.imageMaxSize ?? p.videoMaxSize : undefined));
    const crop = pair(p.cropSize ?? (kind === 'video' ? p.imageCropSize ?? p.videoCropSize : undefined));
    const min = pair(p.minSize);
    const mode = size ? 'size' : max ? 'contain' : crop ? 'cover' : min ? 'cover' : 'own';
    const area = size || max || crop || min || [0, 0], at = box(p, area);
    const file = p.path || p.staticImage || (types.length || kind === 'video' ? '' : p.default);
    const game = !p.path && view === 'gamelist' && (types.some((t) => COVERS.test(t)) || (kind === 'video' && !types.includes('none')) || p.game);
    const look = { mode, area: [area[0] * W, area[1] * H], px: at.px, py: at.py, ox: at.ox, oy: at.oy, opacity,
      color: color(p.color), colorEnd: color(p.colorEnd, color(p.color)), vertical: p.gradientType === 'vertical',
      saturation: clamp(num(p.saturation, 1), 0, 4), brightness: num(p.brightness), rotation: num(p.rotation), turn: pair(p.rotationOrigin, [.5, .5]),
      radius: Math.max(num(p.cornerRadius ?? p.imageCornerRadius ?? p.roundCorners) * W, 0), flipX: yes(p.flipHorizontal ?? p.flipX, false), flipY: yes(p.flipVertical ?? p.flipY, false),
      tile: yes(p.tile, false), tileSize: pair(p.tileSize, [0, 0]).map((v, i) => v * [W, H][i]), tileTop: p.tileVerticalAlignment === 'top',
      cropPos: pair(p.cropPos ?? p.imageCropPos, [.5, .5]), smooth: p.interpolation === 'linear' || yes(p.linearSmooth, false) };
    if (game && (mode !== 'own')) {
      const kindOf = types[0] || (kind === 'video' ? 'video' : 'image');
      const rank = types.length === 1 && types[0] === 'fanart' ? 0 : area[0] * area[1] > .8 ? 1 : /cover|3dbox|image|miximage/.test(kindOf) ? 4 : 3;
      if (look.rotation) miss('turned game picture');
      pictures.push(put({ op: 'gamepic', kind: kindOf, rank, x: at.x, y: at.y, w: at.w, h: at.h, ox: at.ox, oy: at.oy, mode: mode === 'size' && size[0] && size[1] ? 'size' : mode === 'cover' ? 'cover' : 'contain',
        opacity: opacity * alpha(look.color) / 255, radius: look.radius }));
      return;
    }
    if (types.length && !file) { miss(`game picture of kind ${types[0]}${view === 'system' ? ' on the system page' : ''}`); if (!p.default) return; }
    if (kind === 'video' && !file && !p.default) { miss('video on the system page'); return; }
    if (kind === 'video' && file) miss('video (its still picture is shown)');
    const from = ctx.exists(file) ? file : ctx.exists(p.default) ? p.default : '';
    if (!from) { if (ctx.standIn && file && mode !== 'own') put({ op: 'still', draw: 'image', file, lost: true, ...look }); return; }
    if (ctx.plain && yes(p.metadataElement, false)) return;
    if (!alpha(look.color) && !alpha(look.colorEnd)) return;
    put({ op: 'still', draw: 'image', file: from, ...look });
  }

  function text(e, p, kind, put, opacity) {
    const data = p.metadata || p.systemdata || '';
    const tone = fade(color(p.color, kind === 'gamelistinfo' ? 0xffffffff : 0xff000000), opacity);
    const back = fade(color(p.backgroundColor, 0), opacity);
    const size = pair(p.size, [0, 0]), at = box(p, size);
    const px = Math.max(fontPx(p.fontSize, .045), data === 'description' ? 13 : 0), spacing = num(p.lineSpacing, 1.5);
    const op = { x: at.px, y: at.py, ox: at.ox, oy: at.oy, w: at.w, h: at.h, font: p.fontPath || '', px, line: px * spacing, color: tone, back,
      margins: pair(p.backgroundMargins, [0, 0]).map((v) => v * W), radius: num(p.backgroundCornerRadius) * W,
      align: p.horizontalAlignment || (kind === 'gamelistinfo' ? 'left' : 'left'), valign: p.verticalAlignment || 'center',
      letters: p.letterCase || 'none', wrap: !yes(p.container, data === 'description') || p.containerType !== 'horizontal', glow: p.glow, rotation: num(p.rotation) };
    const system = { name: 'fullname', fullname: 'fullname', gamecount: 'games', gamecountGames: 'games', gamecountGamesNoText: 'gamesnumber',
      gamecountNoText: 'gamesnumber', gamecountFavorites: '', gamecountFavoritesNoText: '', source: '', sourceFullname: '' };
    const game = { name: 'name', description: 'about', developer: 'developer', publisher: 'publisher', genre: 'genre', players: 'players',
      releasedate: 'year', systemName: 'system', systemFullname: 'system', systemShortName: 'system', sourceSystemName: 'system', sourceSystemFullname: 'system' };
    if (op.rotation) { if (data) { miss('turned text that changes'); return; } }
    if (kind === 'gamelistinfo') { put({ op: 'text', bind: 'position', ...op }); return; }
    if (!alpha(tone) && !alpha(back)) return;
    if (data) {
      const bind = (p.metadata ? game : system)[data];
      if (view === 'system' && p.metadata) { miss('a game\'s details on the system page'); return; }
      if (!bind) { miss(`${p.metadata ? 'game' : 'system'} detail ${data}`); return; }
      if (bind === 'fullname' && ctx.title && !ctx.live) { put({ op: 'still', draw: 'text', text: ctx.title, ...op }); return; }
      if (bind === 'about') miss('game descriptions, unless the scraper has them');
      put({ op: 'text', bind, ...op });
      return;
    }
    if (kind === 'datetime') { miss('date'); return; }
    const words = (p.text || '').replace(/\\n/g, '\n').slice(0, 2000);
    if (!words.trim() && !alpha(back)) return;
    if (ctx.live && ctx.title && words.trim() === ctx.title) { put({ op: 'text', bind: 'fullname', ...op }); return; }
    put({ op: 'still', draw: 'text', text: words, ...op });
  }

  function badges(p, put, opacity) {
    const slots = (p.slots || 'all').split(/[\s,]+/);
    if (!slots.includes('all') && !slots.includes('favorite')) { miss('badges other than favorite'); return; }
    const size = pair(p.size, [.15, .2]), at = box(p, size);
    const lines = clamp(num(p.lines, 3), 1, 10), per = clamp(num(p.itemsPerLine, 4), 1, 10);
    const gap = pair(p.itemMargin, [.01, .01]);
    const w = (at.w - (per - 1) * gap[0] * W) / per, h = (at.h - (lines - 1) * gap[1] * H) / lines;
    const side = p.horizontalAlignment === 'right' ? at.w - Math.min(w, h) : p.horizontalAlignment === 'center' ? (at.w - Math.min(w, h)) / 2 : 0;
    if (Math.min(w, h) < 4) return;
    put({ op: 'favorite', file: p['customBadgeIcon:favorite'] || '', x: at.x + side, y: at.y, w: Math.min(w, h), h: Math.min(w, h),
      color: fade(color(p.badgeIconColor), opacity) });
  }

  function carousel(p) {
    const at = box(p, pair(p.size, [1, .2324]), { pos: [0, .38378] });
    let vertical = /^vertical/.test(p.type || ''), max = clamp(num(p.maxItemCount, 3), .5, 30);
    const item = pair(p.itemSize, [.25, .155]).map((v, i) => v * [W, H][i]);
    if (!item[0]) item[0] = item[1]; if (!item[1]) item[1] = item[0];
    let step = vertical ? at.h / max : at.w / max;
    if (/Wheel/.test(p.type || '')) {
      // A wheel becomes a straight row with the distance its items have beside the lit one.
      const far = Math.abs(pair(p.itemRotationOrigin, [-3, .5])[0] - .5) * (vertical ? item[0] : item[0]);
      step = Math.max(8, Math.sin(num(p.itemRotation, 7.5) * Math.PI / 180) * far);
      miss('wheel (a straight row stands there)');
      if (p.wheelHorizontalAlignment || p.wheelVerticalAlignment) p = { ...p, itemHorizontalAlignment: p.wheelHorizontalAlignment, itemVerticalAlignment: p.wheelVerticalAlignment };
    }
    const scale = clamp(num(p.itemScale, 1.2), .2, 3);
    // The reflection is left out, but it pushes the pictures up.
    const mirror = yes(p.reflections, false) && !vertical;
    if (mirror) miss('reflections');
    const c = color(p.color, 0xd8ffffff);
    const cross = vertical ? p.itemHorizontalAlignment : p.itemVerticalAlignment;
    const margins = pair(p.selectedItemMargins, [0, 0]).map((v) => v * (vertical ? H : W));
    const shift = pair(p.selectedItemOffset, [0, 0]);
    const stacking = p.itemStacking || 'centered';
    const types = (p.imageType || 'marquee').split(/[\s,]+/);
    return { op: 'carousel', ...at, vertical, step, itemW: item[0], itemH: item[1], scale, back: c, backEnd: color(p.colorEnd, c), backVertical: p.gradientType === 'vertical',
      cross: /left|top/.test(cross || '') ? 0 : /right|bottom/.test(cross || '') ? 2 : 1,
      shiftX: num(p.horizontalOffset) * at.w, shiftY: num(p.verticalOffset) * at.h - (!mirror ? 0 : /bottom/.test(cross || '') ? item[1] * scale : /top/.test(cross || '') ? 0 : item[1] / 2), offX: shift[0] * W, offY: shift[1] * H,
      before: margins[0], after: margins[1], dim: clamp(num(p.unfocusedItemOpacity, .5), .05, 1), stacking: /ascend/.test(stacking) ? 1 : /descend/.test(stacking) ? 2 : 0,
      items: item_(p, types), count: max };
  }

  // How one entry of a row or a grid is painted: a picture, or its name.
  function item_(p, types) {
    return { file: p.staticImage || '', fallback: p.defaultImage || '', fit: p.imageFit || 'contain', cropPos: pair(p.imageCropPos, [.5, .5]),
      radius: num(p.imageCornerRadius) * W, color: color(p.imageColor), colorEnd: color(p.imageColorEnd, color(p.imageColor)),
      selected: color(p.imageSelectedColor, color(p.imageColor)), selectedEnd: color(p.imageSelectedColorEnd ?? p.imageSelectedColor, color(p.imageColorEnd, color(p.imageColor))),
      vertical: p.imageGradientType === 'vertical', saturation: num(p.imageSaturation, 1) * num(p.unfocusedItemSaturation, 1), selectedSaturation: num(p.imageSaturation, 1),
      dimming: clamp(num(p.unfocusedItemDimming, 1), 0, 1), brightness: num(p.imageBrightness), relative: clamp(num(p.imageRelativeScale, 1), .2, 1),
      backImage: p.backgroundImage || '', backColor: color(p.backgroundColor, p.backgroundImage ? 0xffffffff : 0), backRelative: num(p.backgroundRelativeScale, 1), backRadius: num(p.backgroundCornerRadius) * W,
      font: p.fontPath || '', px: fontPx(p.fontSize, .085), line: fontPx(p.fontSize, .085) * num(p.lineSpacing, 1.5), textColor: color(p.textColor, 0xff000000),
      textSelected: color(p.textSelectedColor, color(p.textColor, 0xff000000)), textBack: color(p.textBackgroundColor, 0x00ffffff),
      textBackSelected: color(p.textSelectedBackgroundColor, color(p.textBackgroundColor, 0x00ffffff)), textRadius: num(p.textBackgroundCornerRadius) * W,
      textScale: num(p.textRelativeScale, 1), letters: p.letterCase || p.letterCaseAutoCollections || 'none', text: p.text || '', shadow: p.shadow, game: types.some((t) => COVERS.test(t)) || p.game, marquee: types.includes('marquee') };
  }

  function grid(p) {
    const at = box(p, pair(p.size, [1, .8]), { pos: [0, .1] });
    const item = pair(p.itemSize, [.15, .25]).map((v, i) => v < 0 ? -1 : v * [W, H][i]);
    if (item[0] < 0) item[0] = item[1]; if (item[1] < 0) item[1] = item[0];
    const scale = clamp(num(p.itemScale, 1.05), .5, 2);
    const edge = yes(p.scaleInwards, false) || scale < 1 ? [0, 0] : item.map((v) => v * (scale - 1) / 2);
    const given = pair(p.itemSpacing), gap = given ? given.map((v, i) => v * [W, H][i]) : [edge[0], edge[0]];
    if (given && num(given[0]) < 0) gap[0] = gap[1]; if (given && num(given[1]) < 0) gap[1] = gap[0];
    let columns = Math.max(1, Math.floor((at.w - 2 * edge[0] + gap[0] + .5) / (item[0] + gap[0])));
    const left = 0;
    let rows = (at.h - 2 * edge[1] + gap[1]) / (item[1] + gap[1]);
    if (!yes(p.fractionalRows, false)) rows = Math.max(1, Math.floor(rows + .01));
    const selector = p.selectorImage || '', sel = color(p.selectorColor, selector ? 0xffffffff : 0);
    return { op: 'grid', ...at, itemW: item[0], itemH: item[1], gapX: gap[0], gapY: gap[1], edgeX: edge[0], edgeY: edge[1] + left, columns, rows, scale,
      dim: clamp(num(p.unfocusedItemOpacity, 1), .05, 1), back: 0, backEnd: 0, selector, selectorColor: sel, selectorScale: num(p.selectorRelativeScale, 1),
      selectorRadius: num(p.selectorCornerRadius) * W, selectorLayer: p.selectorLayer || 'top', items: item_({ fontSize: .045, ...p }, (p.imageType || 'marquee').split(/[\s,]+/)) };
  }

  function list(p) {
    const at = box(p, pair(p.size, [1, .8]), { pos: [0, .1] });
    // Smaller than this can't be read on a 3.4 inch panel, however the theme has it.
    const px = Math.max(fontPx(p.fontSize, .045), 16), entry = Math.max(fontPx(p.fontSize, .045) * num(p.lineSpacing, 1.5), px * 1.3);
    const sel = color(p.selectorColor, 0xff333333), plain = color(p.primaryColor, 0xff0000ff), second = color(p.secondaryColor, 0xff00ff00);
    const back = pair(p.selectedBackgroundMargins, [0, 0]);
    return { op: 'list', ...at, font: p.fontPath || '', px, entry, rows: Math.max(1, Math.floor((at.h + (entry - px) / 2) / entry)),
      align: p.horizontalAlignment || 'left', margin: num(p.horizontalMargin) * W, color: plain, second, selected: color(p.selectedColor, plain), selectedSecond: color(p.selectedSecondaryColor, color(p.selectedColor, second)),
      selector: sel, selectorEnd: color(p.selectorColorEnd, sel), selectorVertical: p.selectorGradientType === 'vertical', selectorImage: p.selectorImagePath || '', selectorTile: yes(p.selectorImageTile, false),
      selX: num(p.selectorHorizontalOffset) * W, selY: num(p.selectorVerticalOffset) * H, selW: num(p.selectorWidth, at.w / W) * W, selH: Math.max(num(p.selectorHeight, entry / H) * H, num(p.selectorHeight, 1) * H > px * .7 ? px * 1.2 : 0),
      hug: color(p.selectedBackgroundColor, 0), hugLeft: back[0] * W, hugRight: back[1] * W, hugRadius: num(p.selectedBackgroundCornerRadius) * W,
      letters: p.letterCase || 'none', back: 0, backEnd: 0 };
  }

  function helpline(p) {
    const at = pair(p.pos, [.012, .9515]), o = pair(p.origin, [0, 0]);
    if (at[0] - o[0] * .1 > .98 || at[1] - o[1] * .05 > .985) return null; // put out of sight
    const px = fontPx(p.fontSize, .035), tone = fade(color(p.textColor, 0xff777777), num(p.opacity, 1)), icon = fade(color(p.iconColor, 0xff777777), num(p.opacity, 1));
    const pad = pair(p.backgroundHorizontalPadding, [0, 0]).map((v) => v * W), padV = pair(p.backgroundVerticalPadding, [0, 0]).map((v) => v * H);
    const back = color(p.backgroundColor, 0);
    return { op: 'help', x: at[0] * W, y: at[1] * H, ox: o[0], oy: o[1], font: p.fontPath || '', px: px * num(p.entryRelativeScale, 1), high: px, color: tone, icon,
      gap: num(p.entrySpacing, .00833) * W, between: num(p.iconTextSpacing, .00416) * W, letters: p.letterCase || 'uppercase', back, pad, padV, radius: num(p.backgroundCornerRadius) * W };
  }
  function systemstatus(p) {
    const at = pair(p.pos, [.982, .016]), o = pair(p.origin, [1, 0]), high = num(p.height, .035) * H;
    const pad = pair(p.backgroundHorizontalPadding, [0, 0]).map((v) => v * W), padV = pair(p.backgroundVerticalPadding, [0, 0]).map((v) => v * H);
    const entries = p.entries || 'all';
    if (!/all|battery/.test(entries)) return null;
    return { op: 'status', x: at[0] * W, y: at[1] * H, ox: o[0], oy: o[1], high, font: p.fontPath || '', px: high * num(p.textRelativeScale, .9), color: fade(color(p.color), num(p.opacity, 1)),
      gap: num(p.entrySpacing, .005) * W, back: color(p.backgroundColor, 0), pad, padV, radius: num(p.backgroundCornerRadius) * W };
  }
  function clockline(p) {
    const at = pair(p.pos, [.018, .016]), o = pair(p.origin, [0, 0]), size = pair(p.size, [0, 0]), px = fontPx(p.fontSize, .035);
    const pad = pair(p.backgroundHorizontalPadding, [0, 0]).map((v) => v * W), padV = pair(p.backgroundVerticalPadding, [0, 0]).map((v) => v * H);
    if (size[1] * H > px * 3) size[1] = 0; // "the whole screen" only says at which edge it stands
    return { op: 'clock', x: at[0] * W, y: at[1] * H, ox: o[0], oy: o[1], w: size[0] * W, h: size[1] * H, font: p.fontPath || '', px, align: p.horizontalAlignment || 'left',
      color: fade(color(p.color), num(p.opacity, 1)), back: color(p.backgroundColor, 0), pad, padV, radius: num(p.backgroundCornerRadius) * W };
  }
}

// ---- Batocera, Knulli, ROCKNIX: the same things under other names ----

// Says a screen of that kind in ES-DE's words, so that one layout serves both.
export function asEsde(result, view, ctx) {
  const missing = ctx.missing, miss = (what) => missing.set(what, (missing.get(what) || 0) + 1);
  const all = result[view], out = [], by = (name) => all.find((e) => e.name === name);
  const themed = (v) => typeof v === 'string' && v.includes('{themePath}') ? inside('', v.replace(/\{themePath\}\/?/g, './')) || '' : v;
  const logo = result.system.find((e) => e.name === 'logo' && e.props.path), logoFile = themed(logo?.props.path) || '';
  const known = (name) => name === 'system:image' || name === 'system:logo' ? (ctx.exists(logoFile) ? logoFile : '') : name === 'system:name' || name === 'system:fullName' ? ctx.title
    : name === 'system:theme' ? ctx.theme : name === 'system:manufacturer' || name === 'system:releaseYear' ? '' : name.startsWith('system:') ? '' : name === 'game:name' ? '\u0001' : '';
  // A condition or a text with {what:it} in it. What a handheld can't know counts as empty.
  const reckon = (text) => {
    const plain = String(text).replace(/\{([a-z]+:[A-Za-z]+)\}\.(empty|toUpper|toLower)\(\)/g, (_, n, f) => f === 'empty' ? (known(n) ? '0' : '1') : `{${n}}`)
      .replace(/exists\(\{([a-z]+:[A-Za-z]+)\}\)/g, (_, n) => known(n) ? '1' : '0').replace(/\{([a-z]+:[A-Za-z]+)\}/g, (_, n) => `"${known(n).replace(/"/g, '')}"`);
    return evaluate(plain, (n) => result.vars.get(n) ?? '');
  };
  const seen = (p) => {
    if (p.visible === undefined || /^(true|1)$/i.test(p.visible)) return true;
    if (/\{game:(rating|playcount|lastplayed|gametime|stars)\}/.test(p.visible)) return false; // known to nobody here
    if (/^(false|0|)$/i.test(p.visible)) return false;
    try { const v = reckon(p.visible); return !!v && v !== '0'; } catch { return false; }
  };
  const base = (e, extraZ) => {
    const p = { ...e.props };
    for (const k of ['path', 'fontPath', 'defaultImage']) if (p[k]) p[k] = themed(p[k]);
    for (const [k, v] of Object.entries(e.ends || {})) if (/^(opacity|pos|size|x|y|w|h|color|maxSize|zIndex)$/.test(k)) p[k] = v;
    const scale = num(e.ends?.scale ?? p.scale, 1);
    if (p.x !== undefined || p.y !== undefined) { const at = pair(p.pos, [0, 0]); p.pos = `${p.x ?? at[0]} ${p.y ?? at[1]}`; }
    if (p.w !== undefined || p.h !== undefined) { const at = pair(p.size, [0, 0]); p.size = `${p.w ?? at[0]} ${p.h ?? at[1]}`; }
    if (scale !== 1 && scale > 0) for (const k of ['size', 'maxSize', 'minSize']) if (p[k]) {
      const s = pair(p[k]), o = pair(p.origin, [0, 0]), at = pair(p.pos, [0, 0]);
      p.pos = `${at[0] + (o[0] - .5) * s[0] * (scale - 1)} ${at[1] + (o[1] - .5) * s[1] * (scale - 1)}`;
      p[k] = `${s[0] * scale} ${s[1] * scale}`;
    }
    p.zIndex = p.zIndex ?? String(extraZ);
    p.visible = seen(e.props) ? 'true' : 'false';
    if (p.alignment) p.horizontalAlignment = p.alignment;
    if (p.colorEnd && !p.gradientType) p.gradientType = 'horizontal';
    return p;
  };
  const words = (p) => ({ ...p, letterCase: yes(p.forceUppercase, false) ? 'uppercase' : p.letterCase, lineSpacing: p.lineSpacing || '1.5', color: p.color || '000000',
    glow: p.glowSize && num(p.glowSize) ? { size: num(p.glowSize), color: color(p.glowColor, 0) } : undefined });
  const sayable = (text) => { if (!/\{[a-z]+:|\?|\+/.test(text)) return text; try { return String(reckon(text)); } catch { return text.includes('{') ? '' : text; } };
  const extra = (e, z) => {
    const p = base(e, z);
    if (e.type === 'image') {
      if (/\{game:(image|thumbnail|video|fanart|boxart|titleshot)\}/.test(p.path || '')) { delete p.path; p.imageType = /fanart/.test(e.props.path) ? 'fanart' : 'cover'; }
      else if (/\{system:(image|logo)\}/.test(p.path || '')) p.path = logoFile;
      else if ((p.path || '').includes('{')) { miss('picture from outside the theme'); return; }
      out.push({ type: 'image', name: e.name, props: p });
    } else if (e.type === 'text') {
      const t = p.text || '';
      if (/^\s*\{game:([A-Za-z]+)\}\s*$/.test(t)) {
        const m = { name: 'name', description: 'description', desc: 'description', developer: 'developer', publisher: 'publisher', genre: 'genre', players: 'players', releaseyear: 'releasedate', releasedate: 'releasedate' }[RegExp.$1.toLowerCase()];
        if (m) out.push({ type: 'text', name: e.name, props: { ...words(p), text: '', metadata: m } }); else miss(`game detail ${RegExp.$1}`);
      } else if (/\{system:(total|gameCount|games)\}/i.test(t)) out.push({ type: 'text', name: e.name, props: { ...words(p), text: '', systemdata: 'gamecount' } });
      else out.push({ type: 'text', name: e.name, props: { ...words(p), text: sayable(t) } });
    } else if (['stackpanel', 'container', 'panel', 'control'].includes(e.type)) { if (p.visible === 'true') miss(`${e.type} (a box of parts)`); }
    else if (e.type === 'video') miss('video on the system page');
    else if (e.type !== 'import' && p.visible === 'true') miss(e.type);
  };
  const helpOf = by('help');
  if (helpOf) { const p = base(helpOf, 0); out.push({ type: 'helpsystem', name: 'help', props: { ...p, letterCase: 'uppercase' } }); }
  for (const e of result.screen || []) {
    if (e.name === 'clock' && seen(e.props)) { const p = base(e, 0), at = pair(p.pos, [.82, .92]); if (at[0] < 1 && at[1] < 1) out.push({ type: 'clock', name: 'clock', props: { ...p, color: p.color || '777777' } }); }
    if (e.type === 'batteryIndicator' && seen(e.props)) { const p = base(e, 0), s = pair(p.size, [.1, .03]), at = pair(p.pos, [.95, .01]); out.push({ type: 'systemstatus', name: 'battery', props: { color: p.color, pos: `${at[0] + s[0]} ${at[1]}`, origin: '1 0', height: String(Math.max(s[1], .03)) } }); }
  }
  if (!out.some((e) => e.type === 'systemstatus')) out.push({ type: 'systemstatus', name: 'battery', props: { color: by('help')?.props.textColor || '999999', height: '0.034', pos: '0.985 0.015' } });
  if (view === 'system') {
    for (const e of all) {
      if (e.extra) { extra(e, 10); continue; }
      if (e.name === 'systemInfo') {
        const p = base(e, 40), back = p.backgroundColor === undefined ? 'DDDDDDD8' : p.backgroundColor;
        if (!e.props.pos) { p.pos = '0 0.6157'; p.size = '1 0.06'; }
        if (!p.size) p.size = '1 0.06';
        out.push({ type: 'text', name: 'systemInfo', props: { ...words(p), horizontalAlignment: p.alignment || 'center', backgroundColor: back, systemdata: 'gamecount', fontSize: p.fontSize || '0.035' } });
      }
    }
    const c = by('systemcarousel') || all.find((e) => /carousel|imagegrid|textlist/.test(e.type));
    const say = by('logoText');
    if (c) {
      const p = base(c, 40), t = say ? words(base(say, 50)) : {};
      const type = c.type === 'textlist' ? 'textlist' : c.type === 'imagegrid' ? 'grid' : 'carousel';
      if (type === 'textlist') out.push({ type, name: 'systemcarousel', props: listOf(p) });
      else out.push({ type, name: 'systemcarousel', props: { ...p, type: p.type || 'horizontal', size: p.size || '1 0.2325', pos: p.pos || '0 0.38375', itemSize: p.logoSize || '0.25 0.155', itemScale: p.logoScale || '1.2',
        maxItemCount: p.maxLogoCount || '3', itemRotation: p.logoRotation, itemRotationOrigin: p.logoRotationOrigin, unfocusedItemOpacity: p.minLogoOpacity || '0.5',
        color: p.color || 'FFFFFFD8', itemHorizontalAlignment: p.logoAlignment, itemVerticalAlignment: p.logoAlignment, staticImage: ctx.exists(logoFile) ? logoFile : '',
        imageColor: logo?.props.color, imageColorEnd: logo?.props.colorEnd, imageSaturation: logo?.props.saturation, text: ctx.title, fontPath: t.fontPath, fontSize: t.fontSize || '0.06', textColor: t.color || '000000',
        letterCase: t.letterCase, shadow: /DropShadow/.test(JSON.stringify(c.kids || '')) } });
    }
    if (logo && !c) extra({ ...logo, extra: true }, 50);
  } else {
    const boxes = { md_image: ['cover', 30], md_video: ['cover', 31], md_thumbnail: ['cover', 35], md_marquee: ['marquee', 35], md_fanart: ['fanart', 20], md_boxart: ['cover', 35], md_titleshot: ['titlescreen', 35] };
    const texts = { md_name: 'name', md_description: 'description', md_developer: 'developer', md_publisher: 'publisher', md_genre: 'genre', md_players: 'players', md_releasedate: 'releasedate' };
    const hasLogo = by('logo') && seen(by('logo').props) && ctx.exists(themed(by('logo').props.path) || logoFile);
    for (const e of all) {
      if (e.extra && !['textlist', 'imagegrid', 'gamecarousel', 'carousel'].includes(e.type) && !(e.name in texts)) { extra(e, 10); continue; }
      if (e.name === 'background') out.push({ type: 'image', name: e.name, props: { size: '1 1', ...base(e, 0) } });
      else if (e.name === 'logo') { const p = base(e, 50); p.path = p.path || logoFile; if (!p.size && !p.maxSize) p.maxSize = '1 0.185'; if (!p.pos) { p.pos = '0.5 0'; p.origin = '0.5 0'; } out.push({ type: 'image', name: e.name, props: p }); }
      else if (e.name === 'logoText') { if (hasLogo) continue; const p = words(base(e, 50)); if (!p.pos) p.pos = '0 0.02'; if (!p.size) p.size = '1 0.12'; out.push({ type: 'text', name: e.name, props: { ...p, text: ctx.title, horizontalAlignment: p.alignment || 'center' } }); }
      else if (boxes[e.name]) {
        const p = base(e, boxes[e.name][1]);
        if (!p.pos || !(p.maxSize || p.size || p.minSize) || p.visible === 'false') continue;
        if (!e.props.origin) p.origin = '0.5 0.5';
        if (p.path && ctx.exists(p.path)) p.default = p.path;
        out.push({ type: 'image', name: e.name, props: { ...p, path: '', imageType: boxes[e.name][0] } });
      } else if (texts[e.name]) { const p = words(base(e, 40)); if (p.pos) out.push({ type: 'text', name: e.name, props: { ...p, text: '', metadata: texts[e.name], verticalAlignment: p.verticalAlignment || (e.name === 'md_description' ? 'top' : 'center') } }); }
      else if (/^md_lbl_/.test(e.name)) { const p = words(base(e, 40)); if (p.pos && p.text) out.push({ type: 'text', name: e.name, props: p }); }
      else if (e.name === 'gamelist' || e.type === 'textlist') { if (seen(e.props)) out.push({ type: 'textlist', name: 'gamelist', props: listOf(base(e, 20)) }); }
      else if (e.type === 'imagegrid' && seen(e.props)) out.push({ type: 'grid', name: 'gamegrid', props: gridOf(e) });
      else if (e.type === 'gamecarousel' && seen(e.props)) { const p = base(e, 20); out.push({ type: 'carousel', name: 'gamecarousel', props: { ...p, itemSize: p.logoSize || '0.25 0.155', itemScale: p.logoScale || '1.2', maxItemCount: p.maxLogoCount || '3', unfocusedItemOpacity: p.minLogoOpacity || '0.5', itemHorizontalAlignment: p.logoAlignment, itemVerticalAlignment: p.logoAlignment, color: p.color || '00000000', imageType: 'cover', textColor: 'ffffff' } }); }
      else if (e.name === 'md_rating') miss('star rating (birdOS has none)');
    }
  }
  return out;

  function listOf(p) {
    const px = num(p.fontSize, .045);
    return { ...p, size: p.size || '1 0.8', pos: p.pos || '0 0.2', horizontalAlignment: p.alignment || 'center', primaryColor: p.primaryColor || '0000FF', selectorColor: p.selectorColor || '000000',
      selectorHeight: p.selectorHeight || String(px * num(p.lineSpacing, 1.5)), selectorVerticalOffset: p.selectorOffsetY, letterCase: p.forceUppercase === 'false' || p.forceUppercase === undefined ? 'none' : yes(p.forceUppercase) ? 'uppercase' : 'none',
      selectorGradientType: p.selectorGradientType, lineSpacing: p.lineSpacing || '1.5' };
  }
  function gridOf(e) {
    const p = base(e, 20), auto = pair(p.autoLayout, [0, 0]), size = pair(p.size, [1, .8]), gap = pair(p.margin, [.01, .01]);
    const tile = by('default')?.props || {}, lit = by('selected')?.props || {}, name = by('gridtile')?.props || {}, nameLit = by('gridtile:selected')?.props || {};
    const pad = String(p.padding || '').split(/\s+/).map((v) => num(v)), side = pad.length === 4 ? [pad[0], pad[1], pad[2], pad[3]] : [0, 0, 0, 0];
    const room = [size[0] - side[0] - side[2], size[1] - side[1] - side[3]];
    let across = auto[0], down = auto[1] || 2;
    if (!across) across = Math.max(1, Math.round((room[0] * W) / (room[1] * H / down)));
    const item = [(room[0] - (across - 1) * gap[0]) / across, (room[1] - (down - 1) * gap[1]) / down], at = pair(p.pos, [0, .1]);
    return { zIndex: p.zIndex, visible: p.visible, pos: `${at[0] + side[0]} ${at[1] + side[1]}`, size: `${room[0]} ${room[1]}`, itemSize: `${item[0]} ${item[1]}`, itemSpacing: `${gap[0]} ${gap[1]}`,
      itemScale: '1', imageType: 'cover', imageFit: lit.selectionMode === 'full' ? 'contain' : 'contain', backgroundColor: tile.backgroundColor || tile.backgroundCenterColor, selectorColor: lit.backgroundCenterColor || lit.backgroundColor || 'ffffff40',
      selectorLayer: 'bottom', textColor: name.color || 'ffffffb0', textSelectedColor: nameLit.color || 'ffffff', fontSize: '0.035', fontPath: name.fontPath };
  }
}
