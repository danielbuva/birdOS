# On the Mac. RUNDIR   Runs m-SCENE-DRIVER{1,2} from block M (drv.sh): a row for each run: speed, pictures and repeats a second, sound breaks a minute (n64sum.py's count: broken off, ms lost, longest), the two busiest threads' share of a core, memory, the driver loaded; then which pictures of a scene are the same bytes in every run.
import glob, gzip, hashlib, json, os, re, sys
H = os.path.dirname(os.path.abspath(__file__)); s = open(H+'/n64sum.py').read(); exec(s[s.index('import array'):s.index('def gaps(')]+s[s.index('def gaps('):].split('\nif ')[0].split('\nD =')[0].split('\nfor ')[0])
R = sys.argv[1]+'/'; W = {}
for d in sorted(glob.glob(R+'m-*')):
    m = re.match(r'm-(.+)-(shipped|drvmap|drvmapcopy)(\d)$', os.path.basename(d))
    if m and os.path.exists(d+'.ok'): W.setdefault(m[1], []).append((m[2], int(m[3]), d))
for k, v in W.items():
    print('\n'+k); pics = {}
    for n, i, d in sorted(v, key=lambda x: (('shipped', 'drvmap', 'drvmapcopy').index(x[0]), x[1])):
        t = next((json.load(open(f)) for f in glob.glob(d+'/thr-*.json') if os.path.getsize(f)), {}); g = [gaps(f) for f in glob.glob(d+'/snd-*.f32.gz')][:1]; o = {}
        for f in glob.glob(d+'/n64cmp.jsonl')+glob.glob(d+'/psppos.jsonl'):
            for l in open(f): o = json.loads(l)
        q = o.get('m') or [{}]; q = q[0] if isinstance(q, list) else q; 
        for f in glob.glob(d+'/choppy.jsonl'):   # Dreamcast: runs a second as a share of 60, from 8 s in, median and lowest tenth
            c = [json.loads(l) for l in open(f)][-1]; z = [x.split() for x in c['speed']][4:]; col = lambda n: sorted(float(x[x.index(n)+1]) for x in z if n in x); u, w = col('runs/s'), col('pictures/s'); q = dict(speed=f'{u[len(u)//2]/.6:.0f} (low {u[len(u)//10]/.6:.0f})', pictures=w[len(w)//2], repeats=c['dryrest'].get('card_xrun_ms'))
        a = g[0] if g and g[0] else {}
        print(f"  {n+str(i):12} speed {q.get('speed')} pictures {q.get('pictures')} repeats {q.get('repeats')} | breaks a min {a.get('cut', -1):.1f} lost {a.get('lost', -1):.0f} ms longest {a.get('longest', -1):.0f} ms peak {a.get('peak', 0):.2f} | threads {[x[1] for x in t.get('threads', [])[:3]]} pss {t.get('mem', {}).get('Pss')} MB | {(t.get('driver') or [['', '?']])[0][1][:8]} errors {[os.path.basename(e) for e in glob.glob(d+'/*.err') if os.path.getsize(e)]}")
        for f in glob.glob(d+'/n-*.gz')+glob.glob(d+'/q-*.gz')+glob.glob(d+'/pos-*-shot*'): pics.setdefault(re.sub(r'.*(shipped|drvmap|drvmapcopy)\d-?', '', f), {}).setdefault(hashlib.sha256(gzip.open(f).read().split(b'\n', 1)[-1]).hexdigest()[:6], []).append(n+str(i))
    for p, h in sorted(pics.items()): print('   ', p, 'all the same' if len(h) == 1 else ' | '.join(','.join(x) for x in h.values()))
