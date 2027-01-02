#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA9a native WonderSwan scenes, original oracle and fixed RGB565 presentation."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent/'conformance'
sys.path[:0]=[str(D/'ca9-wonderswan-video'),str(D/'gb-video')]
from build import MODES,build
from oracle import WIDTH,HEIGHT,raster
from adapter import capture

def digest(data):return hashlib.sha256(data).hexdigest()

def rgb565_picture(original):
    # Independent fixed encoding of the RGB444-expanded reference: discard
    # low component bits, then round-expand 5/6/5 to RGB888 as the callback
    # adapter's output contract specifies. No observed-palette fitting.
    widths=(5,6,5)
    out=bytearray()
    for i,component in enumerate(original):
        width=widths[i%3]
        maximum=(1<<width)-1
        out.append(((component>>(8-width))*255+maximum//2)//maximum)
    return bytes(out)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--core',type=Path)
    p.add_argument('--core-sha256')
    a=p.parse_args()
    if bool(a.core)!=bool(a.core_sha256):p.error('supply core and SHA together')
    if not a.core:
        print('SKIP approved SHA-pinned native core absent')
        return 77
    core=a.core.resolve(strict=True)
    if digest(core.read_bytes())!=a.core_sha256.lower():p.error('core SHA mismatch')
    assembler,objcopy=shutil.which('as'),shutil.which('objcopy')
    if not assembler or not objcopy:
        print('SKIP pinned GNU Binutils unavailable')
        return 77
    for tool in (assembler,objcopy):
        version=subprocess.check_output([tool,'--version'],text=True).splitlines()[0]
        if not version.endswith(' 2.44'):
            print('SKIP pinned GNU Binutils 2.44 required')
            return 77
        print(version,'SHA',digest(Path(tool).read_bytes()))
    assert rgb565_picture(bytes((85,170,204)))==bytes((82,170,206))
    previous={}
    total=exact=0
    with tempfile.TemporaryDirectory(prefix='bird-ca9a-native-') as t:
        for name,mode in MODES.items():
            original=raster(mode)
            assert len(original)==WIDTH*HEIGHT*3
            expected=rgb565_picture(original)
            frames_previous=None
            rom_previous=None
            for trial in range(2):
                d=Path(t)/f'{name}-{trial}'
                d.mkdir()
                rom=build(mode,d/'build',assembler,objcopy)
                if rom_previous is not None:assert rom==rom_previous
                rom_previous=rom
                run=d/'run';run.mkdir()
                path=run/('original.wsc' if mode else 'original.ws')
                path.write_bytes(rom)
                prev=Path.cwd()
                try:
                    os.chdir(run)
                    frames=capture(core,path,32,{},geometry=(WIDTH,HEIGHT),checkpoints={19,25,31},
                                   directories=run,expected_format=2)
                finally:os.chdir(prev)
                assert sorted(f.name for f in run.iterdir())==[path.name]
                assert len(frames)==3 and frames[0]==frames[1]==frames[2]
                for frame in frames:
                    assert frame==expected,(name,trial,next(i for i,(g,w) in enumerate(zip(frame,expected)) if g!=w))
                    total+=WIDTH*HEIGHT
                    exact+=sum(frame[i:i+3]==original[i:i+3] for i in range(0,len(frame),3))
                if frames_previous is not None:assert frames==frames_previous
                frames_previous=frames
            previous[mode]=frames_previous
            print('HOST CORE',name,'ROM',digest(rom_previous),'6 exact presentation frames SHA',digest(frames_previous[0]),flush=True)
        assert previous[0xc0]==previous[0xe0], '4bpp planar and packed native frame differences'
    print('PASS',total,'exact logical-color placements with fixed RGB565 conversion;',exact,'exact unconverted RGB oracle pixels')
    return 0
if __name__=='__main__':sys.exit(main())
