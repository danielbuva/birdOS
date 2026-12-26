#!/usr/bin/env python3
"""Where a game's start goes, from run.sh's "split" step: python3 split.py out"""
import glob, json, os, re, statistics as st, sys
O = sys.argv[1]
MARKS = (('linked, own start-up', lambda call, text: call == 'openat' and '.so' not in text),
         ('open the screen', lambda call, text: call == 'openat' and text.startswith('/dev/dri')),
         ('open sound', lambda call, text: call == 'connect' and ('pipewire' in text or 'pulse' in text)),
         ('load the core', lambda call, text: call == 'openat' and text.endswith('libretro.so')),
         ('load the game', lambda call, text: call == 'openat' and '/roms/' in text))
LINE = re.compile(r'([-\d.]+) (\d+) (\S*) (\w+)(?: "([^"]*)")?(?: \d+ (\S) (0x\w+))?.* = -?\d+ took ([\d.]+)')

def med(rows, key):
    v = [r[key] for r in rows if r.get(key) is not None]
    return round(st.median(v)) if v else None

def steps(path):
    pid = None; seen = {}; reads = []; end = None
    for line in open(path, errors='replace'):
        m = LINE.match(line)
        if not m:
            continue
        at, tid, _, call, text, letter, number, took = m.groups(); at = float(at); text = text or ''
        if call == 'execve' and text.endswith('/retroarch'):
            pid = tid; seen['program start and linking'] = at
        if pid is None:
            continue
        for name, test in MARKS:
            if name not in seen and (name != 'linked, own start-up' or tid == pid) and test(call, text):
                seen[name] = at
        if call in ('read', 'pread64'):
            reads.append((at, float(took)))
        if letter == 'd' and number in ('0xb0', '0xbc') and 'load the game' in seen and end is None and at > seen['load the game']:
            end = at
    order = sorted(seen.items(), key=lambda x: x[1])
    print(f'\n{os.path.basename(path)}: traced, so use shares and order, not times')
    for (name, at), (_, till) in zip(order, order[1:] + [('', end or order[-1][1])]):
        in_reads = sum(t for a, t in reads if at <= a < till)
        print(f'  {name:28} {till - at:7.0f} ms   in read calls {in_reads:5.0f}')

for path in sorted(glob.glob(O + '/split-*.jsonl')):
    if path.endswith('split-one.jsonl'):
        continue
    rows = [json.loads(l) for l in open(path)]
    ways = {w: [r for r in rows[1:] if r['way'] == w and not r['trace'] and 'error' not in r] for w in ('cold', 'packed', 'warm', 'ready')}
    print(f'\n{os.path.basename(path)}: ms from A, median')
    for w, r in ways.items():
        print(f'  {w:7} n={len(r)} ' + ' '.join(f'{k} {med(r, k)}' for k in ('request', 'retroarch', 'core', 'picture', 'frame', 'sound')))
    for key in ('picture', 'frame', 'sound'):
        c, p, w = (med(ways[x], key) for x in ('cold', 'packed', 'warm'))
        if None not in (c, p, w):
            print(f'  to {key}: card reading {c - p}, unpacking {p - w}, everything else {w}')
for path in sorted(glob.glob(O + '/steps-*.txt')):
    steps(path)
if os.path.exists(O + '/b48.jsonl'):
    rows = [json.loads(l) for l in open(O + '/b48.jsonl')]; seen = {}
    for start, said in zip(rows, rows[1:]):
        if said.get('kind') == 'with the start above' and 'error' not in start:
            seen.setdefault((said['game'], said['way']), []).append(start)
    print('\nb48: ms from A to the picture, median')
    for (game, way), r in sorted(seen.items()):
        print(f'  {game:40} {way:11} n={len(r)} picture {med(r, "picture")}')
    for r in rows:
        if r.get('kind') == 'browse':
            print('  browse', {k: v for k, v in r.items() if k != 'kind'})
if os.path.exists(O + '/link.txt'):
    for line in open(O + '/link.txt'):
        if 'total startup time' in line or 'time needed for relocation' in line or 'time needed to load objects' in line:
            print('  link', line.split(':', 1)[-1].strip())
