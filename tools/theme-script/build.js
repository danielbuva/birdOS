// SPDX-License-Identifier: GPL-2.0-or-later
// Makes the files a handheld draws from out of a theme's program, pictures and fonts,
// in a browser. The pictures and letters are a converted theme's own (../es-theme),
// and the program goes in as one more checked part (launcher/plumage/script.h).
import { Painter, LETTERS } from '../es-theme/convert.js';
import { Pack, lz4 } from '../es-theme/pack.js';
import { SYSTEMS, ROOTS } from '../es-theme/systems.js';
import { compile, assemble } from './compile.js';

export const START_MOST = 512 << 10; // what a start takes (themes.py)

// The row a picture stands for, by its file's name: play.png, gba.png, "Game Boy.png".
export function rowOf(name) {
  const plain = name.toLowerCase().replace(/\.[^.]*$/, ''), root = ROOTS.find(([id]) => id === plain);
  if (root) return root[0];
  const system = SYSTEMS.find(([full, title, others]) => others[0] === plain || title.toLowerCase() === plain || full.toLowerCase() === plain)
    || SYSTEMS.find(([, , others]) => others.includes(plain));
  return system ? system[0] : null;
}

// pictures: Map name -> ImageData (already at the size it is shown). fonts: Map name -> bytes of a .ttf or .otf.
export async function buildTheme({ source, tunes = {}, pictures = new Map(), fonts = new Map(), title = 'My theme' }) {
  const notes = [], files = {
    list: () => [...fonts.keys()], has: (p) => fonts.has(p), size: (p) => fonts.get(p)?.length ?? 0, bytes: async (p) => fonts.get(p), text: () => '',
  };
  const paint = new Painter({ files }, (what) => notes.push(what));
  const ids = new Map(), names = [];
  for (const [name, image] of pictures) {
    const stem = name.replace(/\.[^.]*$/, ''), id = paint.pack.picture(image);
    ids.set(name, id); ids.set(stem, id);
    const row = rowOf(name);
    if (row && id >= 0) names.push([row, id]);
  }
  // Once to learn which letters it asks for, then again with their numbers.
  const wanted = new Map(), key = (font, px) => `${px} ${font}`;
  compile(source, { tunes, font: (font, px) => (wanted.set(key(font, px), [font, px]), 0), pic: (n) => ids.get(n) ?? -1 });
  if (wanted.size > 23) throw new Error('more than 23 sizes of letters');
  const made = new Map();
  const plain = await paint.font('', 20);
  for (const [k, [font, px]] of wanted) {
    if (font && font !== 'Nunito' && !fonts.has(font)) notes.push(`there is no font "${font}"`);
    made.set(k, await paint.font(fonts.has(font) ? font : '', px));
  }
  const missing = new Set();
  const program = compile(source, { tunes, font: (font, px) => made.get(key(font, px)), pic: (n) => ids.has(n) ? ids.get(n) : (missing.add(n), -1) });
  for (const name of missing) notes.push(`there is no picture "${name}"`);
  const blob = assemble(program, names), packed = lz4(blob), id = paint.pack.pics.length;
  paint.pack.pics.push({ data: packed.length < blob.length ? packed : blob, raw: blob.length, w: 1, h: 1, x: 0, y: 0, flags: 0 });
  paint.pack.plain = plain;
  paint.pack.places.push({ key: 'program', screens: [null, null, null], item: [id, -1], flags: 0 });
  const theme = paint.pack.write(title);
  // The start carries what English shows: the accented letters come with the card's file, moments later.
  const fonts_ = paint.pack.fonts.map((f) => paint.pack.lighter(f, LETTERS, (code) => code < 127));
  const start = paint.pack.write(title, undefined, undefined, undefined, fonts_);
  for (const face of paint.added ?? []) document.fonts.delete(face);
  const gzip = (await new Response(new Blob([start]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer()).byteLength;
  return { theme, start, gzip, words: program.code.length, program: blob.length, pictures: ids.size / 2 | 0, fonts: paint.pack.fonts.length, fits: start.length <= START_MOST, notes };
}
