#!/usr/bin/env python3
# B1 on B, detached: python3 -B kiosk.py OUT. Stops the menu, runs bird-kiosk by hand, always starts the menu again.
import fcntl, json, os, signal, socket, subprocess as sp, sys, time
D='/run/bird-lab/'; R='/run/bird/'; SOCK='/var/run/0-runtime-dir/wayland-1'; GOV='/sys/devices/system/cpu/cpufreq/policy0/scaling_governor'
r=lambda f: open(f).read().strip()
def w(f,v): open(f,'w').write(v)
def hot(): return max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp')) for i in range(4))
out=open(sys.argv[1],'a',buffering=1); signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
def kiosk(lead, rt=False):
    lock=open(R+'kiosk.lock','a'); fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
    for f in (SOCK, R+'kiosk-ready'):
        if os.path.exists(f): os.unlink(f)
    s=socket.socket(socket.AF_UNIX); s.bind(SOCK); s.listen(128)
    e={'HOME':'/storage','PATH':'/usr/bin:/usr/sbin','XDG_RUNTIME_DIR':'/var/run/0-runtime-dir','WLR_DRM_DEVICES':'/dev/dri/card1','WLR_BACKENDS':'drm,libinput','WLR_LIBINPUT_NO_DEVICES':'1','XKB_CONFIG_ROOT':'/usr/share/X11/xkb','DRIRC_CONFIGDIR':'/dev/null','BIRD_KIOSK_LISTEN':str(s.fileno())}
    if lead is not None: e['BIRD_KIOSK_COMMIT_LEAD_MS']=str(lead)
    p=sp.Popen([os.environ.get('KIOSK','/flash/bird/bird-kiosk')],env=e,pass_fds=[s.fileno(),lock.fileno()],stdout=sp.DEVNULL,stderr=open(D+'kiosk.err','a')); s.close(); lock.close()
    if rt:
        os.sched_setscheduler(p.pid, os.SCHED_FIFO|os.SCHED_RESET_ON_FORK, os.sched_param(1))
        assert os.sched_getparam(p.pid).sched_priority==1, 'priority did not take'
    t=time.monotonic()
    while not os.path.exists(R+'kiosk-ready'):
        assert p.poll() is None and time.monotonic()-t<8, 'kiosk not ready'; time.sleep(.02)
    return p
def stop(p):
    p.terminate()
    try: p.wait(3)
    except sp.TimeoutExpired: p.kill(); p.wait(); out.write('{"error":"kiosk killed"}\n')
    if os.path.exists(R+'kiosk-ready'): os.unlink(R+'kiosk-ready')
def heat():
    z={r(f'/sys/class/thermal/thermal_zone{i}/type'):int(r(f'/sys/class/thermal/thermal_zone{i}/temp')) for i in range(4)}
    z.update({r(f'/sys/class/thermal/cooling_device{i}/type'):int(r(f'/sys/class/thermal/cooling_device{i}/cur_state')) for i in (0,1)}); z['khz']=int(r(GOV.replace('governor','cur_freq'))); z['maxkhz']=int(r(GOV.replace('governor','max_freq'))); return z
def threads(pid): return {t:[r(f'/proc/{pid}/task/{t}/comm'),os.sched_getscheduler(int(t)),os.sched_getparam(int(t)).sched_priority] for t in os.listdir(f'/proc/{pid}/task')}
seen=[]
import glob, random, struct, threading
PRESS='press' in sys.argv; PAD=next('/dev/input/'+os.path.basename(e) for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name')=='H700 Gamepad')
def presser(c):
    fd=os.open(PAD,os.O_RDWR|os.O_NONBLOCK); key=lambda v: os.write(fd,struct.pack('=qqHHi',0,0,1,304,v)+struct.pack('=qqHHi',0,0,0,0,0)); time.sleep(2)
    while c.poll() is None: key(1); time.sleep(.08); key(0); time.sleep(.3+random.random()*.05)
    os.close(fd)
def client(work, frames=1200, bar=False):
    c=sp.Popen([D+'kiosk-latency','--frames',str(frames),'--work',str(work)]+(['--input',PAD] if PRESS else []),env={'XDG_RUNTIME_DIR':'/var/run/0-runtime-dir','WAYLAND_DISPLAY':'wayland-1'},stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
    if PRESS: threading.Thread(target=presser,args=(c,),daemon=True).start()
    t=time.monotonic(); i=0; seen.clear()
    while c.poll() is None:
        assert time.monotonic()-t<frames/60*3+15, 'client stuck'
        if bar:
            socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM).sendto(b'Volume %d\n'%(20+i%5*10),'\0bird-kiosk-osd'); i+=1
        time.sleep(.5)
        if i%4==0 or not bar: seen.append(heat())
    return c.stdout.read().strip()
busy=[]; k=None; gov=r(GOV)
sp.run(['systemctl','stop','essway'],check=True,timeout=30)
try:
    w(GOV,'performance')
    BAR='bar' in sys.argv
    # PLAN: load:arms:works, arms like 3 or 3r (real-time priority 1); rounds go there and back
    for plan in sys.argv[2:]:
        if plan in ('bar','press'): continue
        load,arms,works=plan.split(':'); load=int(load); arms=arms.split(','); works=[int(x) for x in works.split(',')]
        busy=[sp.Popen(['sh','-c','while :; do :; done']) for _ in range(load)]
        for n,arm in enumerate(arms+arms[::-1]):
            k=kiosk(int(arm.rstrip('r')), arm.endswith('r'))
            for work in (works if n<len(arms) else works[::-1]):
                if hot()>82000: raise SystemExit('too hot')
                x=client(work,bar=BAR)
                out.write(json.dumps(dict(load=load,lead=arm,round=n//len(arms),work=work,bar=BAR,heat=seen[2::8],prio=threads(k.pid),out=x))+'\n')
            stop(k); k=None
        [b.kill() for b in busy]; [b.wait() for b in busy]; busy=[]
except BaseException as e: out.write(json.dumps(dict(error=repr(e)))+'\n')
finally:
    [b.kill() for b in busy]
    if k and k.poll() is None: stop(k)
    w(GOV,gov); sp.run(['systemctl','start','essway'],timeout=30); out.write('DONE\n')
