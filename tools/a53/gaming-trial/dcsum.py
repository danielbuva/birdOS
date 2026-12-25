# Host. RUN-FOLDER...   Two Dreamcast cores played by many.py: a table for each game. Speed is by the sound samples the core makes. Emulation and drawing are the two
# busiest threads, in % of a core for each stretch of ten seconds. A stretch marked ! is under 97 % speed with its busiest thread at 95 % or more: there the processor is the limit.
import json, sys
for d in sys.argv[1:]:
    rows = [json.loads(l) for l in open(d+'/many.jsonl')]; print('\n'+rows[0]['game'].split('/', 1)[1])
    for o in rows:
        a = o['arm']; bad = [k for k in ('crash', 'error', 'stopped', 'by force', 'hangs1', 'kernel') if o.get(k)]; v = o.get('speed') or []; at = [b[0] for b in o.get('busy', [])]
        if v:
            b = o.get('breaks') or {}; print(f'  {a}: speed {sum(v)/len(v):.1f} %, slowest ten seconds {min(sum(v[i:i+5])/5 for i in range(max(1, len(v)-4))):.0f} %, silent {b.get("ms", 0)/1000:.1f} s in {b.get("n", 0)} breaks, first picture {o.get("start")} ms, leaving {o.get("leave")} ms, start again {o.get("again")} ms, leaving {o.get("leave2")} ms, heat {o["heat"]/1000:.0f}')
            T = o.get('threads', []); base = T[0][0] if T else 0; line = []
            for (t0, x), (t1, y) in zip(T, T[1:]):
                if t1-t0 < 4: continue
                w = sorted(((n[1]-x.get(k, [0, 0])[1])/(t1-t0), n[0]) for k, n in y.items())[::-1][:2]; s0, s1 = 22+t0-base, 22+t1-base; c = [p for p, m in zip(v, at) if s0 < m <= s1+.5]; s = sum(c)/len(c) if c else 0
                line.append(f'{s0:.0f}-{s1:.0f} s {s:.0f} % ({w[0][0]:.0f}+{w[1][0]:.0f})'+('!' if s < 97 and w[0][0] >= 95 else ''))
            print('    '+', '.join(line))
        else: print(f'  {a}: start {o.get("start") or o.get("again")} ms, leaving {o.get("leave2")} ms, went on where it was: {o.get("resumed")}')
        x, y = o.get('card before'), o.get('card')
        if y is not None or x is not None: print('    memory card:', ', '.join(f'{k} {"new" if k not in (x or {}) else "same" if x[k] == y[k] else "changed"} ({y[k][0]} blocks)' for k in (y or {})) or 'empty', *[f'{k} GONE' for k in (x or {}) if k not in (y or {})])
        for k in bad: print('    LOOK:', k, str(o[k])[:300])
