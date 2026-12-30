#!/usr/bin/env python3
"""Native quick-panel geometry on a private original synthetic fixture."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from overlay_raster import compare_shift

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
cc=shutil.which("clang")
if not cc or sys.platform!="linux":
    print("SKIP: quick panel display needs Linux and clang")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-quick-panel-audit-") as tmp:
    at=Path(tmp);card=at/"card"
    words=card/"storage/bird-data/Bird/languages";words.mkdir(parents=True)
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (card/"original-brightness").write_text("64\n")
    wifi=card/"sys/class/net/wlan0/operstate";wifi.parent.mkdir(parents=True);wifi.write_text("up\n")
    before={p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}
    for width,h in ((720,480),(640,480),(720,720)):
        flags=([f'-DBIRD_CONTRACT_HEADER="{HERE}/square-display-contract.h"']
               if h==720 else [] if width==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"',
                f'-DBIRD_THEME_HEADER="{ROOT}/devices/rg35xxsp/theme.generated.h"'])
        exe=at/f"{width}-{h}"
        subprocess.run([cc,"-std=gnu11","-O1","-w","-DBIRD_MENU_TEXT_AUDIT","-DKIT_TEXT_AUDIT",*flags,
                        "-I",ROOT/"apps/kit",HERE/"quick-panel-audit-host.c",HERE/"screen-text-audit.c","-o",exe],check=True)
        raw=at/f"{width}-{h}.raw"
        result=subprocess.run([exe,card,raw] if width==720 else [exe,card],capture_output=True,text=True,timeout=60)
        assert result.returncode==0,(width,result.stderr)
        seen=set()
        for line in result.stdout.splitlines():
            if not line.startswith("FIND "):
                print(width,line)
                continue
            _,lang,mode,row,box,screen,overlap,glyph,cut=line.split()
            key=tuple(map(int,(lang,mode,row)))
            assert key not in seen,(width,key)
            seen.add(key)
            # Long original track title overlaps the 100% badge in the
            # existing layout on both widths; all other findings are new.
            assert 0<=key[0]<10 and key[1]==2 and 0<=key[2]<7
            assert tuple(map(int,(box,screen,overlap,glyph,cut)))==(0,0,1,0,0),(width,line)
        print(f"Known quick title overlaps: {len(seen)} states; no increases")
        assert {p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}==before
    assert compare_shift(at/"720-480.raw",at/"720-720.raw")==200
    print("PASS 200 exact square quick panel boxes")
