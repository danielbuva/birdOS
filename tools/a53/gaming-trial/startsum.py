# Host: startsum.py FILE...   starts.py's lines as a table: median (worst) in ms, cold and warm.
import collections, json, statistics as st, sys
g = collections.OrderedDict()
for f in sys.argv[1:]:
    for l in open(f):
        d = json.loads(l)
        if d['kind'] != 'first': g.setdefault((d['label'], d['mb'], d['kind']), []).append(d)
print('| Game | MB | Start | n | In memory | Session | Picture | Sound | Leave |\n| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |')
for (l, m, k), v in g.items():
    ok = [d for d in v if 'error' not in d]; c = lambda n: (lambda x: f'{st.median(x):.0f} ({max(x)})' if x else '-')([d[n] for d in ok if d.get(n) is not None])
    print(f'| {l} | {m} | {k} | {len(ok)}/{len(v)} | {st.median([d["cached"] for d in v]):.0f}% | {c("session")} | {c("picture")} | {c("sound")} | {c("leave")} |')
