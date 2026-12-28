#!/usr/bin/env python3
"""A Flycast state stays inside the size asked for, a state without its end is refused, and the machine
stands still while the menu is open.

Runs a disc made here, as check-flycast-state-load.py does, and needs what that one needs. The
program opens a display list and fills it on request, so the size can be asked for at the worst moment.
"""
import argparse
from importlib import util
from pathlib import Path
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
spec = util.spec_from_file_location('disc', HERE / 'check-flycast-state-load.py')
disc = util.module_from_spec(spec)
spec.loader.exec_module(disc)

# 0x8c020000 counts. 0x8c020004: 1 opens a list, more sends that many times 32 bytes to it. 0 again when done.
# The vertical blank interrupt's line is set, for only then does the core plug in changed devices.
disc.PAYLOAD = '''.text
.global _start
_start:
 mov.l qacr,r1
 mov #16,r0
 mov.l r0,@r1
 mov.l vblank,r1
 mov #1,r0
 mov.l r0,@r1
 mov.l flag,r1
 mov.l counter,r2
 mov #0,r7
loop:
 add #1,r7
 mov.l r7,@r2
 mov.l @r1,r5
 tst r5,r5
 bt loop
 mov #1,r0
 cmp/eq r0,r5
 bf send
 mov.l init,r3
 mov.l start,r4
 mov.l r4,@r3
 bra done
 nop
send:
 mov.l queue,r3
 mov.l start,r4
 mov.l r4,@r3
 mov #0,r4
 mov.l r4,@(4,r3)
 mov.l r4,@(8,r3)
 mov.l r4,@(12,r3)
 mov.l r4,@(16,r3)
 mov.l r4,@(20,r3)
 mov.l r4,@(24,r3)
 mov.l r4,@(28,r3)
 pref @r3
 dt r5
 bf send
done:
 mov #0,r5
 bra loop
 mov.l r5,@r1
 .align 2
flag: .long 0x8c020004
counter: .long 0x8c020000
qacr: .long 0xff000038
vblank: .long 0xa05f80cc
init: .long 0xa05f8144
queue: .long 0xe0000000
start: .long 0x80000000
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('core', type=Path)
    p.add_argument('flycast_source', type=Path)
    p.add_argument('--sh4-prefix', default='sh4-linux-gnu-')
    p.add_argument('--cc', default='cc')
    p.add_argument('--link-flags', default='-lEGL -lGLESv2')
    args = p.parse_args()
    sources = args.flycast_source.resolve() / 'core/libretro-common/include'
    with tempfile.TemporaryDirectory(prefix='bird-flycast-size-') as name:
        directory = Path(name)
        gdi = disc.generate(directory, args.sh4_prefix)
        exe = directory / 'host-check'
        subprocess.run([args.cc, '-O2', '-DSTATE_SIZE', '-I', str(sources), str(HERE / 'flycast-state-load-host.c'),
                        '-ldl', *shlex.split(args.link_flags), '-o', str(exe)], check=True)
        run = [str(exe), str(args.core.resolve()), str(gdi)]
        ways = [], ['save'], ['first'], ['save'], ['first']
        raise SystemExit(max(abs(subprocess.run(run + way, cwd=directory, timeout=300).returncode) for way in ways))


if __name__ == '__main__':
    main()
