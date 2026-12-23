# drive.py LAUNCH|KEYS|shot NAME...: lab hand driving. tokens: launch:REL  w:SEC  CODE[:HOLD]  shot:NAME  leave
import glob,os,re,signal,struct,subprocess as sp,sys,time
sys.path.insert(0,'/run/bird-lab'); import grab
P='/run/bird/'; REC=P+'content-session.pid'
r=lambda p: open(p,errors='replace').read().strip() if os.path.exists(p) else ''
pad=next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name')=='H700 Gamepad'); fd=os.open('/dev/input/'+os.path.basename(pad),os.O_RDWR|os.O_NONBLOCK)
def key(c,v): os.write(fd,struct.pack('=qqHHi',0,0,1,c,v)+struct.pack('=qqHHi',0,0,0,0,0))
for t in sys.argv[1:]:
    a,_,b=t.partition(':')
    if a=='launch':
        for n,x in (('bird-launch-request',f'1\nx\nG\n/storage/roms/{b}\n'),('bird-launch-action','10\n')): open(P+n+'.lab','w').write(x); os.rename(P+n+'.lab',P+n)
        e=r(P+'initramfs-launcher.pid')
        if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e),signal.SIGTERM)
        else: sp.run(['systemctl','restart','essway'],timeout=20)
        while not re.search('^control_group=/',r(REC),re.M): time.sleep(.05)
    elif a=='w': time.sleep(float(b))
    elif a=='shot': grab.grab('/run/bird-lab/d-'+b)
    elif a=='leave':
        u,i=(re.search('^%s=(.*)'%k,r(REC),re.M)[1] for k in ('unit','invocation_id')); sp.run(['bird-scope','stop',u,i],timeout=30)
        t0=time.monotonic()
        while (os.path.exists(REC) or glob.glob(P+'content-runner-*.state')) and time.monotonic()-t0<25: time.sleep(.05)
    else: key(int(a),1); time.sleep(float(b or .1)); key(int(a),0); time.sleep(.3)
