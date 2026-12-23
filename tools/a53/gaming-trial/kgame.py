# On B, detached. argv: OUT GAME ARM...   GAME is PSP or DS. ARM is LEAD[r], e.g. 0 3 3r 4r. One launch per arm, 40 presses and 30 s of play each.
# LEAD@X picks settings for the PSP, on a copy of its SYSTEM folder: a as it is, b FrameSkip 0, c also without copy_image, d as it is with the trial driver.
# LEAD@KEY=VALUE,KEY=VALUE sets those lines in a file for this game, a copy of the main one, which the start script never rewrites.
# SECTION/KEY=VALUE also works where the file has no such line yet. ASSETS is another folder of PPSSPP's own files.
# LEAD@count counts the graphics calls into gl.txt. It slows the game, so use it only for the counts.
# The race's sound goes to snd-*.f32 and choppy.jsonl for choppy-sum.py.
# GAMEBIN is another build of the game's program. PRESSES is 40 by default.
# STEADY=1 keeps the accelerator down in the last 30 s and records the sound only then, with no picture taken meanwhile.
# PROF=1 looks at the graphics chip and the threads during the last 30 s; profiling must be switched on around it (block.py does).
# The lines of gameenv go into the game's environment, through the shell wrapper of the kiosk.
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
MINE=open(L+'mine.log','a',buffering=1)
def key(c,v): MINE.write(f'{time.monotonic():.4f} {c} {v}\n'); os.write(fd,struct.pack('=qqHHi',0,0,1,c,v)+struct.pack('=qqHHi',0,0,0,0,0))
def tap(c,d=.08): t=now(); key(c,1); time.sleep(d); key(c,0); return t
def temps(): return {r(f'/sys/class/thermal/thermal_zone{i}/type'):int(r(f'/sys/class/thermal/thermal_zone{i}/temp','99999')) for i in range(4)}
def gate(): t=temps(); assert max(t.values())<85000 and int(r('/sys/class/power_supply/battery/capacity','0'))>=20,'gate'; return t
GPU='/sys/devices/platform/soc/1800000.gpu/'
def snapshot(f,ids):   # the format psp_gpu_usage.py reads
    t=['BIRD_DRM_SNAPSHOT '+r('/proc/uptime').split()[0]]
    for n,p in ids:
        for d in glob.glob(p+'/fdinfo/*'):
            x=r(d)
            if re.search(r'(?m)^drm-driver:\s*panfrost$',x): t+=[f'BIRD_DRM_FD {n} {p[6:]} {os.path.basename(d)}']+re.findall(r'(?m)^drm-(?:driver|client-id|(?:engine|cycles|curfreq|maxfreq)-(?:fragment|vertex-tiler)):.*$',x)
    open(L+f,'w').write('\n'.join(t)+'\n')
