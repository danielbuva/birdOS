#!/usr/bin/env python3
"""K1 host-only: compare fixed baseline and test-only taller geometry.

No project contract or production source is edited. A synthetic 720x720
header changes only framebuffer geometry; the other device facts aren't
used by these draw-only host fixtures. Not a CubeXX image or device test.
"""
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
    print("SKIP: square layout prototype needs Linux and Clang")
    sys.exit(77)


def replace_once(text, old, new):
    assert text.count(old)==1,old
    return text.replace(old,new,1)


with tempfile.TemporaryDirectory(prefix="bird-square-layout-") as tmp:
    at=Path(tmp)
    card=at/"card"; state=card/"storage/bird-data/Bird/state"
    state.mkdir(parents=True)
    (state/"power-mode").write_text("performance\n")
    (state/"game-language").write_text("off\n")
    before={p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}
    normal=ROOT/"launcher/bird-device-contract.h"
    square=at/"square.h"
    square.write_text(replace_once(replace_once(normal.read_text(),
        "#define BIRD_DEVICE_FB_HEIGHT 480U","#define BIRD_DEVICE_FB_HEIGHT 720U"),
        "#define BIRD_DEVICE_FB_MAPPING_BYTES 1382400U","#define BIRD_DEVICE_FB_MAPPING_BYTES 2073600U"))
    kit=(KIT/"bird-kit.c").read_text()
    kit_proto=kit
    for old,new in (
        ("(396 - l->y)", "(KIT_H - 84 - l->y)"),
        ("one_line(404, KIT_QUIET, text);", "one_line(KIT_H - 76, KIT_QUIET, text);"),
        ("hint_line(440, text);", "hint_line(KIT_H - 40, text);"),
    ):
        kit_proto=replace_once(kit_proto,old,new)
    launcher=(ROOT/"launcher/bird-launcher.c").read_text()
    menu_proto=launcher
    # Keep 32px rows and default margins; use only whole extra rows.
    for old,new in (
        ("#define MENU_CONTENT_H 288", "#define MENU_CONTENT_H (288 + ((RG34XX_FB_HEIGHT - 480) / 32) * 32)"),
        ("#define MENU_FOOTER_Y 404", "#define MENU_FOOTER_Y (RG34XX_FB_HEIGHT - 76)"),
        ("#define MENU_STATUS_Y 407", "#define MENU_STATUS_Y (RG34XX_FB_HEIGHT - 73)"),
        ("#define MENU_NOTE2_Y 429", "#define MENU_NOTE2_Y (RG34XX_FB_HEIGHT - 51)"),
        ("#define MENU_HELP_Y 453", "#define MENU_HELP_Y (RG34XX_FB_HEIGHT - 27)"),
    ):
        menu_proto=replace_once(menu_proto,old,new)
    (at/"film-square.c").write_text(replace_once((ROOT/"tools/look/film.c").read_text(),
        '#include "../../launcher/bird-launcher.c"','#include "launcher-square.c"'))
    samples={}
    for h,contract in ((480,normal),(720,square)):
        for variant in ("baseline","proposal"):
            for name,source in (("kit",kit if variant=="baseline" else kit_proto),
                                ("menu",launcher if variant=="baseline" else menu_proto)):
                path=at/f"{name}-{h}-{variant}"
                exe=path.with_suffix(".exe"); raw=path.with_suffix(".raw")
                flags=[f'-DBIRD_CONTRACT_HEADER="{contract}"']
                if name=="kit":
                    copy=at/"kit-square.c";copy.write_text(source)
                    args=["-I",KIT,HERE/"square-kit-prototype-host.c",copy,KIT/"qrcodegen.c","-lm"]
                    run=[exe,raw]
                else:
                    (at/"launcher-square.c").write_text(source)
                    args=["-w","-I",at,"-I",ROOT/"launcher",HERE/"square-menu-prototype-host.c"]
                    run=[exe,card,raw]
                subprocess.run([CC,"-std=gnu11","-O2",*flags,*args,"-o",exe],check=True)
                result=subprocess.run(run,check=True,capture_output=True,text=True,timeout=30)
                data=raw.read_bytes()
                assert len(data)==720*h*4*(1 if name=="kit" else 5)
                samples[name,h,variant]=(data,result.stdout)
                print(name,h,variant,result.stdout.strip().replace("\n","; "))
    for name in ("kit","menu"):
        base, info=samples[name,480,"baseline"]
        assert (base,info)==samples[name,480,"proposal"],name
        old, _=samples[name,720,"baseline"]
        new, _=samples[name,720,"proposal"]
        # The already visible list rows keep the exact same characters and
        # cell scale, except the kit's scrollbar outside this crop.
        first,last=(80,388) if name=="kit" else (104,392)
        frames=1 if name=="kit" else 5
        for f in range(frames):
            def crop(buf,h,y0,y1,x0,x1):
                return b"".join(buf[((f*h+y)*720+x0)*4:((f*h+y)*720+x1)*4] for y in range(y0,y1))
            assert crop(base,480,first,last,50,670)==crop(new,720,first,last,50,670),(name,f)
            assert crop(old,720,first,last,50,670)==crop(new,720,first,last,50,670),(name,f)
        # The newly visible area of the 24-row list is genuinely populated;
        # both the baseline and proposal have the same backing color.
        f=0 if name=="kit" else 4
        extra_old=crop(old,720,480,608,50,670)
        extra_new=crop(new,720,480,608,50,670)
        assert len(set(extra_old[i:i+4] for i in range(0,len(extra_old),4)))==1
        assert len(set(extra_new[i:i+4] for i in range(0,len(extra_new),4)))>1
        # The footer must move to the bottom with the same ink, not stretch.
        y0,y1=(435,465) if name=="kit" else (452,478)
        for f in range(frames):
            assert crop(base,480,y0,y1,0,720)==crop(new,720,y0+240,y1+240,0,720),(name,f,"footer")
    assert "rows=7" in samples["kit",720,"baseline"][1]
    assert "rows=12" in samples["kit",720,"proposal"][1]
    assert "rows=9" in samples["menu",720,"baseline"][1]
    assert "rows=16" in samples["menu",720,"proposal"][1]
    assert "page=4 count=24 rows=16" in samples["menu",720,"proposal"][1]
    assert {p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}==before
print("PASS default frames exact; square whole rows and footer pixels preserved in test-only proposal")
