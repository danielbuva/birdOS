#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA8a: build original NGP/C video fixtures and compare optional digital captures."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import tempfile

BASE=Path(__file__).with_name('conformance')/'ca8-ngp-video'
sys.path.insert(0,str(BASE))
sys.dont_write_bytecode=True
import build
import oracle

CASES=(('ngp-plane2',False,2),('ngpc-plane2',True,2),('ngpc-plane1',True,1))
WAIT=bytes.fromhex('c1108021c9cc406ef7c1108021c9cc4066f7086f4e')
END=bytes.fromhex('086f4e68fb')


def decode(image):
    """Audit the original emitted direct stores; not a CPU emulator."""
    assert len(image)==512*1024
    assert struct.unpack_from('<I',image,28)[0]==0x200040
    pos=64
    mmio={}
    chunks=0
    count=0
    while image[pos:pos+len(END)]!=END:
        if image[pos:pos+len(WAIT)]==WAIT:
            assert not chunks or count==32
            chunks+=1
            count=0
            pos+=len(WAIT)
            continue
        assert image[pos]==0xf1
        addr,op=struct.unpack_from('<HB',image,pos+1)
        assert 0x8000<=addr<0xc000
        if op==0:
            mmio[addr]=image[pos+4]
            pos+=5
        elif op==2:
            assert not addr%2
            mmio[addr],mmio[addr+1]=image[pos+4:pos+6]
            pos+=6
        else:
            assert op in (0xb7,0xbf)
            mmio[addr]=(op==0xbf)*128
            pos+=4
        count+=1
        assert count<=32
    assert chunks>0 and all(v==255 for v in image[pos+len(END):])
    return mmio


def verify(image,color,front):
    mem=decode(image)
    assert image[35]==(16 if color else 0)
    assert tuple(mem[a] for a in (0x8002,0x8003,0x8004,0x8005))==(0,0,160,152)
    assert mem[0x8030]==128*(front==2)
    assert tuple(mem[a] for a in range(0x8032,0x8036))==(253,251,13,9)
    if not color:
        assert not any(0x8200<=a<0x8800 for a in mem)
    # Decode every original 2bpp pattern row from the actual store bytes;
    # independent tables/geometry, no call to build.tile_pixels.
    rows=[('00000000',)*8,
          ('12312312','31231231','23123123','12312312','31231231','23123123','12312312','31231231'),
          tuple('0000'+str(2+i%2)*4 for i in range(8)),
          ('10333300','01333300','00133300','00313300','00331300','00333100','00333310','00333301')]
    for i,pattern in enumerate(rows):
        for y,line in enumerate(pattern):
            p=0xb000+i*16+y*2
            val=mem[p] | mem[p+1]<<8
            assert ''.join(str((val>>s)&3) for s in range(14,-1,-2))==line,(i,y,line)
    for ty in range(32):
        for tx in range(32):
            address=2*(ty*32+tx)
            a,b=0x9000+address,0x9800+address
            assert mem[a]==1 and mem[a+1]==1+128*(tx%2)+64*(ty%2)
            assert mem[b]==(2 if (tx+ty)%3==0 else 0) and mem[b+1]==1
    assert tuple(mem[a] for a in range(0x8800,0x880c))==(3,0x99,45,47,3,0x51,80,84,3,9,120,110)
    assert not any(mem[a] for a in range(0x880c,0x8900))


def make(folder):
    result={}
    for name,c,f in CASES:
        rom=build.cartridge(c,f)
        verify(rom,c,f)
        expected=oracle.picture(c,f)
        for suffix,data in ((('.ngc' if c else '.ngp'),rom),(('.ppm' if c else '.pgm'),expected)):
            (folder/(name+suffix)).write_bytes(data)
            result[name+suffix]=hashlib.sha256(data).hexdigest()
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--build-only',action='store_true',help='only validate deterministic artifacts, no emulator claim')
    p.add_argument('--out',type=Path,help='new/empty output directory')
    p.add_argument('--captures',type=Path,help='optional native digital PPM/PGM captures (matching names)')
    args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='bird-ca8-a-') as a,tempfile.TemporaryDirectory(prefix='bird-ca8-b-') as b:
        pa,pb=Path(a),Path(b)
        actual=make(pa)
        assert actual==make(pb)
        for filename,digest in actual.items():
            assert (pa/filename).read_bytes()==(pb/filename).read_bytes()
            print(filename,digest)
        if args.out:
            args.out.mkdir(parents=True,exist_ok=True)
            if any(args.out.iterdir()):
                p.error('output directory must be empty')
            for filename in actual:
                (args.out/filename).write_bytes((pa/filename).read_bytes())
        if args.captures:
            for filename in actual:
                if filename.endswith(('.pgm','.ppm')):
                    assert (args.captures/filename).read_bytes()==(pa/filename).read_bytes(),filename
            print('External digital capture comparison passed (provenance supplied by caller).')
            return 0
    print('HOST: 3 builds and independent expected pictures, 72,960 logical pixels; no CPU/core execution')
    if args.build_only:
        return 0
    print('SKIP: approved pinned emulator capture unavailable')
    return 77


if __name__=='__main__':
    sys.exit(main())
