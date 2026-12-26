// SPDX-License-Identifier: GPL-2.0-or-later
// The themes the editor can start from. Each is only parts and settings the
// editor's own panels make, so anyone can build the same one from an empty screen.
import { part } from './model.js';

const color = (id, label, value) => ({ id, kind: 'color', label, value });
const count = (id, label, value, min, max) => ({ id, kind: 'int', label, value, min, max });
const theme = (name, knobs, values, parts) => ({ bird: 'theme', version: 1, name, knobs, values, parts });

const box = (p) => part('box', p), words = (p) => part('text', p), repeat = (p) => part('repeat', p), cover = (p) => part('cover', p);
const gradient = (p) => part('gradient', p), line = (p) => part('line', p), trail = (p) => part('trail', p), scatter = (p) => part('scatter', p);

// A list of rows with each one's value, as most themes show what is inside.
function rows({ x, y, w, step, size = 26, most = 7, ink, soft, mark, radius = 10, show = 'inside' }) {
  return repeat({
    name: 'Rows of a list', show, mode: 'list', x, y, dy: step, max: most, children: [
      box({ x: 0, y: 0, w, h: step - 4, color: mark, radius, show: 'lit' }),
      words({ content: 'rowName(i)', x: 18, y: step - 14, w: `rowValue(i) ? (${w}) - 190 : (${w}) - 30`, size, align: 'LEFT', color: ink }),
      words({ content: 'rowValue(i)', x: `(${w}) - 14`, y: step - 15, w: 160, size: size - 6, align: 'RIGHT', color: soft }),
    ],
  });
}

const starter = (name, knobs, home) => theme(name, knobs, [], [
  gradient({ name: 'Background', color: 'top', color2: 'bottom' }),
  words({ name: 'Page title', content: 'title()', x: 40, y: 56, w: 460, size: 24, align: 'LEFT', color: 'alpha(ink, 170)' }),
  words({ name: 'Clock', content: 'clock', x: 680, y: 56, size: 24, align: 'RIGHT', color: 'alpha(ink, 170)' }),
  ...home,
  rows({ x: 40, y: 96, w: 'games ? 420 : 640', step: 48, ink: 'ink', soft: 'alpha(ink, 160)', mark: 'mark' }),
  cover({ name: "Game's picture", show: 'games', x: 480, y: 100, w: 210, h: 280 }),
]);

const plainKnobs = () => [color('top', 'Sky', '#2a2f4a'), color('bottom', 'Floor', '#0c0e18'), color('ink', 'Letters', '#ffffff'), color('mark', 'Chosen', '#e0563f'), color('card', 'Cards', '#3a4166')];

