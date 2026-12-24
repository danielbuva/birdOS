// SPDX-License-Identifier: GPL-2.0-or-later
// A small, strict reader for the XML in themes. A theme is a stranger's file, so this knows
// elements, attributes, text, comments and the five named characters and nothing more: no
// DOCTYPE, no entities of its own, no includes. What it can't read it refuses.

export const LIMITS = {
  xmlBytes: 2 << 20,      // one file
  nodes: 200000,          // one file
  depth: 64,
};

const NAMED = { lt: '<', gt: '>', amp: '&', quot: '"', apos: "'" };

function decode(text) {
  if (!text.includes('&')) return text;
  return text.replace(/&(#x[0-9a-fA-F]{1,6}|#[0-9]{1,7}|[a-z]+);/g, (all, name) => {
    if (name[0] !== '#') return NAMED[name] ?? all;
    const code = name[1] === 'x' ? parseInt(name.slice(2), 16) : parseInt(name.slice(1), 10);
    return code > 0 && code <= 0x10ffff && !(code >= 0xd800 && code < 0xe000) ? String.fromCodePoint(code) : '';
  });
}

// { tag, attr: {}, kids: [], text }. text is the element's own text, trimmed.
export function parseXml(source) {
  if (source.length > LIMITS.xmlBytes) throw new Error('XML file too large');
  const top = { tag: '', attr: Object.create(null), kids: [], text: '' };
  const stack = [top];
  let at = 0, nodes = 0;
  const end = source.length;
  const until = (mark, from) => {
    const found = source.indexOf(mark, from);
    if (found < 0) throw new Error(`XML ends inside a ${mark}`);
    return found;
  };
  while (at < end) {
    const open = source.indexOf('<', at);
    const here = stack[stack.length - 1];
    if (open < 0) break;
    if (open > at) here.text += decode(source.slice(at, open));
    if (source.startsWith('<!--', open)) { at = until('-->', open + 4) + 3; continue; }
    if (source.startsWith('<![CDATA[', open)) {
      const close = until(']]>', open);
      here.text += source.slice(open + 9, close);
      at = close + 3;
      continue;
    }
    if (source[open + 1] === '?') { at = until('?>', open) + 2; continue; }
    if (source[open + 1] === '!') throw new Error('XML with a DOCTYPE is refused');
    if (source[open + 1] === '/') {
      const close = until('>', open);
      const name = source.slice(open + 2, close).trim();
      if (stack.length < 2 || here.tag !== name) throw new Error(`XML: </${name.slice(0, 40)}> closes nothing`);
      here.text = here.text.trim();
      stack.pop();
      at = close + 1;
      continue;
    }
    const name = /[A-Za-z_][\w.\-:]*/y;
    name.lastIndex = open + 1;
    const tag = name.exec(source);
    if (!tag) throw new Error('XML: a stray <');
    if (++nodes > LIMITS.nodes || stack.length > LIMITS.depth) throw new Error('XML too deep or too long');
    const node = { tag: tag[0], attr: Object.create(null), kids: [], text: '' };
    at = name.lastIndex;
    const attr = /\s*([A-Za-z_][\w.\-:]*)\s*=\s*(?:"([^"<]*)"|'([^'<]*)')/y;
    for (;;) {
      attr.lastIndex = at;
      const found = attr.exec(source);
      if (!found) break;
      node.attr[found[1]] = decode(found[2] ?? found[3]);
      at = attr.lastIndex;
    }
    const tail = /\s*(\/?)>/y;
    tail.lastIndex = at;
    const close = tail.exec(source);
    if (!close) throw new Error(`XML: <${node.tag.slice(0, 40)}> is broken`);
    at = tail.lastIndex;
    here.kids.push(node);
    if (!close[1]) stack.push(node);
  }
  if (stack.length !== 1) throw new Error(`XML: <${stack[stack.length - 1].tag.slice(0, 40)}> is never closed`);
  return top;
}