def prof(k):   # PROF=1: the last 30 s with the chip's counters and 10 s of every context switch (gpu-0, gpu-1, sched.txt)
    g=next(p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') in ('ppsspp','game-real')); ids=[('ppsspp',g),('bird-kiosk',f'/proc/{k}')]; clk=[]
    snapshot('gpu-0',ids); q=time.monotonic(); sp.Popen(f'sleep 5; {L}sched {g[6:]} 10 > {L}sched.txt',shell=True)
    while time.monotonic()-q<30: clk.append((r('/sys/class/devfreq/1800000.gpu/cur_freq'),r(POL+'scaling_cur_freq'))); time.sleep(.5)
    snapshot('gpu-1',ids); return clk
PRESS=int(os.environ.get('PRESS','311')); mounts=[]
def bind(src,dst): sp.run(['mount','--bind',src,dst],check=True); mounts.append(dst)
def wrapper(name,target,body):
    open(L+name+'-real','a').close(); bind(target,L+name+'-real'); open(L+name+'-wrap','w').write('#!/bin/sh\n'+body+f'exec {L}{name}-real "$@"\n'); os.chmod(L+name+'-wrap',0o755); bind(L+name+'-wrap',target)
SYS='/storage/.config/ppsspp/PSP/SYSTEM'; IDS=('UCUS98712','UCES00465')
def settings(x):
    env={'c':'export MESA_EXTENSION_OVERRIDE="-GL_OES_copy_image -GL_EXT_copy_image -GL_NV_copy_image -GL_ARB_copy_image"\n','d':f'export LIBGL_DRIVERS_PATH={L}fix/drv3\n'}.get(x,''); open(L+'gameenv','w').write(env)
    if x=='count': open(L+'gameenv','w').write(f'export LD_PRELOAD={L}glprof.so\n')
    if not x: return
    sp.run(f'rm -rf {L}sys; cp -a {SYS} {L}sys',shell=True,check=True); f=L+'sys/ppsspp.ini'
    if '=' in x:
        # PPSSPP takes everything from the game's file, the buttons too: what is missing there is its default, not the main file's value
        t=open(f,encoding='utf-8-sig').read()
        for a,b in (y.split('=') for y in x.split(',')):
            z,a=a.split('/') if '/' in a else ('',a); t,n=re.subn(rf'(?m)^{a} = .*$',f'{a} = {b}',t)
            if z and not n: t,n=re.subn(rf'(?m)^\[{z}\]$',f'[{z}]\n{a} = {b}',t)
            assert n==1,(a,n)
        open(f,'w').write(t)   # for what a game's own file can't set, such as InflightFrames
        for g in IDS: open(L+f'sys/{g}_ppsspp.ini','w').write(t+'\n'+open(L+'sys/controls.ini',encoding='utf-8-sig').read())
    if x in ('b','c'): t,n=re.subn(r'(?m)^FrameSkip = .*$','FrameSkip = 0',open(f,encoding='utf-8-sig').read()); assert n==1; open(f,'w').write(t)
    bind(L+'sys',SYS)
def session(whole):
    arm,_,x=whole.partition('@'); settings(x)
    try: return play(arm,whole)
    finally:
        while x and SYS in mounts: sp.run(['umount',SYS],check=True); mounts.remove(SYS)
def play(arm,whole):
    for f in glob.glob(L+'trace3-*')+[L+'dump3']:
        if os.path.exists(f): os.unlink(f)
    open(L+'lead','w').write(arm.rstrip('r')); o=dict(game=rel,arm=whole,env=r(L+'gameenv'),heat0=gate()); unit=None; assert not os.path.exists(REC)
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
        # The same timed presses every time bring each launch to the same race. HOLD is the accelerator.
        time.sleep(11 if sys.argv[2]=='DS' else 22)
        for c,w in ([(304,2)]*3+[(305,3)]*8+[(305,12)] if sys.argv[2]=='DS' else [(304,4)]*7+[(304,3),(304,4),(304,12)]): tap(c,.1); time.sleep(w)
        HOLD=305 if sys.argv[2]=='DS' else 304; key(HOLD,1); g0=time.monotonic()
        o['at']=[]
        def shot(): o['at'].append(now()); sp.run([sys.executable,'-B',L+'grab.py',L+f'k-{sys.argv[2]}-{whole}-{len(glob.glob(L+"k-*"))}'],capture_output=True)
        for i in range(6): time.sleep(max(0,g0+i-time.monotonic())); shot()  # the start, one a second, at the same moments in every run
        o['shot']=[now()]; label=f'psp-{whole}-{int(time.time())}'; STEADY=os.environ.get('STEADY')
        def record(): raw=open(L+f'snd-{label}.f32','wb'); return raw,sp.Popen(['parec','--raw','-d','@DEFAULT_MONITOR@','--format=float32le','--rate=48000','--channels=2'],env=dict(os.environ,XDG_RUNTIME_DIR='/var/run/0-runtime-dir',PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir'),stdout=raw,stderr=sp.DEVNULL)
        if not STEADY: raw,rec=record()
        dry=sp.Popen([L+'dry-sound','--presses','0','--settle','0','--listen','55'],env=dict(os.environ,ANY='1',XDG_RUNTIME_DIR='/var/run/0-runtime-dir'),stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
        c0=[int(x) for x in r('/proc/stat').splitlines()[0].split()[1:9]]; o['window']=[now()]; random.seed(7); pr=[]
        for i in range(int(os.environ.get('PRESSES','40'))): pr.append(tap(PRESS)); time.sleep(.45+random.random()*.05)
        STEADY or key(HOLD,0); o['presses']=pr; shot()
        if STEADY: key(HOLD,1); time.sleep(1); raw,rec=record(); time.sleep(.5)
        o['quiet']=[now()]; o['clocks']=prof(k) if os.environ.get('PROF') else time.sleep(30); o['quiet'].append(now())
        if STEADY: rec.terminate(); rec.wait()
        shot(); key(HOLD,0)  # speed: the race clock between these two pictures
        o['window'].append(now()); c1=[int(x) for x in r('/proc/stat').splitlines()[0].split()[1:9]]
        o['idle']=1-0 and (c1[3]+c1[4]-c0[3]-c0[4])/(sum(c1)-sum(c0)); o['khz']=r(POL+'scaling_cur_freq'); o['heat']=gate(); o['dry']=dry.communicate(timeout=20)[0].strip(); rec.terminate(); rec.wait(); raw.close(); sp.run(['gzip','-1f',L+f'snd-{label}.f32']); o['label']=label; o['shot'].append(now())
        g=[p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') in ('ppsspp','game-real','drastic')]; o['mem']={k:int(v)//1024 for p in g for k,v in re.findall(r'(?m)^(Rss|Pss):\s+(\d+)',r(p+'/smaps_rollup'))}; o['env_seen']=[re.findall(r'(?:MESA_EXT|LIBGL_DRI)[^\0]*',r(p+'/environ')) for p in g]; o['dri']=sorted({l.split()[-1] for p in g for l in r(p+'/maps').splitlines() if '_dri.so' in l or 'libgallium' in l})
        open(L+'choppy.jsonl','a').write(json.dumps(dict(game=rel,label=label,how='race',pipewire='',body=0,loaded=o['dri'],dry20='',dryrest='',resumed='',mC=0,speed=[]))+'\n')
        shot(); open(L+'dump3','w').close(); q=time.monotonic()  # asked for every 30 pictures, and a menu shows few
        while not glob.glob(L+'trace3-*') and time.monotonic()-q<20: time.sleep(.2)
        time.sleep(1); T=[r(f) for f in glob.glob(L+'trace3-*')]; o['trace']=max(T,key=len).splitlines() if T else []
    finally:
        t=now()
        if unit and os.path.exists(REC): sp.run(['bird-scope','stop',unit,inv],capture_output=True,timeout=30)
        while (os.path.exists(REC) or glob.glob(P+'content-runner-*.state')) and now()-t<25e9: time.sleep(.03)
        o['leave_ms']=(now()-t)/1e6; time.sleep(3); o['menu']=[r(p+'/comm') for p in glob.glob('/proc/[0-9]*') if r(p+'/comm')=='bird-launcher']; o['left']=glob.glob(P+'content-runner-*.state')
    # what the game itself used: it writes its own settings back when it leaves
    o['used']={g:re.findall(r'(?m)^(?:FrameSkip|AutoFrameSkip|SkipGPUReadbackMode|BloomHack|SkipBufferEffects|InflightFrames|SASMixingThread) = .*$',r(SYS+f'/{g}ppsspp.ini')) for g in ['']+[i+'_' for i in IDS]}
    return o
try:
    wrapper('kiosk','/flash/bird/bird-kiosk',f'BIRD_KIOSK_COMMIT_LEAD_MS=$(cat {L}lead); export BIRD_KIOSK_COMMIT_LEAD_MS\n[ ! -s {L}gameenv ] || . {L}gameenv\n'); os.environ.get('ASSETS') and bind(os.environ['ASSETS'],'/storage/.config/ppsspp/assets'); open(L+'game-real','a').close(); bind(os.environ.get('GAMEBIN') or exe,L+'game-real'); bind(L+'pre',exe)
    for a in sys.argv[3:]:
        try: out.write(json.dumps(session(a))+'\n')
        except Exception as x: out.write(json.dumps(dict(game=rel,arm=a,error=repr(x)))+'\n')
finally:
    for m in mounts[::-1]: sp.run(['umount',m])
    out.write('DONE\n')
