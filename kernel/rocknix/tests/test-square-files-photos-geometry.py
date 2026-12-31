#!/usr/bin/env python3
"""K2 actual Files/Photos with original metadata and flat pixel swatches."""
from array import array
from collections import Counter
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
KIT=ROOT/"apps/kit"
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: square Files/Photos needs Linux and a compiler")
    sys.exit(77)

# Original 480px fixture hashes, captured before K2 from the actual K1 source.
BEFORE={
"files": {'en': 'bb06b2b42037cc33ed60ce97d7731f5a95ea80b016e1af55df65cb716c626493', 'de': 'f6e57a08fb7e3812369883ccef4334e5f0062303526598f7e507df204f5286ad', 'es': '986f4edf098a10ede1b80b5415197eb78e183ee99e6bc5ab584555a62ebd5c7a', 'fr': '7ba4884c2acdb3f193be74038bc900363f1008be98aa2bdfc6c535283a258703', 'it': '417bef30c3be3e405ad2d72b4baf8bf9c60600ae594c4f5573d6b797aa5ecee8', 'ja': '645a962140a5735e34811d48b54ae075d9a0c4c24cfc756b277e0afe8920aecd', 'ko': '6b2764e2576c2d55239539c5b3d4d7fe378fb6e7928b80681ee7b41eb970467e', 'pt': '2b6457c438f4949df35a8343406fe1eba4bb7e75a1df568a7f2c472ff24d7d06', 'ru': '8110ae577304b2c1d082228c293cf5ed300dd0bc1b47f7f00204575775ebd3d6', 'zh': 'affad03b5a1e5527fdf7c9e0b2279865d18865614a9dc3c0893607757a53555e'},
"photos": {'en': '60f95285f7b2c367737cf2a9a6aedf50d93191145ce606356470d326f1c3c8d6', 'de': 'fb49ae96c1ff6c8325859b04787f559217eb98c2ef15ef1030abc0d648fe8dec', 'es': '54af241d6aca5cc2701b9b12ff7bbc7612b37b916847c2f66296d421e220b45c', 'fr': '4c79be14498dcd5b633c6f18f54777c4fe17e0ac6af746aaf686253e2926b4e5', 'it': 'edd0fcac80cfb0f7cb0c206611778aca83758614b4876be805486c08f6a8e456', 'ja': '2c8dd1d20f11162edb37216d9aff1108efea7a50ce600ebac837996b1e9f9d56', 'ko': 'a81b1619d9c96552a0dcb63fe996ec7e0a8b042bfceb8b2dc684d9e31194ebc8', 'pt': '4011df4c203d4f1fd51984554bb08236dfa3267de166d7ba6c55216049aa8adc', 'ru': 'e8546ac66680fccd25e4bcc6971e0db84cd03e7d548dbc368b07a60425f83da2', 'zh': 'e90e4e1274d304e4da82dcc52b6adbc87289a1a3d2529939a6800d3618dab8d1'},
}

with tempfile.TemporaryDirectory(prefix="bird-square-files-photos-") as tmp:
    at=Path(tmp); words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    executables={}
    for h in (480,720):
        flags=[] if h==480 else [f'-DBIRD_CONTRACT_HEADER="{HERE}/square-display-contract.h"']
        for name in ("files","photos"):
            exe=at/f"{name}-{h}"
            subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                *flags,"-I",KIT,"-I",ROOT/"tools/phone",HERE/f"square-{name}-prototype-host.c",
                KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm","-o",exe],check=True)
            executables[name,h]=exe
    for lang in BEFORE["files"]:
        captures={}
        for (name,h),exe in executables.items():
            raw=at/"frame.raw"
            result=subprocess.run([exe,raw],env={**os.environ,"LC_ALL":"C","LANG":"C","TZ":"UTC","KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                capture_output=True,text=True,check=True,timeout=20)
            data=raw.read_bytes()
            if h==480:
                assert hashlib.sha256(data).hexdigest()==BEFORE[name][lang],(name,lang)
            a=array("I");a.frombytes(data)
            assert len(a)==720*h*(1 if name=="files" else 3)
            captures[name,h]=(a,result.stdout)
        for name in ("files","photos"):
            base,desc=captures[name,480]
            tall,tall_desc=captures[name,720]
            start,end=(80,388) if name=="files" else (74,422)
            for y in range(start,end):
                assert base[y*720+50:y*720+670]==tall[y*720+50:y*720+670],(name,lang,y)
            assert base[435*720:465*720]==tall[675*720:705*720],(name,lang,"footer")
            if name=="files":
                assert "rows=7" in desc and "rows=12" in tall_desc
                assert len(set(tall[480*720:608*720]))>1
            else:
                assert "cells=12" in desc and "cells=20" in tall_desc
                older=Counter(base[:720*480]);newer=Counter(tall[:720*720])
                for i in range(24):
                    color=0x223344+i*0x040300
                    assert older[color]==(4800 if i<12 else 0),(lang,i,"default")
                    assert newer[color]==(4800 if i<20 else 0),(lang,i,"square")
                assert "fit=40,0,640,480" in desc and "fit=0,90,720,540" in tall_desc
                assert base[720*480:2*720*480].count(0x223344)==640*480
                assert tall[720*720:2*720*720].count(0x223344)==720*540
print("PASS 40 exact default frames; square Files 7→12 rows, Photos 12→20 cells and 20 exact-aspect viewer comparisons")
