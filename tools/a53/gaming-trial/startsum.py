# Host: startsum.py FILE...   starts.py's lines as a table: median (worst) in ms, one row for each way.
import collections, json, statistics as st, sys
g = collections.OrderedDict()
for f in sys.argv[1:]:
    for l in open(f):
        d = json.loads(l)
        if d['kind'] != 'make': g.setdefault((d['label'], d['mb'], d['kind']), []).append(d)
print('| Game | MB | Start | n | Game, core in memory | Session | Picture | Sound | Leave |\n| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |')
for (l, m, k), v in g.items():
    ok = [d for d in v if 'error' not in d]; c = lambda n: (lambda x: f'{st.median(x):.0f} ({max(x)})' if x else '-')([d[n] for d in ok if d.get(n) is not None])
    print(f'| {l}{', zipped' if v[0].get('zip') else ''} | {m} | {k} | {len(ok)}/{len(v)} | {max(d["cached"] for d in v)}%, {max((max(d["core"], default=0) for d in v), default=0)}% | {c("session")} | {c("picture")} | {c("sound")} | {c("leave")} |')
