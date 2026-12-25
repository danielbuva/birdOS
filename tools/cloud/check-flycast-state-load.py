#!/usr/bin/env python3
"""Replay two original Flycast diagnostic states on a disposable host GDI.

Requires an independently built core, its libretro headers, SH4 binutils,
EGL/GLES2 development headers and a software EGL implementation. No existing
BIOS, ROM, card, device or network access; all generated content is temporary.
"""
import argparse
import os
import re
from pathlib import Path
import shlex
import struct
import subprocess
import tempfile

BOOT = '''.text
.global _start
_start:
 mov.l entry,r0
 jmp @r0
 nop
 .align 2
entry: .long 0x8c010000
'''
PAYLOAD = '''.text
.global _start
_start:
 mov.l flag,r1
 mov.l counter,r2
 mov.l routine,r3
 mov #0,r0
 mov #1,r6
loop:
 mov.l @r1,r5
 cmp/eq r6,r5
 bf normal
 mov.w replacement,r4
 mov.w r4,@r3
 mov #2,r5
 mov.l r5,@r1
normal:
 jsr @r3
 nop
 mov.l r0,@r2
 bra loop
 nop
 .align 2
flag: .long 0x8c020004
counter: .long 0x8c020000
routine: .long 0x8c011000
replacement: add #2,r0
 .balign 4096
add_value:
 add #1,r0
 rts
 nop
'''


def both16(n):
    return struct.pack('<H', n) + struct.pack('>H', n)


def both32(n):
    return struct.pack('<I', n) + struct.pack('>I', n)


def rec(name, lba, length, flags):
    n = 33 + len(name) + (len(name) % 2 == 0)
    r = bytearray(n)
    r[0] = n
    r[2:10] = both32(lba)
    r[10:18] = both32(length)
    r[18:25] = bytes([126, 12, 23, 0, 0, 0, 0])
    r[25] = flags
    r[28:32] = both16(1)
    r[32] = len(name)
    r[33:33+len(name)] = name
    return r


