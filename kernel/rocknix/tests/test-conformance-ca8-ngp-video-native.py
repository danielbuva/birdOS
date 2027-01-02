#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA8a native NGP/NGPC video: original logical oracle, RGB565 presentation."""
import argparse
import hashlib
from pathlib import Path
import os
import sys
import tempfile

D=Path(__file__).resolve().parent/'conformance'
sys.dont_write_bytecode=True
sys.path[:0]=[str(D/'ca8-ngp-video'),str(D/'gb-video')]
import build
import oracle
from adapter import capture

CASES=(('ngp-plane2',False,2),('ngpc-plane2',True,2),('ngpc-plane1',True,1))
def digest(data):return hashlib.sha256(data).hexdigest()

def rgb565_expand(rgb):
    # Independent presentation conversion of the oracle's RGB444-expanded
    # components: truncate to 5/6/5 bits, then expand rounds to RGB888.
    bits=(5,6,5)
    return bytes(((component>>(8-width))*255+((1<<width)-1)//2)//((1<<width)-1)
                 for width,component in zip(bits,rgb))

def expected_frame(color,plane):
    picture=oracle.picture(color,plane).split(b'\n',3)[3]
    if color:
        assert len(picture)==3*160*152
        return b''.join(rgb565_expand(picture[i:i+3]) for i in range(0,len(picture),3))
    assert len(picture)==160*152
    # Non-negative mono path uses inverted 3-bit shade in RGB444: the
    # four-bit channel is 15-2*shade. No fitting from observed pixels.
    return b''.join(rgb565_expand([17*(15-2*shade)]*3) for shade in picture)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--core',type=Path)
    p.add_argument('--core-sha256')
    a=p.parse_args()
    if bool(a.core)!=bool(a.core_sha256):p.error('supply core and exact SHA256')
    if not a.core:
        print('SKIP: approved exact native core absent')
        return 77
    core=a.core.resolve(strict=True)
    if digest(core.read_bytes())!=a.core_sha256.lower():p.error('core SHA mismatch')
    # Verify fixed channel quantization independently from observed replay.
    assert rgb565_expand((0,255,136))==bytes((0,255,140))
    logical_count=exact_rgb=0
    with tempfile.TemporaryDirectory(prefix='bird-ca8a-native-') as tmp:
        for name,color,plane in CASES:
            expected=expected_frame(color,plane)
            original=oracle.picture(color,plane).split(b'\n',3)[3]
            runs=[]
            for trial in range(2):
                d=Path(tmp)/f'{name}-{trial}'
                d.mkdir()
                path=d/('original.ngc' if color else 'original.ngp')
                path.write_bytes(build.cartridge(color,plane))
                previous=Path.cwd()
                try:
                    os.chdir(d)
                    frames=capture(core,path,180,{},geometry=(160,152),
                                   checkpoints={149,159,179},directories=d,expected_format=2)
                finally: os.chdir(previous)
                assert sorted(f.name for f in d.iterdir())==[path.name]
                assert len(frames)==3 and frames[0]==frames[1]==frames[2]
                for frame in frames:
                    assert frame==expected,(name,trial,next(i for i,(g,w) in enumerate(zip(frame,expected)) if g!=w))
                    logical_count+=160*152
                    if color:
                        exact_rgb+=sum(frame[i:i+3]==original[i:i+3] for i in range(0,len(frame),3))
                runs.append(frames)
            assert runs[0]==runs[1]
            print('HOST CORE',name,'6 exact RGB565 presentation frames',digest(runs[0][0]),flush=True)
    print('PASS',logical_count,'exact logical placements after fixed RGB565 conversion;',exact_rgb,'exact unconverted color-oracle RGB pixels (color cases only)')
    return 0

if __name__=='__main__':sys.exit(main())
