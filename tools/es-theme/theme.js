// SPDX-License-Identifier: GPL-2.0-or-later
// Reads a theme for ES-DE or for the EmulationStation of Batocera, Knulli and ROCKNIX, and
// says for one system what its two screens hold: every element with its last word on every
// property. It draws nothing and opens nothing outside the theme (docs/ES_THEMES.md).
import { parseXml } from './xml.js';

const MAX_INCLUDES = 400, MAX_VALUE = 8192;

// "a/./b/../c" inside the theme. null: it would leave it.
export function inside(base, path) {
  const out = path.startsWith('/') ? null : base ? base.split('/') : [];
  if (!out || path.startsWith('~') || path.includes('\\') || path.includes('\0')) return null;
  for (const part of path.split('/')) {
    if (!part || part === '.') continue;
    if (part !== '..') out.push(part);
    else if (!out.length) return null;
    else out.pop();
  }
  return out.join('/');
}
const folder = (path) => path.slice(0, Math.max(0, path.lastIndexOf('/')));

// ---- numbers and conditions of the Batocera kind ----

export function evaluate(text, vars) {
  const token = /\s*(?:(\d+\.?\d*|\.\d+)|"([^"]*)"|'([^']*)'|\$\{([^}]*)\}|(&&|\|\||==|!=|<=|>=|[-+*\/%()<>!,?:])|([A-Za-z_][\w.]*))/y;
  const all = [];
  let at = 0;
  while (at < text.length && text.slice(at).trim()) {
    token.lastIndex = at;
    const m = token.exec(text);
    if (!m || all.length > 400) throw new Error('not an expression');
    at = token.lastIndex;
    if (m[1] !== undefined) all.push({ value: parseFloat(m[1]) });
    else if (m[2] !== undefined || m[3] !== undefined) all.push({ value: m[2] ?? m[3] });
    else if (m[4] !== undefined) all.push({ value: vars(m[4]) });
    else if (m[5]) all.push({ op: m[5] });
    else if (m[6] === 'true' || m[6] === 'false') all.push({ value: m[6] === 'true' ? 1 : 0 });
    else all.push({ name: m[6].toLowerCase() });
  }
  let i = 0, deep = 0;
  const op = (...which) => all[i]?.op && which.includes(all[i].op) ? all[i++].op : null;
  const number = (v) => typeof v === 'number' ? v : v === 'true' ? 1 : v === 'false' || v === '' ? 0 : parseFloat(v);
  const same = (a, b) => typeof a === 'string' && typeof b === 'string' ? a === b
    : Number.isNaN(number(a)) || Number.isNaN(number(b)) ? String(a) === String(b) : number(a) === number(b);
  const calls = {
    min: (a, b) => Math.min(number(a), number(b)), max: (a, b) => Math.max(number(a), number(b)),
    empty: (a) => a === '' ? 1 : 0, lower: (a) => String(a).toLowerCase(), upper: (a) => String(a).toUpperCase(),
    trim: (a) => String(a).trim(), floor: (a) => Math.floor(number(a)), int: (a) => Math.trunc(number(a)),
    contains: (a, b) => String(a).includes(String(b)) ? 1 : 0, startswith: (a, b) => String(a).startsWith(String(b)) ? 1 : 0,
  };
  function unit() {
    if (++deep > 60) throw new Error('not an expression');
    let v;
    if (op('(')) { v = any(); if (!op(')')) throw new Error('not an expression'); }
    else if (op('!')) v = number(unit()) ? 0 : 1;
    else if (op('-')) v = -number(unit());
    else if (op('+')) v = number(unit());
    else if (all[i]?.name) {
      const call = calls[all[i++].name], args = [];
      if (!call || !op('(')) throw new Error('not an expression');
      if (!op(')')) { do args.push(any()); while (op(',')); if (!op(')')) throw new Error('not an expression'); }
      v = call(...args);
    } else if (all[i] && 'value' in all[i]) v = all[i++].value;
    else throw new Error('not an expression');
    deep--;
    return v;
  }
  function chain(next, table) {
    return () => {
      let v = next(), which;
      while ((which = op(...Object.keys(table)))) v = table[which](v, next());
      return v;
    };
  }
  const times = chain(unit, { '*': (a, b) => number(a) * number(b), '/': (a, b) => number(a) / number(b), '%': (a, b) => number(a) % number(b) });
  const plus = chain(times, { '+': (a, b) => typeof a === 'string' && Number.isNaN(number(a)) ? a + b : number(a) + number(b), '-': (a, b) => number(a) - number(b) });
  const less = chain(plus, { '<': (a, b) => +(number(a) < number(b)), '>': (a, b) => +(number(a) > number(b)), '<=': (a, b) => +(number(a) <= number(b)), '>=': (a, b) => +(number(a) >= number(b)) });
  const equal = chain(less, { '==': (a, b) => +same(a, b), '!=': (a, b) => +!same(a, b) });
  const both = chain(equal, { '&&': (a, b) => number(a) && number(b) ? 1 : 0 });
  const either = chain(both, { '||': (a, b) => number(a) || number(b) ? 1 : 0 });
  function any() {
    const v = either();
    if (!op('?')) return v;
    const yes = any();
    if (!op(':')) throw new Error('not an expression');
    const no = any();
    return number(v) ? yes : no;
  }
  const value = any();
  if (i !== all.length) throw new Error('not an expression');
  return value;
}

