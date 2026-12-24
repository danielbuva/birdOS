# On the unit. OUT START SECONDS   Waits for the game's process, then START seconds, then measures its threads for SECONDS: share of one core, voluntary and forced switches a second; and the memory and driver file.
import glob, hashlib, json, os, re, sys, time
out, start, secs = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]); r = lambda p: open(p, errors='replace').read(); find = lambda: [p for p in glob.glob('/proc/[0-9]*') if name(p) in ('retroarch', 'ppsspp', 'PPSSPPSDL', 'ppsspp-202', 'psp-orig')]
def name(p):
    try: return r(p+'/comm').strip()
    except OSError: return ''
t = time.monotonic()
while not find(): assert time.monotonic()-t < 60, 'no game'; time.sleep(.05)
time.sleep(start); P = max(find(), key=lambda p: int(r(p+'/statm').split()[1])); hz = os.sysconf('SC_CLK_TCK')
def look():
    d = {}
    for p in glob.glob(P+'/task/*'):
        try: s = r(p+'/stat'); a = s[s.rindex(')')+2:].split(); d[p.rsplit('/', 1)[1]] = (s[s.index('(')+1:s.rindex(')')], int(a[11])+int(a[12]), *(int(x) for x in re.findall(r'ctxt_switches:\s+(\d+)', r(p+'/status'))))
        except OSError: pass
    return time.monotonic(), d
a, A = look(); time.sleep(secs); b, B = look(); T = sorted(((B[k][0], round((B[k][1]-A[k][1])/hz/(b-a)*100, 1), *(round((B[k][i]-A[k][i])/(b-a)) for i in (2, 3))) for k in B if k in A), key=lambda x: -x[1])[:8]
drv = sorted({l.split()[-1] for l in r(P+'/maps').splitlines() if '_dri.so' in l}); json.dump(dict(threads=T, mem={k: int(v)//1024 for k, v in re.findall(r'(?m)^(Rss|Pss):\s+(\d+)', r(P+'/smaps_rollup'))}, driver=[(f, hashlib.sha256(open(f, 'rb').read()).hexdigest()[:16]) for f in drv]), open(out, 'w'))
