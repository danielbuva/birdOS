# Host. n64sum.py DIR...   Folders with n64cmp.jsonl: one table row per launch, sound breaks as choppy-sum.py counts them. Presses: press.py on the same files.
# n64sum.py sheet OUT.png FILE.gz...   Pictures of grab.py beside each other, with their names, each at full size.
import array, gzip, json, os, sys
def gaps(f):
    a = array.array('f'); b = gzip.open(f).read(); a.frombytes(b[:len(b)//8*8]); l = a[0::2]; q = a[1::2]; n = len(l); out = []; s = 0
    if not n: return None
    for i in range(1, n+1):
        if i == n or l[i] != l[i-1] or q[i] != q[i-1]:
            if i-s >= 96 and s > 0 and i < n: out.append((s, i-s))
            s = i
    peak = max(map(abs, l)); cut = [k for s, k in out if max([abs(x) for x in l[max(0, s-24):s]]+[abs(x) for x in l[s+k:s+k+24]]+[0]) > peak*.01]; m = n/48000/60
    return dict(all=len(out)/m, cut=len(cut)/m, lost=sum(cut)/48/m, longest=max(cut, default=0)/48, peak=peak, secs=n/48000)
def picture(f):
    from PIL import Image
    d = gzip.open(f).read(); h, _, d = d.partition(b'\n'); h = json.loads(h); assert h['mod'] in (0, 1 << 56 | 0) or not h['mod'], ('tiled', h)
    if h['fourcc'] in ('RG16', 'BG16'): return Image.frombytes('RGB', (h['w'], h['h']), d, 'raw', 'BGR;16', h['pitch'])
    return Image.frombytes('RGB', (h['w'], h['h']), d, 'raw', 'BGRX' if h['fourcc'][0] in 'XA' else 'RGBX', h['pitch'])
if sys.argv[1] == 'sheet':
    from PIL import Image, ImageDraw
    P = [(os.path.basename(f)[:-3], picture(f)) for f in sys.argv[3:]]; W = min(len(P), int(os.environ.get('COLS', '2'))); Z = float(os.environ.get('ZOOM', '1')); P = [(n, i.resize((int(i.width*Z), int(i.height*Z)))) for n, i in P]; w = max(i.width for _, i in P); h = max(i.height for _, i in P)+14
    o = Image.new('RGB', (w*W, h*-(-len(P)//W))); g = ImageDraw.Draw(o)
    for k, (n, i) in enumerate(P): o.paste(i, (k % W*w, k//W*h+14)); g.text((k % W*w+2, k//W*h+1), n, fill='yellow')
    o.save(sys.argv[2]); print(o.size); sys.exit()
for D in sys.argv[1:]:
    for l in open(D+'/n64cmp.jsonl'):
        if l[0] != '{': continue
        d = json.loads(l); f = D+f"/snd-{d['label']}.f32.gz"; s = gaps(f) if os.path.exists(f) else None; print('==', d['label'], d['game'], d['loaded'], 'heat', d['mC'], 'save', d['srm'], 'rate', d['rate'])
        for m in d['m']: print(f"  speed {m['speed']}%  runs/s {m['runs']}  pictures/s {m['pictures']}  repeats/s {m['repeats']}  idle {m['idle']}%  memory {m['mem']} MB  over {m['real']} s\n  CPU % of one core {[(n, c) for c, n in m['cpu'] if c >= 1]}")
        if d['m']: print('  a picture stayed 1..7+ refreshes:', d['stay'])
        if s: print('  sound breaks/min %.0f (cut %.0f, lost %.0f ms/min, longest %.0f ms) peak %.3f over %.0f s' % (s['all'], s['cut'], s['lost'], s['longest'], s['peak'], s['secs']))