// ---- what a theme offers ----

const SHAPES = { '16:9': 16 / 9, '16:10': 1.6, '3:2': 1.5, '4:3': 4 / 3, '5:4': 1.25, '5:3': 5 / 3, '8:7': 8 / 7, '1:1': 1,
  '19.5:9': 19.5 / 9, '20:9': 20 / 9, '21:9': 21 / 9, '32:9': 32 / 9 };

function label(node) {
  const own = node.kids.find((k) => k.tag === 'label' && (!k.attr.language || k.attr.language === 'en_US'));
  return (own?.text || node.attr.name || '').slice(0, 80);
}

export function openTheme(files) {
  const read = new Map();
  const doc = (path) => {
    if (!read.has(path)) {
      let top;
      try { top = parseXml(files.text(path).replace(/^\ufeff/, '')); } catch (error) { top = { error: `${path}: ${error.message}` }; }
      read.set(path, top);
    }
    return read.get(path);
  };
  if (!files.has('theme.xml') && !files.list().some((p) => /^[^/]+\/theme\.xml$/.test(p))) throw new Error('no theme.xml: this is not a theme');
  const theme = { files, doc, problems: new Map() };
  if (files.has('capabilities.xml')) {
    const caps = doc('capabilities.xml');
    if (caps.error) throw new Error(caps.error);
    const root = caps.kids.find((k) => k.tag === 'themeCapabilities');
    const of = (tag) => root ? root.kids.filter((k) => k.tag === tag) : [];
    theme.kind = 'es-de';
    theme.title = of('themeName')[0]?.text || '';
    theme.variants = of('variant').filter((v) => v.attr.name && v.kids.find((k) => k.tag === 'selectable')?.text !== 'false')
      .map((v) => ({ name: v.attr.name, label: label(v) }));
    theme.schemes = of('colorScheme').filter((v) => v.attr.name).map((v) => ({ name: v.attr.name, label: label(v) }));
    theme.fontSizes = of('fontSize').map((v) => v.text);
    theme.languages = of('language').map((v) => v.text);
    theme.ratios = of('aspectRatio').map((v) => v.text);
    const near = (r) => Math.abs(Math.log(SHAPES[r] / 1.5));
    theme.ratio = theme.ratios.filter((r) => SHAPES[r]).sort((a, b) => near(a) - near(b))[0] || '';
  } else {
    theme.kind = 'batocera';
    theme.title = '';
    theme.subsets = [];
    theme.views = [];
  }
  return theme;
}

// ---- one system's screens ----

const LIST = /[\s,]+/;
const names = (text) => (text || '').split(LIST).filter(Boolean);
const PATHS = new Set(['path', 'default', 'defaultImage', 'defaultFolderImage', 'staticImage', 'selectorImage', 'selectorImagePath',
  'backgroundImage', 'fontPath', 'filledPath', 'unfilledPath', 'customIcon', 'customBadgeIcon', 'customButtonIcon',
  'customControllerIcon', 'customFolderLinkIcon', 'gameOverridePath', 'gameImage', 'folderImage', 'logo', 'scrollSound']);
