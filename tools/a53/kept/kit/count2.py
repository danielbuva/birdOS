# On the unit, in /run/bird-lab, shadow.sh on, under quiet.sh. argv: OUT N SECONDS LABEL=SYSTEM/FILE ...
# Counts what kept code could replace in a real game. The lab core (cores/dkept.so: the optimizer's translator a73eda7d with the
# kept-code patch, counting only, no kept code) writes NUMBERS ONLY to count-LABEL.txt: the share of the translated code's work in
# blocks that kept code could replace, what stands in the way for the rest, and how many blocks come back the same in a later
# session. Each game plays its own opening without a key for SECONDS, N sessions; count-LABEL-I.txt is the file after session I.
# starts.py is the optimizer's, unchanged: it starts the game, waits for its first picture and leaves with Select + Start.
import os, sys
L0 = os.path.dirname(os.path.abspath(__file__)) + '/'; A = sys.argv
src = open(L0 + 'starts.py').read().split('KINDS =')[0]
assert 'time.sleep(3); w.go = False' in src
src = src.replace('time.sleep(3); w.go = False', 'w.go = False; time.sleep(SECONDS)')
SECONDS = int(A[3])
sys.argv = [A[0], A[1], A[2]] + A[4:]; __file__ = L0 + 'starts.py'; exec(src)
CORE, ENV = '/usr/lib/libretro/' + os.environ.get('CORE', 'flycast2021') + '_libretro.so', '/run/bird-lab/kept.env'
for i in range(N):
    for label, rel, _ in jobs:
        if os.path.exists(L + 'stop'): sys.exit()
        wait(lambda: not busy() and not claims() and not sounds(), 90, 'the last game is still open')
        count = f'{L}count-{label}.txt'; open(ENV, 'w').write(f'BIRD_KEPT_COUNT={count}\n')
        sp.run(['mount', '--bind', L + 'cores/dkept.so', CORE], check=True)
        try: once(f'{label}-{i + 1}', rel, '', 'again')
        finally: sp.run(['umount', CORE], check=True); os.unlink(ENV)
        if os.path.exists(count): shutil.copyfile(count, f'{L}count-{label}-{i + 1}.txt')
        print(open(out).read().splitlines()[-1][:600], flush=True)
