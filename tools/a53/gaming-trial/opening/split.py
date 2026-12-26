#!/usr/bin/env python3
"""Where a game's start goes, from run.sh's "split" step: python3 split.py out"""
import glob, json, os, re, statistics as st, sys
O = sys.argv[1]
MARKS = (('first DRI open', lambda call, text: call == 'openat' and text.startswith('/dev/dri/')),
         ('sound socket connected', lambda call, text: call == 'connect' and ('pipewire' in text or 'pulse' in text)),
         ('core opened', lambda call, text: call == 'openat' and text.endswith('libretro.so')),
         ('first open under roms', lambda call, text: call == 'openat' and '/roms/' in text))
# steps.c prints TID and comm (possibly empty or containing spaces), then arguments.
LINE = re.compile(r'([\d.-]+) (\d+) .*? (execve|openat|connect|ioctl|read|pread64) (.*?) = (-?\d+) took ([\d.]+)')

def med(rows, key):
    v = [r[key] for r in rows if r.get(key) is not None]
    return round(st.median(v)) if v else None

def steps(path):
    print(f'\n{os.path.basename(path)}: traced RetroArch exec thread only, use order and shares')
    # The file records exits. Within one TID the calls are already serial.
    # Worker and supervisor calls cannot be attributed by comm alone.
    main = None
    marks = {}
    reads = []
    end = None
    with open(path, errors='replace') as lines:
        for line in lines:
            m = LINE.match(line)
            if not m:
                continue
            at, tid, call, args, result, took = m.groups()
            at = float(at)
            text = args.strip('"')
            if call == 'execve' and int(result) == 0:
                if main is None and text.endswith('/retroarch'):
                    main = tid
                    marks['execve'] = at
                elif tid == main or text.endswith('/retroarch'):
                    break
            if tid != main:
                continue
            if call in ('read', 'pread64'):
                reads.append((at, float(took)))
            if int(result) < 0:
                continue
            for name, test in MARKS:
                if name not in marks and test(call, text):
                    marks[name] = at
            # DRM_IOCTL_MODE_PAGE_FLIP only. An atomic request may be a test.
            if (call == 'ioctl' and re.fullmatch(r'\d+ d 0xb0', args)
                    and 'first open under roms' in marks):
                end = at
                break
    if end is None:
        print('  no confirmed main-thread flip request after content open')
        return
    order = list(marks.items())
    for (name, at), (_, till) in zip(order, order[1:] + [('', end)]):
        in_reads = sum(t for a, t in reads if at <= a < till)
        print(f'  {name:28} {till - at:7.0f} ms   in read calls {in_reads:5.0f}')
    print(f'  accepted flip request at {end:.2f} ms on trace clock (entry, visibility unknown)')

for path in sorted(glob.glob(O + '/split-*.jsonl')):
    if path.endswith('split-one.jsonl'):
        continue
    rows = [json.loads(l) for l in open(path)]
    print(f'\n{os.path.basename(path)}: ms from A, median (observed/eligible)')
    print('  picture = nonuniform sample, frame = different buffer, PCM = RUNNING poll')
    ways = {}
    for way in ('cold', 'packed', 'warm', 'ready'):
        trials = [r for r in rows[1:] if r['way'] == way and not r['trace']]
        rows_ok = [r for r in trials if 'error' not in r]
        # firsts.py takes one status sample before A. Keep the other endpoints
        # even if there was already sound or the status could not be read.
        pcm = [r for r in rows_ok if r.get('asleep') and 'RUNNING' not in r['asleep']]
        ways[way] = {}
        fields = []
        for key in ('request', 'retroarch', 'core', 'picture', 'frame', 'PCM'):
            eligible, field = (pcm, 'sound') if key == 'PCM' else (rows_ok, key)
            count = sum(r.get(field) is not None for r in eligible)
            value = ways[way][key] = med(eligible, field)
            fields.append(f'{key} {value} ({count}/{len(eligible)})')
        print(f'  {way:7} n={len(rows_ok)} errors={len(trials)-len(rows_ok)} ' + ' '.join(fields))
    for key in ('picture', 'frame', 'PCM'):
        c, p, w = (ways[x][key] for x in ('cold', 'packed', 'warm'))
        if None not in (c, p, w):
            print(f'  to {key}: cold minus packed {c - p}, packed minus warm {p - w}, warm {w}')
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
