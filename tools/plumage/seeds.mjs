// SPDX-License-Identifier: GPL-2.0-or-later
// What fuzz.c starts from: the programs of the theme maker's own themes.
// usage: seeds.mjs CORPUS
import { mkdirSync, writeFileSync } from 'node:fs';
import { write } from '../../site/create/model.js';
import { TEMPLATES } from '../../site/create/templates.js';
import { compile, assemble } from '../theme-script/compile.js';

const out = process.argv[2];
mkdirSync(out, { recursive: true });
for (const [name, template] of Object.entries(TEMPLATES)) {
  const program = assemble(compile(write(template.make()).source, { font: () => 0 }));
  writeFileSync(`${out}/program-${name}`, Buffer.concat([Buffer.from([0]), program]));
}
// Changes to the tables: none to begin with.
writeFileSync(`${out}/tables`, Buffer.from([1, 0, 0, 0, 0, 0, 0]));