const KEYED = { customIcon: 'icon', customBadgeIcon: 'badge', customButtonIcon: 'button', customControllerIcon: 'controller' };

// system: { theme, name, fullName, collection ('' or 'auto'), more: {} }
// pick: { variant, scheme, fontSize, subsets: {}, view }
export function resolve(theme, system, pick = {}) {
  return theme.kind === 'es-de' ? resolveEsde(theme, system, pick) : resolveBatocera(theme, system, pick);
}

function starter(theme, vars) {
  const note = (text) => theme.problems.set(text, (theme.problems.get(text) || 0) + 1);
  const fill = (text) => {
    let out = String(text);
    for (let round = 0; round < 8 && out.includes('${'); round++) {
      const next = out.replace(/\$\{([^${}]*)\}/g, (_, name) => vars.get(name) ?? '');
      if (next === out) break;
      out = next;
      if (out.length > MAX_VALUE) throw new Error('a value grows without end');
    }
    return out;
  };
  return { note, fill };
}

function resolveEsde(theme, system, pick) {
  const vars = new Map();
  const auto = system.collection === 'auto';
  for (const [key, value] of [['name', system.name], ['fullName', system.fullName], ['theme', system.theme]]) {
    vars.set(`system.${key}`, value);
    vars.set(`system.${key}.autoCollections`, auto ? value : '');
    vars.set(`system.${key}.noCollections`, auto ? '' : value);
    vars.set(`system.${key}.customCollections`, '');
  }
  const variant = pick.variant ?? theme.variants[0]?.name ?? '';
  const scheme = pick.scheme ?? theme.schemes[0]?.name ?? '';
  const size = pick.fontSize ?? (theme.fontSizes.includes('medium') ? 'medium' : theme.fontSizes[0] ?? '');
  const { note, fill } = starter(theme, vars);
  const views = { system: new Map(), gamelist: new Map() };
  let included = 0;

  const variables = (node) => { for (const v of node.kids) if (v.text) vars.set(v.tag, fill(v.text)); };
  const picked = (node, name, all) => { const list = names(node.attr.name); return list.includes(name) || (all && list.includes('all')); };
  function view(node, base) {
    for (const which of names(node.attr.name)) {
      if (!Object.hasOwn(views, which)) continue;
      for (const element of node.kids)
        for (const name of names(element.attr.name)) {
          const key = `${element.tag}_${name}`;
          let to = views[which].get(key);
          if (!to) views[which].set(key, to = { type: element.tag, name, props: Object.create(null), kids: [] });
          for (const prop of element.kids) set(to.props, prop, fill(prop.text), base);
        }
    }
  }
  function set(props, node, value, base) {
    let key = node.tag;
    if (KEYED[key]) key = `${key}:${node.attr[KEYED[key]] || ''}`;
    if (PATHS.has(node.tag)) {
      const path = value && inside(base, value);
      if (value && path === null) note(`path outside the theme: ${value.slice(0, 80)}`);
      props[key] = path || '';
    } else props[key] = value;
  }
  function block(node, path) {
    const base = folder(path), of = (tag) => node.kids.filter((k) => k.tag === tag);
    const chosen = [['variables', () => true], ['colorScheme', (n) => picked(n, scheme)], ['fontSize', (n) => picked(n, size)],
      ['language', (n) => picked(n, 'en_US')]];
    for (const [tag, wanted] of chosen)
      for (const n of of(tag)) if (wanted(n)) {
        if (tag === 'variables') variables(n);
        else for (const inner of n.kids) if (inner.tag === 'variables') variables(inner); else if (inner.tag === 'include') include(inner, base);
      }
    for (const n of of('include')) include(n, base);
    for (const n of of('view')) view(n, base);
    for (const n of of('variant')) if (picked(n, variant, true)) block(n, path);
    for (const n of of('aspectRatio')) if (picked(n, theme.ratio)) block(n, path);
  }
  function include(node, base) {
    const path = inside(base, fill(node.text));
    if (!path || !theme.files.has(path)) return;
    file(path);
  }
  function file(path) {
    if (++included > MAX_INCLUDES) throw new Error('too many includes');
    const top = theme.doc(path);
    if (top.error) { note(top.error); return; }
    const root = top.kids.find((k) => k.tag === 'theme');
    if (root) block(root, path);
  }
  const own = `${system.theme}/theme.xml`;
  file(theme.files.has(own) ? own : 'theme.xml');
  const sorted = (map) => [...map.entries()].sort((a, b) => a[0] < b[0] ? -1 : 1).map((e) => e[1]);
  return { system: sorted(views.system), gamelist: sorted(views.gamelist), vars };
}

