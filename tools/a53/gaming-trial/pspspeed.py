# Host. FILE...   PPSSPP's own speed from many.py's corner pictures (NAME-speed.gz): pictures drawn / the game's own a second (speed in %).
# The characters are compared with font.json (PPSSPP's own type, 22 rows, brightness 0 to 9). A line that doesn't fit well is None.
import gzip, json, os, re, statistics as S, sys
FONT = {c: ([[int(x)*28 for x in r] for r in v], len(v[0])) for c, v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'font.json'))).items()}
def frames(f):
    b = gzip.open(f).read(); i = 0
    while i < len(b): n = b.index(b'\n', i); h = json.loads(b[i:n]); i = n+1+h['w']*h['h']*4; yield h['w'], h['h'], b[n+1:i]
def line(w, h, p):
    g = [[max(0, p[(y*w+x)*4+1]-max(p[(y*w+x)*4], p[(y*w+x)*4+2])) for x in range(w)] for y in range(15, 37)]; lit = [x for x in range(w) if max(r[x] for r in g) > 60]
    if not lit: return None
    seg, a = [], None
    for x in range(lit[0], w+1):
        on = x < w and max(r[x] for r in g) > 60
        if on and a is None: a = x
        if not on and a is not None: seg += [(a, x)] if x-a < 15 else [(a, x-10), (x-10, x)]; a = None   # "(9" touch each other
    def off(c, a, e):
        t, n = FONT[c]; k = min(n, e-a)
        return min(sum(abs(g[y][a+x+d]-t[y][x+q]) if a+x+d < w else 255 for y in range(22) for x in range(k)) for d in range(max(0, e-a-n)+1) for q in range(max(0, n-e+a)+1))/k/22+12*max(0, abs(e-a-n)-1)
    best = [min((off(c, a, e), c) for c in FONT) for a, e in seg]; text = ''.join(c for _, c in best); m = re.fullmatch(r'(\d+)/(\d+)\((\d+\.\d)%\)', text)
    return (int(m[1]), int(m[2]), float(m[3])) if m and max(o for o, _ in best) < 60 else None
def read(f): return [line(*x) for x in frames(f)]
if __name__ == '__main__':
    for f in sys.argv[1:]:
        q = read(f); k = [x for x in q if x]; print(os.path.basename(f), f'{len(k)} of {len(q)} read, speed median {S.median(x[2] for x in k)} lowest {min(x[2] for x in k)}, pictures {S.median(x[0] for x in k)} of {S.median(x[1] for x in k)}' if k else 'nothing read'); print('  ', *[f'{x[0]}/{x[1]}({x[2]})' if x else '?' for x in q])
