#!/usr/bin/env python3
"""K1: actual kit/plain-menu source at two compile-time canvas sizes."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
KIT=ROOT/"apps/kit"
CC=shutil.which("clang")
if sys.platform!="linux" or not CC:
    print("SKIP: square layout host fixture requires Linux and Clang")
    sys.exit(77)

# Exact native frame hashes from the current canonical layout before the
# height-relative expressions. These are original fixtures, not card art.
BEFORE={
    "kit":"b870abb020435afaa720205417622dfd123a4f612c1ef2db3bda616ea111815c",
    "menu":"8489fa40a0c66723d3d7cd9de910a79d285ff3442871cf7e7ab78fa6a6ae81c1",
}

with tempfile.TemporaryDirectory(prefix="bird-square-layout-") as tmp:
    at=Path(tmp)
    card=at/"card"; state=card/"storage/bird-data/Bird/state"
    state.mkdir(parents=True)
    (state/"power-mode").write_text("performance\n")
    (state/"game-language").write_text("off\n")
    before={p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}
    samples={}
    for h,contract in ((480,ROOT/"launcher/bird-device-contract.h"),(720,HERE/"square-display-contract.h")):
        flags=[f'-DBIRD_CONTRACT_HEADER="{contract}"']
        for name in ("kit","menu"):
            exe=at/f"{name}-{h}"
            raw=exe.with_suffix(".raw")
            if name=="kit":
                args=["-I",KIT,HERE/"square-kit-prototype-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"]
                run=[exe,raw]
            else:
                args=["-w","-I",ROOT/"launcher",HERE/"square-menu-prototype-host.c"]
                run=[exe,card,raw]
            subprocess.run([CC,"-std=gnu11","-O2",*flags,*args,"-o",exe],check=True)
            result=subprocess.run(run,check=True,capture_output=True,text=True,timeout=30)
            data=raw.read_bytes()
            assert len(data)==720*h*4*(1 if name=="kit" else 5)
            samples[name,h]=(data,result.stdout)
            if h==480:
                assert hashlib.sha256(data).hexdigest()==BEFORE[name],name
            print(name,h,result.stdout.strip().replace("\n","; "))
    for name in ("kit","menu"):
        base,_=samples[name,480]
        tall,_=samples[name,720]
        first,last=(80,388) if name=="kit" else (104,392)
        frames=1 if name=="kit" else 5
        for f in range(frames):
            def crop(buf,h,y0,y1,x0,x1):
                return b"".join(buf[((f*h+y)*720+x0)*4:((f*h+y)*720+x1)*4] for y in range(y0,y1))
            assert crop(base,480,first,last,50,670)==crop(tall,720,first,last,50,670),(name,f)
        f=0 if name=="kit" else 4
        extra=crop(tall,720,480,608,50,670)
        assert len(set(extra[i:i+4] for i in range(0,len(extra),4)))>1
        y0,y1=(435,465) if name=="kit" else (452,478)
        for f in range(frames):
            assert crop(base,480,y0,y1,0,720)==crop(tall,720,y0+240,y1+240,0,720),(name,f,"footer")
    assert "rows=7" in samples["kit",480][1]
    assert "rows=12" in samples["kit",720][1]
    assert "rows=9" in samples["menu",480][1]
    assert "rows=16" in samples["menu",720][1]
    assert "page=4 count=24 rows=16" in samples["menu",720][1]
    assert {p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}==before
print("PASS six default native frames exact; taller whole rows and footer pixels preserved")
