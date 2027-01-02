#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare ordinary actual Calendar month painters; no active clock/device or saved state."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
LANGS = ('en', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'pt', 'ru', 'zh')
FRAMES = 48


def exact_read(fp, size):
    chunks = bytearray()
    while len(chunks) < size:
        block = fp.read(size - len(chunks))
        if not block:
            raise AssertionError('truncated panel')
        chunks.extend(block)
    return chunks


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--before', type=Path, required=True)
    ap.add_argument('--after', type=Path, default=ROOT/'apps/clock/clock.c')
    ap.add_argument('--repo', type=Path, default=ROOT)
    args = ap.parse_args()
    repo = args.repo.resolve()
    kit, clock = repo/'apps/kit', repo/'apps/clock'
    cc = shutil.which('gcc') or shutil.which('clang')
    if not cc:
        print('SKIP: native C compiler unavailable')
        return 77
    with tempfile.TemporaryDirectory(prefix='bird-calendar-compare-') as tmp:
        work = Path(tmp)
        words = work/'words'
        subprocess.run(['python3', '-B', repo/'generate-launcher-menu.py', '--languages', words], check=True)
        (work/'layout').write_text('normal\n')
        (work/'style').write_text('colour\n')
        env = dict(os.environ, KIT_WORDS=str(words), KIT_LAYOUT=str(work/'layout'), KIT_LAYOUT_STYLE=str(work/'style'))
        count = pixels = saved = 0
        for w, h in ((720, 480), (640, 480), (720, 720)):
            flags = [] if (w,h)==(720,480) else [f'-DBIRD_CONTRACT_HEADER="{repo/("devices/rg35xxsp/bird-device-contract.h" if w==640 else "kernel/rocknix/tests/square-display-contract.h")}"']
            pair = []
            for label, source in [('before', args.before), ('after', args.after)]:
                exe = work/f'{w}-{h}-{label}'
                subprocess.run([cc,'-std=gnu11','-Os','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-Wl,--wrap=snprintf',*flags,f'-DCLOCK_SOURCE="{source.resolve(strict=True)}"','-I',kit,'-I',clock,HERE/'compare-host.c',kit/'bird-kit.c',kit/'qrcodegen.c','-lm','-o',exe],check=True)
                pair.append(exe)
            for lang in LANGS:
                procs = [subprocess.Popen([exe], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**env,'KIT_LANGUAGE':lang}) for exe in pair]
                try:
                    for frame in range(FRAMES):
                        a,b = [exact_read(proc.stdout,w*h*4) for proc in procs]
                        assert a==b, (w,h,lang,frame,'pixels')
                        count += 1
                        pixels += w*h
                    records = []
                    for proc in procs:
                        assert not proc.stdout.read(1)
                        log = proc.stderr.read().decode().splitlines()
                        assert proc.wait() == 0
                        records.append([tuple(map(int,line.split())) for line in log])
                    assert all(len(r)==FRAMES for r in records)
                    for (at,ad),(bt,bd) in zip(*records):
                        assert 28 <= ad <= 31 and bd==0 and at-bt==ad, (w,h,lang,at,ad,bt,bd)
                        saved += ad
                finally:
                    for proc in procs:
                        if proc.poll() is None:
                            proc.kill()
                            proc.wait()
            print(f'{w}x{h}: {len(LANGS)*FRAMES} exact frames', flush=True)
        print(f'{count} exact paired frames, {pixels} compared pixels, {saved} fewer snprintf calls, one for every calendar cell')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
