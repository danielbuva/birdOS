#!/usr/bin/env python3
"""Prepare the exact ordinary host diagnostic in scratch, with elapsed time.
No change to the emulator, cache behavior or source tree; no game assets.
"""
import hashlib
import pathlib
import sys
if len(sys.argv)!=3: raise SystemExit('prepare-fly-timing.py BIRDOS_ROOT NEW_SCRATCH_DIR')
r,w=map(pathlib.Path,sys.argv[1:]);w.mkdir(exist_ok=False)

def read(name, expected):
    p=r/'tools/cloud'/name; b=p.read_bytes()
    if hashlib.sha256(b).hexdigest()!=expected: raise ValueError('diagnostic changed: '+name)
    return b.decode()

def once(p,a,b):
    if p.count(a)!=1: raise ValueError('diagnostic marker changed')
    return p.replace(a,b)

h=read('flycast-state-load-host.c','80a275db3bdcc67d91208085c3567db0a8aeccf8e7ef55acffa8bff2a49746ae')
p=read('check-flycast-state-load.py','c51b1cdae39cc0a01aae8d6cfdcdfa872d08a88cc9932dfd37f1bf3b4b1569ca')
h=once(h,'static retro_time_t audio_started, first_audio, last_audio, longest_gap;', 'static retro_time_t audio_started, first_audio, last_audio, longest_gap, run_started;')
h=once(h,'first_audio = last_audio = longest_gap = 0;', 'first_audio = last_audio = longest_gap = 0;\n    run_started = now();')
h=once(h,'host_gap_us=%lld\\n",','host_gap_us=%lld host_run_us=%lld\\n",')
h=once(h,'(long long)longest_gap);','(long long)longest_gap, (long long)(now() - run_started));')
h=once(h,'assert(unserialize(save, len));','assert(unserialize(save, len));\n    run_started = now();')
h=once(h,'assert(unserialize(changed, len));','assert(unserialize(changed, len));\n    run_started = now();')
# The wide arm calls 96 ordinary separate arithmetic routines in the same
# authored diagnostic loop. It exercises more ordinary translations, not a
# game working set. All raw objects stay in temporary test directories.
wide=once(p,' jsr @r3\n nop\n mov.l r0,@r2',' jsr @r3\n nop\n mov.l wide_addr,r7\n mov #96,r8\nwide_loop:\n mov.l @r7+,r9\n jsr @r9\n nop\n dt r8\n bf wide_loop\n mov.l r0,@r2')
wide=once(wide,'replacement: add #2,r0\n .balign 4096','replacement: add #2,r0\n .balign 4\nwide_addr: .long 0x8c011020\n .balign 4096')
a='add_value:\n add #1,r0\n rts\n nop\n'
b=a+' .org 0x1020\n'+''.join(f' .long 0x{0x8c011800+8*n:08x}\n' for n in range(96))+' .org 0x1800\n'+''.join(f' add #{n+1},r0\n rts\n nop\n nop\n' for n in range(96))
wide=once(wide,a,b)
for name,source in (('tiny',p),('wide',wide)):
    d=w/name;d.mkdir();(d/'check-flycast-state-load.py').write_text(source);(d/'flycast-state-load-host.c').write_text(h)
