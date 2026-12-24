# Host. FILE...   exits.py's lines: median [lowest to highest] of each number, the two programs side by side.
import collections, json, statistics as S, sys
V = collections.defaultdict(lambda: collections.defaultdict(list)); W = []
for f in sys.argv[1:]:
    for l in open(f):
        d = json.loads(l); a = d['arm']
        for k, v in d.items():
            if isinstance(v, dict) and k != 'by hand':
                for x in ('sound', 'picture', 'menu', 'claims', 'group'): v.get(x) is not None and V[f'{k} {x}'][a].append(v[x])
                if 'group' in v: V[f'{k} group-claims'][a].append(v['group']-v['claims'])
            elif isinstance(v, list): [V[f'{k} {x}'][a].append(v[1][x]) for x in ('buffer', 'picture', 'last group', 'menu') if v[1].get(x) is not None]
            elif k == 'by hand':
                q = v['left']; top = max(x for _, x in q); W.append((a, d['round'], 'kB at once', top, 'under a tenth after ms', next((t for t, x in q if x < top/10 and t > next(u for u, y in q if y == top)), None)))
arms = sorted({a for v in V.values() for a in v}, key=lambda a: 'old' not in a); t = lambda q: f'{S.median(q):.0f} [{min(q)} to {max(q)}] n={len(q)}' if q else '-'
print('| ms |', ' | '.join(arms), '|\n| --- |'+' ---: |'*len(arms))
for k, v in V.items(): print(f'| {k} |', ' | '.join(t(v[a]) for a in arms), '|')
print(*W, sep='\n')