def generate(directory, prefix):
    for name, code in (('boot', BOOT), ('payload', PAYLOAD)):
        (directory / (name + '.S')).write_text(code)
        subprocess.run([prefix + 'as', '--little', '-o', name + '.o', name + '.S'], cwd=directory, check=True)
        subprocess.run([prefix + 'objcopy', '-O', 'binary', '-j', '.text', name + '.o', name + '.bin'], cwd=directory, check=True)
    boot = (directory / 'boot.bin').read_bytes()
    payload = (directory / 'payload.bin').read_bytes()
    sector, base = 2048, 45000
    assert len(boot) <= 2048 and len(payload) <= 11 * sector
    image = bytearray(32 * sector)
    meta = bytearray(b' ' * 256)
    # Standard hardware identifier and original metadata, not copied BIOS code.
    for off, value in ((0, b'SEGA SEGAKATANA'), (16, b'BIRD LAB'), (32, b'00000'),
                       (37, b'GD-ROM'), (43, b'1/1'), (48, b'JUE'), (60, b'0100'),
                       (64, b'BIRDTEST01'), (74, b'V1.000'), (80, b'20261223'),
                       (96, b'BIRDTEST.BIN'), (112, b'BIRD LAB'), (128, b'ORIGINAL DIAGNOSTIC')):
        meta[off:off+len(value)] = value
    image[:256] = meta
    image[0x300:0x300+len(boot)] = boot
    # A tiny valid ISO9660 volume at the normal high-density GDI session.
    root, file = base + 20, base + 21
    pvd = memoryview(image)[16*sector:17*sector]
    pvd[0:7] = b'\x01CD001\x01'
    pvd[8:72] = b' ' * 64
    pvd[40:48] = b'BIRDTEST'
    pvd[80:88] = both32(base + 32)
    pvd[120:124] = both16(1)
    pvd[124:128] = both16(1)
    pvd[128:132] = both16(sector)
    pvd[132:140] = both32(10)
    pvd[140:144] = struct.pack('<I', base + 18)
    pvd[148:152] = struct.pack('>I', base + 19)
    pvd[156:190] = rec(b'\0', root, sector, 2)
    pvd[881] = 1
    image[17*sector:17*sector+7] = b'\xffCD001\x01'
    for index, fmt in ((18, '<'), (19, '>')):
        image[index*sector:index*sector+10] = struct.pack(fmt+'BBIHBB', 1, 0, root, 1, 0, 0)
    entries = (rec(b'\0', root, sector, 2) + rec(b'\1', root, sector, 2)
               + rec(b'BIRDTEST.BIN;1', file, len(payload), 0))
    image[20*sector:20*sector+len(entries)] = entries
    image[21*sector:21*sector+len(payload)] = payload
    (directory / 'track01.bin').write_bytes(bytes(sector*450))
    (directory / 'track02.raw').write_bytes(bytes(2352*150))
    (directory / 'track03.iso').write_bytes(image)
    gdi = directory / 'birdtest.gdi'
    gdi.write_text('3\n1 0 4 2048 track01.bin 0\n2 450 0 2352 track02.raw 0\n3 45000 4 2048 track03.iso 0\n')
    return gdi


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('core', type=Path)
    p.add_argument('flycast_source', type=Path)
    p.add_argument('--control', type=Path, help='optional independently linked macro-off core')
    p.add_argument('--sh4-prefix', default='sh4-linux-gnu-')
    p.add_argument('--cc', default='cc')
    p.add_argument('--egl-include', type=Path)
    p.add_argument('--link-flags', default='-lEGL -lGLESv2')
    args = p.parse_args()
    sources = args.flycast_source.resolve() / 'core/libretro-common/include'
    harness = Path(__file__).resolve().with_name('flycast-state-load-host.c')
    with tempfile.TemporaryDirectory(prefix='bird-flycast-state-') as name:
        directory = Path(name)
        gdi = generate(directory, args.sh4_prefix)
        exe = directory / 'host-check'
        include = ['-I', str(args.egl_include.resolve())] if args.egl_include else []
        subprocess.run([args.cc, '-O2', '-I', str(sources), *include, str(harness), '-ldl',
                        *shlex.split(args.link_flags), '-o', str(exe)], check=True)
        results = []
        for label, core in [('probe', args.core), ('control', args.control)]:
            if core is None:
                continue
            cwd = directory / label
            cwd.mkdir()
            env = dict(os.environ, EGL_PLATFORM='surfaceless', LIBGL_ALWAYS_SOFTWARE='1',
                       MESA_SHADER_CACHE_DISABLE='true')
            result = subprocess.run([str(exe), str(core.resolve()), str(gdi)], cwd=cwd, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
            print(label, result.stdout, sep='\n')
            if result.returncode == 77:
                raise SystemExit('software EGL unavailable; no replay')
            result.check_returncode()
            # Compare the actual original content progress and audio callback
            # bytes/counts; host timing fields are deliberately excluded.
            values = [line.split(' host_first_us=')[0] for line in result.stdout.splitlines()
                      if line.startswith(('original mark=', 'restored A/resumed mark=',
                                          'restored B/resumed mark=', 'warm no-load mark='))]
            assert len(values) == 4, 'missing recorded phase'
            profiles = re.findall(r'bird-state-load result=1 blocks=(\d+) protected_ranges=(\d+) copied_bytes=(\d+) identical_pages=(\d+) identical_backed_ranges=(\d+)', result.stdout)
            if label == 'probe':
                assert len(profiles) == 2, 'diagnostic core did not report both successful restores'
                first, second = [tuple(map(int, row)) for row in profiles]
                assert first[1] > 0 and first[1] == first[4], 'unchanged captured ranges lost'
                assert second[1] > second[4] and second[2] // 4096 > second[3], 'changed code page wrongly counted as identical'
                assert result.stdout.count('bird-state-load followup_calls=120') == 2
            else:
                assert not profiles, 'control must have profiling disabled'
            results.append(values)
        if len(results) == 2:
            assert results[0] == results[1], 'probe and control diverged'
            print('Flycast original state progress and audio callback output equal')


if __name__ == '__main__':
    main()
