# Host: firstsum.py FOLDER   firsts.py's lines as a table, and for each traced start everything over OVER ms (4): long calls, gaps between two calls of one thread, programs started, marks.
import collections, glob, json, os, re, sys
D = sys.argv[1].rstrip('/')+'/'; OVER = float(os.environ.get('OVER', 4)); UNTIL = float(os.environ.get('UNTIL', 1e9)); K = ('request', 'retroarch', 'core', 'buffer', 'card', 'sound', 'frame', 'picture')
print('| Start | '+' | '.join(K)+' | Faults, from the card, processor ms at the picture |\n| --- |'+' ---: |'*(len(K)+1))
rows = [json.loads(l) for l in open(D+'firsts.jsonl')]
for d in rows: d.setdefault('frame', next((t for t, b, _ in d.get('shown') or [] if b != d['shown'][0][1]), None))   # recordings from before firsts.py wrote it
for d in rows: p = d.get('at_picture') or {}; print(f"| {d['label']}{' traced' if d['trace'] else ''} | "+' | '.join(str(d.get(k)) for k in K)+f" | {p.get('faults')}, {p.get('card')}, {p.get('cpu')} |"+(' '+d['error'] if 'error' in d else ''))
WAIT = {'ppoll', 'futex', 'epoll_pwait', 'wait4', 'waitid', 'pselect6', 'rt_sigtimedwait'}
for d in rows:
    f = D+f"steps-{d['label']}.txt"
    if not d.get('zero'): continue
    off = float(d['zero'].split()[2])-d['mono']; print(f"\n== {d['label']}: ms from the press; what waits for another thread is marked ~"); last = {}; out = []; names = {}
    for l in open(f):
        m = re.match(r'(-?[\d.]+) (\d+) (.*?) (\w+)((?: ".*")?.*) = (-?\d+) took ([\d.]+)(.*)', l)
        if not m: continue
        t, id_, who, call, arg, res, took, cost = float(m[1])+off, m[2], m[3], m[4], m[5], m[6], float(m[7]), m[8]
        if t > (d['picture'] or d['sound'])+30 or t > UNTIL: continue
        names[id_] = who; what = f'{call}{arg[:90]} = {res}'
        if id_ in last and t-last[id_][0] >= OVER: out.append((last[id_][0], t-last[id_][0], id_, 'RUNS after '+last[id_][1]+'   before '+what))
        if call == 'execve' and res == '0': out.append((t, took, id_, 'STARTS'+arg+cost))
        elif took >= OVER: out.append((t, took, id_, ('~ ' if call in WAIT else '')+what+cost))
        elif cost and ('libretro.so' in arg or 'd 0xb' in arg): out.append((t, took, id_, 'MARK '+what+cost))
        last[id_] = (t+took, what)
    for k in K: d[k] is None or out.append((d[k], 0, '', '-------- '+k))
    marks = 0
    for t, n, i, w in sorted(out):
        if w.startswith('MARK ioctl'): marks += 1
        if not (w.startswith('MARK ioctl') and marks > 4): print(f'{t:8.1f} {n:7.1f}  {i:>6} {names.get(i, ""):15.15} {w}')
