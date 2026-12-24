# On the unit. argv: LABEL PERIOD COMMAND...   Runs COMMAND and takes back the graphics buffers that wait every PERIOD seconds meanwhile (0: never), for docs/MESA_MAPPED_BO_REVIEW.md.
# Writes only the value 2 to drop_caches. One line in gate.jsonl: how it ended, purges asked, what the kernel said it took back ("Purging N bytes", at most ten lines in five seconds,
# the rest only counted as `suppressed`), every other new kernel line about graphics or a crash, and the driver files any program had loaded meanwhile.
import hashlib, json, os, re, signal, subprocess as sp, sys, threading, time
label, period, cmd = sys.argv[1], float(sys.argv[2]), sys.argv[3:]; k = os.open('/dev/kmsg', os.O_RDONLY | os.O_NONBLOCK); os.lseek(k, 0, 2); o = dict(label=label, period=period, cmd=cmd, purges=0, lines=0, bytes=0, suppressed=0, lost=0, other=[], drivers={}); go = [True]
BAD = re.compile(r'panfrost|gpu|drm|segfault|unhandled|oops|BUG|Out of memory|oom|hung|rcu', re.I)
def read():
    while True:
        try: s = os.read(k, 8192).decode(errors='replace').split('\n')[0]
        except BlockingIOError: return
        except BrokenPipeError: o['lost'] += 1; continue   # lines overwritten before they were read
        t = s.partition(';')[2]; m = re.search(r'Purging (\d+) bytes', t); n = re.search(r'(\d+) callbacks suppressed', t)
        if m: o['lines'] += 1; o['bytes'] += int(m[1])
        elif n and 'panfrost' in t: o['suppressed'] += int(n[1])
        elif BAD.search(t) and len(o['other']) < 40: o['other'].append(t[:200])
def purge():
    while go[0]:
        with open('/proc/sys/vm/drop_caches', 'w') as f: f.write('2\n')
        o['purges'] += 1; time.sleep(period)
def loaded(pid):
    for l in open(f'/proc/{pid}/maps'):
        f = l.split()[-1]
        if '_dri.so' in f and f not in o['drivers']: o['drivers'][f] = hashlib.sha256(open(f'/proc/{pid}/root'+f, 'rb').read()).hexdigest()[:8]
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1)); t0 = time.monotonic(); p = sp.Popen(cmd, stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
if period: threading.Thread(target=purge, daemon=True).start()
out = []; look = 0; threading.Thread(target=lambda: [out.append(l.rstrip()) for l in p.stdout], daemon=True).start()
try:
    while p.poll() is None:
        read(); time.sleep(.1)
        if time.monotonic() > look:
            look = time.monotonic()+(1 if not o['drivers'] else 15)
            for q in os.listdir('/proc'):
                if q.isdigit():
                    try: loaded(q)
                    except OSError: pass
finally:
    go[0] = False
    if p.poll() is None: p.terminate(); p.wait(30)
    time.sleep(.3); read(); o.update(exit=p.returncode, seconds=round(time.monotonic()-t0, 1), out=out[-12:]); open('/run/bird-lab/gate.jsonl', 'a').write(json.dumps(o)+'\n')
sys.exit(p.returncode)
