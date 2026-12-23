# On the unit. SECONDS OUT [CPUS]   Every thread the open RetroArch ever has in that time, with its policy, priority, nice value and allowed cores, looked at 5 times a second.
# With CPUS (1-3) the game is kept to those cores first; new threads inherit it.
import collections, os, subprocess as sp, sys, time
T = float(sys.argv[1]); pin = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else ''; pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; seen = collections.OrderedDict(); t0 = time.monotonic(); D = f'/proc/{pid}/task'
want = set(range(int(pin[0]), int(pin[-1])+1)) if pin else None
while time.monotonic()-t0 < T:
    try: ts = os.listdir(D)
    except OSError: break
    for t in ts:
        try:
            if want and os.sched_getaffinity(int(t)) != want: os.sched_setaffinity(int(t), want)
            s = open(f'{D}/{t}/stat').read(); a = s[s.rindex(')')+2:].split(); k = (s[s.index('(')+1:s.rindex(')')], 'nice '+a[16], 'policy '+a[38], 'rt '+a[37], 'cpus '+','.join(map(str, sorted(os.sched_getaffinity(int(t))))))
        except (OSError, ValueError): continue
        seen.setdefault(k, set()).add(t)
    time.sleep(.2)
open(sys.argv[2], 'w').write(''.join(f'{len(v)} threads {k}\n' for k, v in seen.items()))
