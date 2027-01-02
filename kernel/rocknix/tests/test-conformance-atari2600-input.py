#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA10e original Atari 2600 joystick pin-level held/change/release witness."""
import argparse,hashlib,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent/'conformance/atari2600-input'
sys.path.insert(0,str(HERE))
# Load oracle before sibling video emitter inserts its own import directory.
from oracle import STATES,ORDER,expected
from cartridge import build
from capture import capture,compare


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fixture-only',action='store_true');ap.add_argument('--stella',type=Path);ns=ap.parse_args()
    a,b=build(),build();assert a==b and len(a)==4096 and a[-4:]==b'\x00\xf0\x00\xf0'
    assert a.count(b'\xad\x80\x02\x85\x86')==1  # single RIOT sample; known documented addresses
    assert a.count(b'\xa5\x0c\x85\x87')==1  # single TIA fire sample
    assert set().union(*map(set,STATES))==set(ORDER)
    for keys in STATES:
        raster=expected(keys);assert len(raster)==30720
        assert raster.count(1)==5120*len(keys) and raster.count(2)==5120*(5-len(keys)) and raster.count(3)==5120
    with tempfile.TemporaryDirectory(prefix='bird-atari2600-input-') as tmp:
        work=Path(tmp);dirs=[work/'first',work/'second'];roms=[]
        for d,rom in zip(dirs,(a,b)):
            d.mkdir();p=d/'input.a26';p.write_bytes(rom);roms.append(p)
        assert roms[0].read_bytes()==roms[1].read_bytes()
        print('HOST: two identical original 4KiB builds',hashlib.sha256(a).hexdigest(),';',len(STATES),'independent state pictures')
        if ns.fixture_only:return 0
        if not ns.stella:print('SKIP: explicitly supplied pinned native Stella executable needed');return 77
        try:import PIL.Image
        except ImportError:print('SKIP: Pillow needed for native snapshots');return 77
        palette={};prior=None;count=0
        for trial,rom in enumerate(roms):
            images=capture(ns.stella.resolve(strict=True),rom,work/f'native-{trial}',STATES)
            assert len(images)==len(STATES)
            observed=[]
            for keys,image in zip(STATES,images):
                ref=expected(keys);observed.append(compare(image,ref,palette));count+=len(ref)
            if prior is not None:assert observed==prior,'repeat capture difference'
            prior=observed
            print('trial',trial,'observations',len(STATES),'combined raw RGB',hashlib.sha256(b''.join(observed)).hexdigest())
        assert len(palette)==4
        print('PASS native Stella:',count,'logical pixel placements,',2*len(STATES),'held/changed/released observations;',palette)
    return 0
if __name__=='__main__':raise SystemExit(main())