// ---- Batocera, Knulli, ROCKNIX, RetroBat; older themes of RetroPie and Recalbox ----

const BASE_VIEWS = ['system', 'basic', 'detailed', 'grid', 'video', 'gamecarousel', 'menu', 'screen', 'splash'];
const AUTO_EXTRA = new Set(['imagegrid', 'panel', 'stackpanel', 'container', 'control', 'itemTemplate', 'gamecarousel', 'webimage']);

function resolveBatocera(theme, system, pick) {
  const vars = new Map(Object.entries({
    'system.name': system.name, 'system.fullName': system.fullName, 'system.theme': system.theme,
    'system.manufacturer': '', 'system.releaseYear': '', 'system.releaseYearOrNull': '', 'system.hardwareType': '', 'system.group': '',
    'system.sortedBy': '', 'system.command': '', 'system.cheevos': 'false', 'system.netplay': 'false', 'system.savestates': 'false',
    'screen.width': '720', 'screen.height': '480', 'screen.ratio': '3/2', 'screen.vertical': 'false', 'global.architecture': 'h700',
    'global.help': 'true', 'global.clock': 'true', 'global.cheevos': 'false', 'global.netplay': 'false', 'global.language': 'en_US',
    'cheevos.username': '', 'global.cheevos.username': '', 'global.netplay.username': '', lang: 'en', region: 'us', root: '.', themePath: '.', currentPath: '.', ...system.more,
  }));
  const { note, fill } = starter(theme, vars);
  const views = new Map(BASE_VIEWS.map((name) => [name, { map: new Map(), bases: [] }]));
  const usual = new Map();
  let included = 0, version = 7, first = null;
  const variable = (name) => { const v = vars.get(name) ?? ''; return v === 'true' ? 1 : v === 'false' ? 0 : /^-?\d+(\.\d+)?$/.test(v) ? parseFloat(v) : v; };
  const chosen = (subset) => pick.subsets?.[subset] ?? usual.get(subset) ?? '';
  const flag = (node, name, truth) => !(name in node.attr) || !/^(true|false)$/.test(node.attr[name]) || (node.attr[name] === 'true') === truth;

  function applies(node) {
    const a = node.attr;
    if ('lang' in a && !names(a.lang.replaceAll('|', ',')).some((l) => /^en(_US)?$/i.test(l))) return false;
    if ('region' in a && !names(a.region.replaceAll('|', ',')).includes('us')) return false;
    if (a.if) try { const v = evaluate(a.if, variable); if (!v || v === '0') return false; } catch { note(`condition not understood: ${a.if.slice(0, 80)}`); return false; }
    // 720x480 on 3.4 inches: EmulationStation's own rule calls a screen small below 480 lines.
    if (!flag(node, 'tinyScreen', false) || !flag(node, 'verticalScreen', false) || !flag(node, 'ifHelpPrompts', true) || !flag(node, 'ifCheevos', false)) return false;
    if (a.ifArch && !a.ifArch.toLowerCase().split(/[,|]/).includes('h700')) return false;
    if (a.ifNotArch && a.ifNotArch.toLowerCase().split(/[,|]/).includes('h700')) return false;
    for (const rule of (a.ifSubset || '').split(',')) {
      const [subset, values] = rule.split(':').map((s) => s.trim());
      if (!values) continue;
      const now = chosen(subset);
      if (!now) return true;
      if (!values.split('|').map((s) => s.trim()).includes(now)) return false;
    }
    return true;
  }
  function remember(subset, name, title, applyTo) {
    if (!theme.known) theme.known = new Map();
    if (!theme.known.has(subset)) theme.known.set(subset, { name: subset, choices: [], appliesTo: applyTo || '' });
    const of = theme.known.get(subset);
    if (!of.choices.some((c) => c.name === name)) of.choices.push({ name, label: (fill(title || '') || name).slice(0, 80) });
  }
  function defaults(root) {
    for (const subset of root.kids) {
      if (subset.tag !== 'subset' || !subset.attr.name) continue;
      if (!applies(subset)) { if (!usual.has(subset.attr.name)) usual.set(subset.attr.name, 'undefined'); continue; }
      const one = subset.kids.find((k) => k.tag === 'include' && k.attr.name && applies(k));
      if (one) usual.set(subset.attr.name, one.attr.name);
    }
  }
  function variables(root, base) {
    for (const group of root.kids) {
      if (group.tag !== 'variables' || !applies(group)) continue;
      for (const v of group.kids) {
        if (!applies(v)) continue;
        const key = v.tag === 'variable' && v.attr.name ? v.attr.name : v.tag;
        const text = v.tag === 'variable' && v.attr.name ? v.attr.value || '' : v.text;
        if (/\$\{|=|<|>/.test(text)) {
          try { const value = evaluate(text, variable); vars.set(key, typeof value === 'number' ? String(value) : value); continue; } catch { /* plain text */ }
        }
        vars.set(key, fill(text));
      }
    }
  }
  function include(node, base, subset, appliesTo) {
    if (!applies(node)) return;
    subset = subset || (node.attr.subset && fill(node.attr.subset));
    if (subset) {
      const name = fill(node.attr.name || '');
      remember(subset, name, node.attr.displayName, appliesTo || node.attr.appliesTo);
      const want = pick.subsets?.[subset] ?? theme.known.get(subset).choices[0].name;
      if (name !== want) return;
      vars.set(`subset.${subset}`, name);
      if (!usual.has(subset)) usual.set(subset, name);
    }
    const text = systemFolder(fill(node.text));
    const path = text && inside(base, text);
    if (path && theme.files.has(path)) file(path);
  }
  const systemFolder = (text) => text.replace('$system', system.theme).replace('$language', 'en').replace('$country', 'us');
  function fields(to, node, base, map) {
    if (node.tag !== 'control' || !to.type) to.type = node.tag;
    if (/^(true|static)$/i.test(node.attr.extra || '')) to.extra = true;
    else if (AUTO_EXTRA.has(to.type)) to.extra = true;
    if (node.attr.importProperties) {
      const from = map?.get(node.attr.importProperties);
      if (from) Object.assign(to.props, from.props);
    }
    for (const [key, value] of Object.entries(node.attr))
      if (!/^(extra|name|if.*|lang|region|tinyScreen|verticalScreen|importProperties)$/.test(key)) set(to, key, value, base);
    for (const prop of node.kids) {
      if (!applies(prop)) continue;
      if (prop.tag === 'storyboard') { storyboard(to, prop); continue; }
      if (prop.kids.length || prop.tag === 'itemTemplate') {
        const kid = { type: prop.tag, name: prop.attr.name || prop.tag, props: Object.create(null), kids: [], extra: true };
        fields(kid, prop, base, null);
        to.kids.push(kid);
      } else set(to, prop.tag, prop.text, base);
    }
  }
  // An animation is not played, but where it ends is where the element stands.
  function storyboard(to, node) {
    if (node.attr.event && !/^(activate|load|open|show|)$/.test(node.attr.event)) return;
    to.ends = {};
    to.moves = true;
    for (const one of node.kids)
      if (one.attr.property && one.attr.to !== undefined && one.attr.repeat !== 'forever' && one.attr.autoReverse !== 'true')
        to.ends[one.attr.property] = fill(one.attr.to);
  }
  function set(to, key, raw, base) {
    let value = systemFolder(fill(raw));
    if (PATHS.has(key) || value.startsWith('./') || value.startsWith('../')) {
      if (value === 'none') { delete to.props[key]; return; }
      if (!value) return;
      if (value.includes('{')) { to.props[key] = value; return; }
      for (const from of [base, '']) {
        const path = inside(from, value);
        if (path && theme.files.has(path)) { to.props[key] = path; return; }
      }
      return;
    }
    to.props[key] = value;
  }
  function view(node, base, into) {
    if (!applies(node)) return;
    for (const element of node.kids) {
      if (!element.attr.name || !applies(element)) continue;
      for (const name of names(element.attr.name)) {
        let to = into.map.get(name);
        if (!to) into.map.set(name, to = { type: '', name, props: Object.create(null), kids: [] });
        fields(to, element, base, into.map);
      }
    }
  }
  function custom(node, base) {
    if (!node.attr.name || !applies(node)) return;
    const name = fill(node.attr.name), inherits = node.attr.inherits;
    if (name.includes(',') && !inherits) {
      for (const one of names(name)) if (views.has(one)) view(node, base, views.get(one));
      return;
    }
    if (!views.has(name)) views.set(name, { map: new Map(), bases: [], own: true, label: fill(node.attr.displayName || name) });
    const to = views.get(name);
    const adopt = (from) => {
      if (!views.has(from) || to.bases.includes(from)) return;
      to.bases.push(from);
      views.get(from).bases.forEach(adopt);
      for (const [key, e] of views.get(from).map) to.map.set(key, { ...e, props: Object.assign(Object.create(null), e.props), kids: [...e.kids] });
    };
    if (inherits) adopt(inherits);
    view(node, base, to);
  }
  function part(node, base) {
    if (!applies(node)) return;
    if (node.tag === 'include') include(node, base);
    else if (node.tag === 'view') { for (const one of names(fill(node.attr.name))) if (views.has(one)) view(node, base, views.get(one)); }
    else if (node.tag === 'customView') custom(node, base);
    else if (node.tag === 'subset') { for (const one of node.kids) if (one.tag === 'include') include(one, base, fill(node.attr.name || ''), node.attr.appliesTo); }
    else if (node.tag === 'feature' && /^(video|carousel|gamecarousel|z-index|visible)$/.test(node.attr.supported || ''))
      for (const one of node.kids) if (one.tag === 'view') part(one, base);
  }
  function file(path) {
    if (++included > MAX_INCLUDES) throw new Error('too many includes');
    const top = theme.doc(path);
    if (top.error) { note(top.error); return; }
    const root = top.kids.find((k) => k.tag === 'theme');
    if (!root) return;
    if (included === 1) { version = parseFloat(root.kids.find((k) => k.tag === 'formatVersion')?.text || '4'); first = root.attr.defaultView || ''; }
    const base = folder(path), was = vars.get('currentPath');
    vars.set('currentPath', '.');
    defaults(root);
    variables(root, base);
    if (version <= 6) for (const tag of ['include', 'view', 'customView', 'feature']) root.kids.filter((k) => k.tag === tag).forEach((n) => part(n, base));
    else for (const node of root.kids) part(node, base);
    vars.set('currentPath', was);
  }
  const own = `${system.theme}/theme.xml`;
  file(theme.files.has(own) ? own : 'theme.xml');
  theme.subsets = [...(theme.known || new Map()).values()].filter((s) => s.choices.length > 1);
  const filled = (v) => v && [...v.map.values()].some((e) => e.type === 'textlist' || e.type === 'imagegrid' || e.type === 'gamecarousel' || e.extra);
  theme.views = [...views].filter(([name, v]) => !['system', 'menu', 'screen', 'splash'].includes(name) && filled(v)).map(([name, v]) => ({ name, label: v.label || name }));
  const want = [pick.view, first, 'detailed', 'video', 'basic', 'grid'].find((name) => name && filled(views.get(name)));
  const list = (name) => [...(views.get(name)?.map.values() || [])];
  const base = want && ['basic', 'detailed', 'video', 'grid', 'gamecarousel'].find((b) => b === want || views.get(want).bases.includes(b));
  return { system: list('system'), gamelist: list(want), screen: list('screen'), menu: list('menu'), view: want, base, vars };
}
