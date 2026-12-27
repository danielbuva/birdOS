# SPDX-License-Identifier: GPL-2.0-or-later
# On the unit, in /run/bird-lab/games23, shadow.sh on, under quiet.sh. argv: OUT PICTURES LABEL=SYSTEM/FILE   Plays the start of one game with the installed driver and records every
# graphics call with its data: egltrace.so (apitrace, MIT) lies over libGLESv2.so.2 and brings the real one along as real-gles.so. TRACE names the recording.
# swaps.so notes the pictures as in games.py; the ones it reads go to TRACE.live as sums, so that play.py can prove that the recording shows what the game showed.
import hashlib, os
L0 = os.path.dirname(os.path.abspath(__file__)) + '/'
src = open(L0 + 'games.py').read(); cut = 'for label, rel, _ in jobs:'; assert src.count(cut) == 1
exec(src.split(cut)[0])
label, rel, _ = jobs[0]; TRACE = os.environ['TRACE']; GLES = os.path.realpath('/usr/lib/libGLESv2.so.2')
shutil.copyfile(GLES, L + 'real-gles.so')
over = (L + 'egltrace.so', GLES)
if rel.startswith('PSP/'):   # PPSSPP runs under bird-kiosk, which can't start with the recorder over its own library: only the player gets it
    os.makedirs('/tmp/psprec', exist_ok=True); shutil.copy('/usr/bin/ppsspp', '/tmp/psprec/ppsspp')
    open(L + 'ppsspp-traced', 'w').write('#!/bin/sh\nLD_PRELOAD=' + L + 'egltrace.so exec /tmp/psprec/ppsspp "$@"\n'); os.chmod(L + 'ppsspp-traced', 0o755)
    over = (L + 'ppsspp-traced', os.path.realpath('/usr/bin/ppsspp'))
for f in glob.glob(L + 'look-*') + glob.glob('/storage/roms/savestates/*'): os.path.isfile(f) and os.unlink(f)
if os.path.exists(TRACE): os.unlink(TRACE)
open(L + 'trace-to', 'w').write(TRACE + '\n'); done = []
with open(LOG, 'wb') as f: f.truncate(8 + 24 * 40000)
try:
    for x, y in ((L + 'swaps.so', EGL), over): sp.run(['mount', '--bind', x, y], check=True); done.append(y)
    once(label, rel, '', 'again')
finally:
    for y in reversed(done): sp.run(['umount', y], check=True)
    os.unlink(L + 'trace-to')
o = json.loads(open(out).read().splitlines()[-1]); live = {}
for f in glob.glob(L + 'look-*'):
    d = open(f, 'rb').read(); w, h = struct.unpack_from('2i', d); p = bytearray(d[8:]); p[3::4] = b'\xff' * (w * h); s = hashlib.md5()
    for y in range(h - 1, -1, -1): s.update(p[y * w * 4:(y + 1) * w * 4])
    live[int(f[-5:])] = s.hexdigest().upper(); size = w, h; os.unlink(f)
json.dump(live, open(TRACE + '.live', 'w'))
print('RECORDED', label, os.path.getsize(TRACE), 'bytes,', count(), 'pictures, size', size if live else None, 'alive', o.get('alive'), 'error', o.get('error'), 'driver', o.get('driver'), flush=True)
