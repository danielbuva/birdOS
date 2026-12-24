# On the unit, shadow.sh on, volume 0, nothing muting. argv: OUT GAME SECONDS WAY[,WAY...]   One session of the game for each way: as (as it is), max (clock fixed at 1416), pin (both sound threads on CPUs 1-3)
import glob, json, os, re, runpy, subprocess as sp, sys, time
L = '/run/bird-lab/'; out, game, secs, ways = sys.argv[1:]; N = runpy.run_path(L+'save-night.py'); r = N['r']; assert '/bird-shadow/2 /storage/bird-data/Saves ' in open('/proc/self/mountinfo').read()
G = '/sys/devices/system/cpu/cpufreq/policy0/scaling_governor'; S = '/proc/asound/card0/pcm0p/sub0/'; old = r(G); assert ': values=0' in sp.run(['amixer', '-c', '0', 'cget', 'numid=2'], capture_output=True, text=True).stdout
tids = lambda p: {int(t.split('/')[-1]): r(t+'/comm') for t in glob.glob(f'/proc/{p}/task/*')}; put = lambda s: open(out, 'a').write(s+'\n'); u = N['Unit'](); pw, = N['pids']('pipewire'); irq = [(int(p[6:]), r(p+'/comm')) for p in glob.glob('/proc/[0-9]*') if re.search('irq/.*(mmc|sunxi-m)', r(p+'/comm'))]
for w in ways.split(','):
    try:
        N['launch'](game); time.sleep(4); ra, = N['pids']('retroarch'); a = {n: t for t, n in tids(pw).items() if n.startswith('data-loop')}; b = tids(ra); lp = next(t for t, n in b.items() if n.startswith('data-loop')); pl = a['data-loop.0']
        if w == 'max': open(G, 'w').write('performance')
        if w == 'pin': os.sched_setaffinity(pl, {1, 2, 3}); os.sched_setaffinity(lp, {1, 2, 3})
        put(f'== {w} {game} threads {json.dumps(b)} irq {irq}\n'+r(S+'hw_params')+'\n--sw\n'+r(S+'sw_params')+'\n'+'\n'.join(l for l in r('/proc/swaps').splitlines()+r('/proc/meminfo').splitlines() if re.match('/|MemAvail|Swap', l)))
        sp.run([L+'dryrec', out, secs, '0', f'pw:{pl}', f'loop:{lp}', f'main:{ra}']+[f'mmc:{t}' for t, _ in irq[:1]]+[f'sound:{t}' for t, n in b.items() if n == 'audio_driver'][:1]); put('after: '+' '.join(l for l in r('/proc/meminfo').splitlines() if re.match('MemAvail|SwapFree', l)))
        o = {}; u.end('leave', o); N['settle'](False, {}); time.sleep(12)
    finally: open(G, 'w').write(old); os.sched_setaffinity(pl, {0, 1, 2, 3}); [os.kill(p, 15) for p in N['pids']('retroarch')]
