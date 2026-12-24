# Host, Python only. DIR [SHEETS]   What many.py brought back (OUT as DIR/many.jsonl, DIR/shots): one line a game and what to look at, and for each game a sheet of pictures,
# one row an arm, in the order of SHOTS and the picture after coming back. PSP speed is read from the corner pictures by hand: they come one under another in NAME-speed.ppm.
import collections, glob, gzip, json, os, statistics as S, subprocess as sp, sys
D = sys.argv[1]; sheets = sys.argv[2] if len(sys.argv) > 2 else None; G = collections.OrderedDict()
for l in open(D+'/many.jsonl'): d = json.loads(l); G.setdefault(d['game'], {})[d['arm']] = d
def frames(f):
    b = gzip.open(f).read(); i = 0
    while i < len(b): n = b.index(b'\n', i); h = json.loads(b[i:n]); i = n+1+h['w']*h['h']*4; yield h['w'], h['h'], b[n+1:i]
def ppm(name, w, h, rows): open(name, 'wb').write(b'P6\n%d %d\n255\n' % (w, h)+b''.join(rows))
def rgb(row): o = bytearray(len(row)//4*3); o[0::3], o[1::3], o[2::3] = row[2::4], row[1::4], row[0::4]; return bytes(o)
def plain(p): return max(p[0::4])-min(p[0::4]) < 24 and max(p[1::4])-min(p[1::4]) < 24 and max(p[2::4])-min(p[2::4]) < 24
def shots(d): n = ''.join(c for c in os.path.basename(d['game']).rsplit('.', 1)[0] if c.isalnum() or c == '_')[:24]+'-'+d['arm']; return n, [f for s in (12, 24, 40, 54, 70, 84, 'again') for f in [f'{D}/shots/{n}-{s}.gz'] if os.path.exists(f)]
for g, arms in G.items():
    line, rows = [], []
    for a, d in sorted(arms.items(), key=lambda x: x[0] != 'old'):
        v = d.get('speed') or []; n, files = shots(d); pics = [next(frames(f)) for f in files]; bad = [k for k in ('error', 'crash', 'stopped', 'by force') if k in d]
        if d.get('alive') is False: bad.append('not alive after coming back')
        if d.get('resumed') is False: bad.append('position not used')
        if pics and all(plain(p) for _, _, p in pics): bad.append('only plain pictures')
        line.append(f"{a}: speed {S.median(v) if v else '?'} low {S.quantiles(v, n=10)[0]:.0f}" if len(v) > 1 else f'{a}: speed ?'); line[-1] += f" pictures {S.median(d['pictures']) if d.get('pictures') else '?'} dry {d.get('dry', '')[-60:]!r} start {d.get('start')} leave {d.get('leave')}"+(' '+str({k: d.get(k, True) for k in bad}) if bad else '')+(' KERNEL '+str(d['kernel'][:1]) if d.get('kernel') else '')
        if pics:
            h = max(p[1] for p in pics)
            for y in range(h): rows.append(b''.join(rgb(p[y*w*4:(y+1)*w*4]) if y < ph else bytes(w*3) for w, ph, p in pics))
            rows[-1] = b'\xff\0\0'*(len(rows[-1])//3)
        s = f'{D}/shots/{n}-speed.gz'
        if sheets and os.path.exists(s): os.makedirs(sheets, exist_ok=True); c = list(frames(s)); ppm(f'{sheets}/{n}-speed.ppm', c[0][0], c[0][1]*len(c), [rgb(p[y*w*4:(y+1)*w*4]) for w, h, p in c for y in range(h)])
    if sheets and rows: os.makedirs(sheets, exist_ok=True); w = max(map(len, rows)); ppm(f"{sheets}/{shots(d)[0].rsplit('-', 1)[0]}.ppm", w//3, len(rows), [x.ljust(w, b'\0') for x in rows])
    print(g, *line, sep='\n   ')
print(len(G), 'games')
