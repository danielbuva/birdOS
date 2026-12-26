# On the unit, under quiet.sh, lab on.  python3 -B hold.py OUT GAME   keeps one game open and does what lines written to /run/bird-lab/do say, until "leave" or 10 minutes without a line:
#   tap CODE [TIMES] | chord CODE CODE | shot NAME | wait S.  Each line ends with a line in OUT.
import sys; A=sys.argv; L='/run/bird-lab/'; sys.argv=[A[0],A[1],'-']
exec(open(L+'many.py').read().split("\nLOG = os.environ")[0])
import traceback
os.makedirs(L+'shots',exist_ok=True); note=lambda **o: print(json.dumps(o),file=open(out,'a'),flush=True); do=L+'do'
if os.path.exists(do): os.unlink(do)
os.mkfifo(do); f=os.fdopen(os.open(do,os.O_RDWR|os.O_CLOEXEC),'r'); import select
try:
    gate(); note(sound=launch(A[2])); time.sleep(6); note(ready=1)
    while True:
        if not select.select([f],[],[],600)[0]: note(idle=1); break
        w=f.readline().split()
        if not w: continue
        if w[0]=='leave': break
        if w[0]=='tap':
            for _ in range(int(w[2]) if len(w)>2 else 1): tap(int(w[1])); time.sleep(.35)
        elif w[0]=='chord': key(int(w[1]),1); time.sleep(.12); tap(int(w[2])); time.sleep(.1); release()
        elif w[0]=='shot': write(w[1],panel(),True)
        elif w[0]=='wait': time.sleep(float(w[1]))
        note(did=' '.join(w))
except BaseException: note(stopped=traceback.format_exc()[-1200:]); raise
finally:
    os.unlink(do); release()
    if busy(): key(314,1); time.sleep(.1); key(315,1); time.sleep(.1); release(); wait(lambda: not busy(),40,'it did not leave')
    note(left=1)