export const TEMPLATES = {
  blank: { label: 'Empty screen', make: () => theme('My theme', [], [], []) },
  row: {
    label: 'A row of cards', make: () => starter('A row of cards', plainKnobs(), [
      repeat({
        name: 'Cards', show: 'home', mode: 'row', x: 360, y: 240, dx: 180, max: 4, glide: 220, children: [
          box({ x: -75, y: -75, w: 150, h: 150, color: 'lit ? mark : card', radius: 28 }),
          part('picture', { picture: 'row', x: -50, y: -50, w: 100, h: 100 }),
          words({ content: 'rowName(i)', x: 0, y: 122, w: 170, size: 24, color: 'lit ? ink : alpha(ink, 140)' }),
        ],
      }),
    ]),
  },
  grid: {
    label: 'A grid of tiles', make: () => starter('A grid of tiles', plainKnobs(), [
      repeat({
        name: 'Tiles', show: 'home', mode: 'grid', x: 40, y: 96, dx: 162, dy: 120, cols: 4, max: 3, children: [
          box({ x: 0, y: 0, w: 154, h: 110, color: 'lit ? mark : card', radius: 16 }),
          words({ content: 'rowName(i)', x: 77, y: 64, w: 140, size: 24, color: 'ink' }),
        ],
      }),
    ]),
  },
  list: {
    label: 'A plain list', make: () => {
      const t = starter('A plain list', plainKnobs(), []);
      t.parts[t.parts.length - 2].show = 'always';
      return t;
    },
  },
  halcyon: {
    label: 'Halcyon (an island)', make: () => theme('Halcyon', [
      color('skyHigh', 'Sky', '#0b1f33'), color('skyLow', 'Horizon', '#12566b'), color('sea', 'Deep water', '#06202e'), color('land', 'Island', '#f3ead8'),
      color('ink', 'Letters', '#0e2a36'), color('mark', 'Chosen row', '#f08a3c'), color('rim', 'Rim light', '#5fd0c5'),
      count('corner', 'Roundness', 28, 0, 40), count('speed', 'Growing time, ms', 260, 0, 600),
    ], [
      { id: 'iw', formula: 'home ? textWidth(font("Nunito", 44), name) + 90 : games ? 660 : 460', glide: 'speed' },
      { id: 'ih', formula: 'home ? 108 : 92 + max(1, min(n, 7)) * 40', glide: 'speed' },
      { id: 'iy', formula: 'home ? 40 : 24', glide: 'speed' },
      { id: 'ix', formula: '(W - iw) / 2' },
      { id: 'room', formula: 'games ? iw - 270 : iw - 52' },
    ], [
      gradient({ name: 'Sky', x: 0, y: 0, w: 720, h: 300, color: 'skyHigh', color2: 'skyLow' }),
      gradient({ name: 'Sea', x: 0, y: 300, w: 720, h: 180, color: 'skyLow', color2: 'sea' }),
      box({ name: 'Horizon line', x: 0, y: 300, w: 720, h: 2, color: 'alpha(rim, 120)', radius: 0 }),
      box({ name: 'Rim of the island', x: 'ix - 3', y: 'iy - 3', w: 'iw + 6', h: 'ih + 6', color: 'rim', radius: 'corner + 3' }),
      box({ name: 'The island', x: 'ix', y: 'iy', w: 'iw', h: 'ih', color: 'land', radius: 'corner' }),
      box({ name: 'Ripple 1', x: 'ix + iw / 5', y: 'iy + ih + 10', w: 'iw * 6 / 10', h: 3, color: 'alpha(rim, 110)', radius: 1 }),
      box({ name: 'Ripple 2', x: 'ix + iw * 3 / 10', y: 'iy + ih + 18', w: 'iw * 4 / 10', h: 3, color: 'alpha(rim, 70)', radius: 1 }),
      box({ name: 'Ripple 3', x: 'ix + iw * 4 / 10', y: 'iy + ih + 26', w: 'iw * 2 / 10', h: 2, color: 'alpha(rim, 40)', radius: 1 }),
      words({ show: 'home', content: 'name', x: 360, y: 98, w: 'iw - 20', size: 44, color: 'ink' }),
      repeat({ show: 'home', mode: 'spread', x: 360, y: 126, dx: 18, children: [part('circle', { x: 0, y: 0, r: 'lit ? 5 : 3', color: 'lit ? mark : alpha(ink, 90)' })] }),
      words({ show: 'inside', content: 'title()', x: 'ix + 26', y: 62, w: 300, size: 24, align: 'LEFT', color: 'alpha(ink, 150)' }),
      repeat({
        show: 'inside', mode: 'list', x: 'ix + 26', y: 84, dy: 40, max: 7, children: [
          box({ show: 'lit', x: -10, y: 0, w: 'room + 20', h: 38, color: 'mark', radius: 19 }),
          words({ content: 'rowName(i)', x: 4, y: 27, w: 'rowValue(i) ? room - 170 : room - 10', size: 24, align: 'LEFT', color: 'ink' }),
          words({ content: 'rowValue(i)', x: 'room', y: 27, w: 160, size: 24, align: 'RIGHT', color: 'ink' }),
        ],
      }),
      cover({ show: 'games', x: 'ix + iw - 228', y: 64, w: 204, h: 'max(0, min(ih - 70, 260))' }),
      words({ show: 'battery() > 0', content: 'number(battery())', x: 696, y: 30, w: 80, size: 18, align: 'RIGHT', color: 'alpha(land, 180)' }),
    ]),
  },
  cube: {
    label: 'Glass cube', make: () => theme('Glass cube', [
      color('back', 'Background', '#05030d'), color('glass', 'Glass', '#6b4fd8'), color('edge', 'Edges', '#c9bcff'), color('ink', 'Letters', '#ffffff'), color('floor', 'Floor lines', '#241a52'),
      count('size', 'Size of the cube', 150, 80, 190), count('turn', 'Turning time, ms', 300, 0, 800), count('sway', 'Idle sway', 40, 0, 90),
    ], [], [
      box({ x: 0, y: 0, w: 720, h: 480, color: 'back', radius: 0 }),
      repeat({ mode: 'times', times: 17, x: 0, y: 0, dx: 0, dy: 0, children: [line({ x: '360 + (i - 8) * 40', y: 330, x1: '360 + (i - 8) * 170', y1: 480, width: 2, color: 'floor' })] }),
      repeat({ mode: 'times', times: 6, x: 0, y: 0, dx: 0, dy: 0, children: [line({ x: 0, y: '330 + i * i * 6', x1: 720, y1: '330 + i * i * 6', width: 2, color: 'floor' })] }),
      part('cube', { show: 'home', x: 360, y: 228, r: 'size', turn: 'turn', sway: 'sway', color: 'glass', color2: 'edge', color3: 'ink' }),
      words({ show: 'home', content: '"A  OPEN"', x: 360, y: 452, w: 300, size: 20, color: 'alpha(edge, 200)' }),
      words({ show: 'inside', content: 'title()', x: 40, y: 52, w: 400, size: 22, align: 'LEFT', color: 'edge' }),
      repeat({
        show: 'inside', mode: 'list', x: 32, y: 80, dy: 52, max: 7, children: [
          box({ x: 0, y: 0, w: 440, h: 46, color: 'lit ? alpha(glass, 220) : alpha(glass, 60)', radius: 6 }),
          box({ show: 'lit', x: 0, y: 0, w: 6, h: 46, color: 'edge', radius: 0 }),
          words({ content: 'rowName(i)', x: 24, y: 32, w: 300, size: 26, align: 'LEFT', color: 'ink' }),
          words({ content: 'rowValue(i)', x: 424, y: 31, w: 130, size: 20, align: 'RIGHT', color: 'edge' }),
        ],
      }),
      cover({ show: 'games', x: 496, y: 100, w: 196, h: 260, radius: 8 }),
    ]),
  },
  bonsai: {
    label: 'Bonsai in characters', make: () => theme('Bonsai', [
      color('back', 'Background', '#000000'), color('wood', 'Wood', '#b08050'), color('leaf', 'Leaves', '#5fbf5f'), color('young', 'Young leaves', '#b8e06a'),
      color('flower', 'Blossom', '#ff9ac0'), color('pot', 'Pot', '#7a8aa8'), color('ink', 'Letters', '#e8e8e0'), color('mark', 'Chosen', '#ffd34d'),
      count('leaves', 'Most leaves on a branch tip', 90, 0, 220), count('blossoms', 'Blossoms in a hundred', 8, 0, 40), count('grow', 'Growing time, ms', 700, 1, 2000),
    ], [
      { id: 'shown', formula: 'clamp(arrived * 256 / grow, 0, 256)' },
      { id: 'full', formula: 'min(leaves, 20 + sqrt(playedAll() * 3))' },
    ], [
      box({ x: 0, y: 0, w: 720, h: 480, color: 'back', radius: 0 }),
      trail({ show: 'home', x: 360, y: 420, x1: 344, y1: 300, grown: 'shown', color: 'wood' }),
      trail({ show: 'home', x: 344, y: 300, x1: 368, y1: 130, grown: 'shown', color: 'wood' }),
      trail({ show: 'home', x: 370, y: 420, x1: 356, y1: 310, grown: 'shown', color: 'wood' }),
      repeat({
        show: 'home', mode: 'times', times: 'n', x: 0, y: 0, dx: 0, dy: 0, buttons: 'leftright',
        each: [
          { id: 'top', formula: 'i == n - 1 && n % 2' },
          { id: 'bx', formula: 'top ? 368 : 360 + (i % 2 ? 1 : -1) * (240 - i / 2 * 28)' },
          { id: 'by', formula: 'top ? 62 : 350 - i / 2 * 72' },
          { id: 'bw', formula: 'textWidth(font("Nunito", 22), rowName(i)) + 20' },
        ],
        children: [
          trail({ x: 352, y: 'by + 36', x1: 'bx', y1: 'by', grown: 'shown', color: 'wood' }),
          scatter({ x: 'bx', y: 'by - 14', w: 60, h: 30, count: 'full * shown / 256', chars: '@&', seed: 'i + 1', color: 'leaf', color2: 'young', color3: 'flower', share3: 'blossoms' }),
          box({ x: 'bx - bw / 2', y: 'by - 2', w: 'bw', h: 28, color: 'lit ? mark : alpha(back, 200)', radius: 6 }),
          words({ content: 'rowName(i)', x: 'bx', y: 'by + 20', w: 200, size: 22, color: 'lit ? back : ink' }),
          words({ show: 'lit', content: '">o)"', x: 'bx + bw / 2 + 18', y: 'by + 18', w: 80, size: 18, color: 'mark' }),
        ],
      }),
      words({ show: 'home', content: '"(________________)"', x: 360, y: 462, w: 500, size: 22, color: 'pot' }),
      words({ show: 'home', content: '"\\\\                              /"', x: 360, y: 440, w: 500, size: 22, color: 'pot' }),
      trail({ show: 'inside', x: 40, y: 470, x1: 46, y1: 40, grown: 'shown', color: 'wood' }),
      words({ show: 'inside', content: 'title()', x: 72, y: 40, w: 400, size: 22, align: 'LEFT', color: 'mark' }),
      repeat({
        show: 'inside', mode: 'list', x: 48, y: 92, dy: 42, max: 9, children: [
          trail({ x: 0, y: -6, x1: 52, y1: -6, grown: 'shown', color: 'wood' }),
          words({ show: 'lit', content: '">o)"', x: 66, y: 0, w: 80, size: 18, color: 'mark' }),
          words({ show: '!lit', content: '"@"', x: 66, y: 0, w: 40, size: 18, color: 'leaf' }),
          words({ content: 'rowName(i)', x: 90, y: 0, w: 320, size: 22, align: 'LEFT', color: 'lit ? mark : ink' }),
          words({ content: 'rowValue(i)', x: 472, y: 0, w: 140, size: 22, align: 'RIGHT', color: 'lit ? mark : ink' }),
        ],
      }),
      cover({ show: 'games', x: 500, y: 100, w: 200, h: 260, radius: 4 }),
      scatter({ show: 'lists', x: 610, y: 200, w: 60, h: 30, count: 'full * shown / 256', chars: '@&', seed: 7, color: 'leaf', color2: 'young', color3: 'flower', share3: 'blossoms' }),
    ]),
  },
};
