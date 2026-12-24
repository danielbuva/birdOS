// SPDX-License-Identifier: GPL-2.0-or-later
// A theme's folder on a computer, for the command line and the tests. Links are left out.
import fs from 'node:fs';
import path from 'node:path';

export function folderFiles(root) {
  const all = new Map();
  let total = 0;
  const walk = (at, depth) => {
    if (depth > 12) throw new Error('folders too deep');
    for (const entry of fs.readdirSync(path.join(root, at), { withFileTypes: true })) {
      const name = at ? `${at}/${entry.name}` : entry.name;
      if (entry.name === '.git') continue;
      if (entry.isDirectory()) walk(name, depth + 1);
      else if (entry.isFile()) {
        const { size } = fs.statSync(path.join(root, name));
        total += size;
        if (all.size > 60000 || total > 4 * 2 ** 30) throw new Error('theme too large');
        all.set(name, size);
      }
    }
  };
  walk('', 0);
  return {
    list: () => [...all.keys()], has: (p) => all.has(p), size: (p) => all.get(p) ?? 0,
    text: (p) => fs.readFileSync(path.join(root, p), 'utf8'),
    bytes: (p) => fs.readFileSync(path.join(root, p)),
  };
}
