# On B, detached. argv: OUT GAME ARM...   GAME is PSP or DS. ARM is LEAD[r], e.g. 0 3 3r 4r. One launch per arm, 40 presses and 30 s of play each.
# The kiosk and the game get lab wrappers by bind mount only; nothing is written to BIRD or SYSTEM.
import glob, json, os, random, re, signal, struct, subprocess as sp, sys, time
L='/run/bird-lab/'; P='/run/bird/'; REC=P+'content-session.pid'; POL='/sys/devices/system/cpu/cpufreq/policy0/'
rel,exe={'PSP':('PSP/WipeoutPulse.cso','/usr/bin/ppsspp'),'DS':('NDS/MarioKartDS.nds','/usr/config/drastic/drastic')}[sys.argv[2]]
def r(p,d=''):
    try: return open(p,errors='replace').read().strip()
    except OSError: return d
out=open(sys.argv[1],'a',buffering=1); now=lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
pad=next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name')=='H700 Gamepad'); fd=os.open('/dev/input/'+os.path.basename(pad),os.O_RDWR|os.O_NONBLOCK|os.O_CLOEXEC)
def key(c,v): os.write(fd,struct.pack('=qqHHi',0,0,1,c,v)+struct.pack('=qqHHi',0,0,0,0,0))
def tap(c,d=.08): t=now(); key(c,1); time.sleep(d); key(c,0); return t
def temps(): return {r(f'/sys/class/thermal/thermal_zone{i}/type'):int(r(f'/sys/class/thermal/thermal_zone{i}/temp','99999')) for i in range(4)}
def gate(): t=temps(); assert max(t.values())<85000 and int(r('/sys/class/power_supply/battery/capacity','0'))>=20,'gate'; return t
PRESS=int(os.environ.get('PRESS','304')); mounts=[]
def bind(src,dst): sp.run(['mount','--bind',src,dst],check=True); mounts.append(dst)
def wrapper(name,target,body):
    open(L+name+'-real','a').close(); bind(target,L+name+'-real'); open(L+name+'-wrap','w').write('#!/bin/sh\n'+body+f'exec {L}{name}-real "$@"\n'); os.chmod(L+name+'-wrap',0o755); bind(L+name+'-wrap',target)
def session(arm):
    for f in glob.glob(L+'trace3-*')+[L+'dump3']:
        if os.path.exists(f): os.unlink(f)
    open(L+'lead','w').write(arm.rstrip('r')); o=dict(game=rel,arm=arm,heat0=gate()); unit=None; assert not os.path.exists(REC)
    for n,b in (('bird-launch-request',f'1\nx\nG\n/storage/roms/{rel}\n'),('bird-launch-action','10\n')): open(P+n+'.lab','w').write(b); os.rename(P+n+'.lab',P+n)
    e=r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e),signal.SIGTERM)
    else: sp.run(['systemctl','restart','essway'],timeout=20)
    try:
        t=time.monotonic()
        while not re.search('^control_group=/',r(REC),re.M): assert time.monotonic()-t<20,'no session'; time.sleep(.02)
        unit,inv=(re.search('^%s=(.*)'%k,r(REC),re.M)[1] for k in ('unit','invocation_id'))
        time.sleep(3); k=[int(p[6:]) for p in glob.glob('/proc/[0-9]*') if r(p+'/comm')=='bird-kiosk' or 'kiosk-real' in r(p+'/cmdline')]; assert len(k)==1,k; k=k[0]
        o['lead_env']=re.findall('BIRD_KIOSK_COMMIT_LEAD_MS=(\\d+)',r(f'/proc/{k}/environ'))
        if arm.endswith('r'): os.sched_setscheduler(k,os.SCHED_FIFO|os.SCHED_RESET_ON_FORK,os.sched_param(1))
        o['prio']=[os.sched_getscheduler(k),os.sched_getparam(k).sched_priority]
        # The same timed presses every time bring each launch to the same place.
        S=time.monotonic(); i=0; seq=[315,304,305,315,547,304]
        demo=sys.argv[2]=='DS'  # Mario Kart DS plays its own races when left alone
        if demo: time.sleep(75)
        while not demo and time.monotonic()-S<60: tap(seq[i%6],.1); i+=1; time.sleep(max(0,S+i*1.5-time.monotonic()))
        sp.run([sys.executable,'-B',L+'grab.py',L+f'k-{sys.argv[2]}-{arm}-{len(glob.glob(L+"k-*"))}'],capture_output=True)
        dry=sp.Popen([L+'dry-sound','--presses','0','--settle','0','--listen','55'],env=dict(os.environ,ANY='1',XDG_RUNTIME_DIR='/var/run/0-runtime-dir'),stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
        c0=[int(x) for x in r('/proc/stat').splitlines()[0].split()[1:9]]; o['window']=[now()]; random.seed(7); pr=[]
        for i in range(40): pr.append(tap(PRESS)); time.sleep(.45+random.random()*.05)
        o['presses']=pr; o['quiet']=[now()]; time.sleep(30); o['quiet'].append(now()); o['window'].append(now()); c1=[int(x) for x in r('/proc/stat').splitlines()[0].split()[1:9]]
        o['idle']=1-0 and (c1[3]+c1[4]-c0[3]-c0[4])/(sum(c1)-sum(c0)); o['khz']=r(POL+'scaling_cur_freq'); o['heat']=gate(); o['dry']=dry.communicate(timeout=20)[0].strip()
        sp.run([sys.executable,'-B',L+'grab.py',L+f'k-{sys.argv[2]}-{arm}-{len(glob.glob(L+"k-*"))}'],capture_output=True)
        open(L+'dump3','w').close(); time.sleep(3); T=[r(f) for f in glob.glob(L+'trace3-*')]; o['trace']=max(T,key=len).splitlines() if T else []
    finally:
        t=now()
        if unit and os.path.exists(REC): sp.run(['bird-scope','stop',unit,inv],capture_output=True,timeout=30)
        while (os.path.exists(REC) or glob.glob(P+'content-runner-*.state')) and now()-t<25e9: time.sleep(.03)
        o['leave_ms']=(now()-t)/1e6; time.sleep(3); o['menu']=[r(p+'/comm') for p in glob.glob('/proc/[0-9]*') if r(p+'/comm')=='bird-launcher']; o['left']=glob.glob(P+'content-runner-*.state')
    return o
try:
    wrapper('kiosk','/flash/bird/bird-kiosk',f'BIRD_KIOSK_COMMIT_LEAD_MS=$(cat {L}lead); export BIRD_KIOSK_COMMIT_LEAD_MS\n'); open(L+'game-real','a').close(); bind(exe,L+'game-real'); bind(L+'pre',exe)
    for a in sys.argv[3:]:
        try: out.write(json.dumps(session(a))+'\n')
        except Exception as x: out.write(json.dumps(dict(game=rel,arm=a,error=repr(x)))+'\n')
finally:
    for m in mounts[::-1]: sp.run(['umount',m])
    out.write('DONE\n')
