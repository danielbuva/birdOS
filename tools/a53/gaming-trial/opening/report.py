# Host: python3 report.py out    The medians a run gives, ms. Times of a start are from the A press.
import collections, json, os, re, statistics as S, sys
D = sys.argv[1]
def rows(name):
    p = os.path.join(D, name); return [json.loads(l) for l in open(p)] if os.path.exists(p) else []
for name, title in (('build20.jsonl', 'build 20'), ('player.jsonl', 'small player')):
    T = collections.defaultdict(list); bad = 0
    for i, d in enumerate(rows(name)):
        if 'error' in d: bad += 1; continue
        core, way, n = d['label'].rsplit('-', 2)
        if way == 'warm' and n == '1': continue   # the first warm start only notes which files a start maps
        T[core, way].append((d.get('sound'), d.get('picture')))
    for (core, way), v in T.items():
        med = lambda i: round(S.median(x[i] for x in v if x[i] is not None)) if any(x[i] is not None for x in v) else None
        print(f'{title} | {core} | {way} | sound {med(0)} | picture {med(1)} | n={len(v)}')
    if bad: print(f'{title}: {bad} starts FAILED')
E = collections.defaultdict(list)
for d in rows('exits.jsonl'): E[d['label']].append(d)
for k, v in sorted(E.items()):
    show = lambda what: f"{what} {S.median(d[what] for d in v):.0f} ({min(d[what] for d in v):.0f} to {max(d[what] for d in v):.0f})"
    print(f"exit | {k} | {' | '.join(map(show, ('black', 'picture', 'menu')))} | n={len(v)}")
E = collections.defaultdict(list)
for d in rows('port.jsonl'): E[d['label']].append(d)
for k, v in sorted(E.items()):
    print(f"port | {k} | " + ' | '.join(f"{w} {S.median(d[w] for d in v):.0f} ({min(d[w] for d in v):.0f} to {max(d[w] for d in v):.0f})" for w in ('first', 'picture', 'menu')) + f' | n={len(v)}')
    print('  the last to close: ' + ', '.join(f"{at:.0f} {'+'.join(names) or 'nobody'}" for at, names in v[-1]['group'][-6:]))
E = collections.defaultdict(lambda: ([], []))
for d in rows('button.jsonl'): E[d['label']][0].extend(d['press']); E[d['label']][1].extend(d['release'])
for k, v in sorted(E.items()): print(f'button | {k} | ' + ' | '.join(f'{n} {S.median(x):.1f}, slowest tenth from {sorted(x)[len(x)*9//10]:.1f}' for n, x in zip(('press', 'release'), v)) + f' | n={len(v[0])}')
for d in rows('scene.jsonl'): print('scene | ' + d.pop('label') + ' | ' + ', '.join(f'{k} {v}' for k, v in d.items()))
for l in open(os.path.join(D, 'run.log')):
    if re.search('SP1|PASS|STOP|FAILED|MISSING', l): print(l.rstrip())
