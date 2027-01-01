#!/usr/bin/env python3
"""In-game menu and switcher, native display-only audit with original card art."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from overlay_raster import compare_shift

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
HERE=Path(__file__).resolve().parent
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: in-game display needs Linux and a compiler")
    sys.exit(77)
probe=subprocess.run([cc,"-E","-x","c","-"],input="#include <drm/drm.h>\n",
                     capture_output=True,text=True)
if probe.returncode:
    print("SKIP: switcher display needs DRM declaration headers")
    sys.exit(77)
# The existing 440px menu truncates a long mode label. Russian also shortens
# two ordinary action labels. Wide glyphs cross the old row box in 14 states.
# Both width contracts show the exact same findings; improvements may pass.
def ceiling(lang,part,state):
    box=cut=0
    if part=="row":
        if state==15 or (lang=="ru" and state in (9,10)):
            cut=1
        if lang in ("zh","ja","ko") and state in (*range(7),*range(8,15)):
            box=2 if state in (3,11) else 1
    return (box,0,0,0,cut)
with tempfile.TemporaryDirectory(prefix="bird-game-menu-audit-") as tmp:
    at=Path(tmp); words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    (at/"battery").write_text("100\n");(at/"left").write_text("125\n")
    total=0
    # Two 640-wide screens, two button legends. Check both contracts.
    for width,h,board in ((720,480,"default"),(640,480,"rg35xxsp"),
                          (640,480,"rg35xxh"),(720,720,"square")):
        flags=["-DEXPECT_MENU_M="+str(int(board=="rg35xxsp"))]
        if board!="default":
            header=(HERE/"square-display-contract.h" if board=="square" else
                    ROOT/"devices"/board/"bird-device-contract.h")
            flags.append(f'-DBIRD_CONTRACT_HEADER="{header}"')
        exe=at/board
        subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                        *flags,"-I",KIT,"-I",ROOT/"tools/system","-I",ROOT/"tools/phone",
                        HERE/"game-menu-audit-host.c",HERE/"screen-text-audit.c",KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm","-o",exe],check=True)
        for lang in ("en","es","pt","fr","de","it","ru","zh","ja","ko"):
            raw=at/f"{board}-{lang}.raw"
            args=[exe,raw] if width==720 else [exe]
            result=subprocess.run(args,env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style"),
                "MENU_BATTERY":str(at/"battery"),"MENU_LEFT":str(at/"left")},
                capture_output=True,text=True,timeout=30)
            assert result.returncode==0,(width,lang,result.stderr)
            seen={}
            for line in result.stdout.splitlines():
                if not line.startswith("FIND "):
                    print(board,lang,line)
                    continue
                _,part,state,*counts=line.split()
                key=(part,int(state))
                assert key not in seen,(width,lang,key)
                numbers=tuple(map(int,counts))
                seen[key]=numbers
                assert all(a<=b for a,b in zip(numbers,ceiling(lang,*key))), (width,lang,line)
            print(f"Known findings: {len(seen)} states; no increases")
            if h==720:total+=compare_shift(at/f"default-{lang}.raw",raw)
    assert total==220,total
    print(f"PASS {total} exact square game menu and switcher boxes")
