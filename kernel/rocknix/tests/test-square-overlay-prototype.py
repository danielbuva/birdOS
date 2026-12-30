#!/usr/bin/env python3
"""K9: native game/quick overlay & PiP hint geometry with original host fixtures.

No running game, external media, video, plane, real input, socket or device.
The configured square contract and PiP layout changes only exist in tmp.
"""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from square_fixture import ROOT,KIT,contract,kit_source,replace_once

HERE=Path(__file__).resolve().parent
cc=shutil.which("clang")
if not cc or sys.platform!="linux":
    print("SKIP: square overlay display needs Linux and Clang")
    sys.exit(77)
probe=subprocess.run([cc,"-E","-x","c","-"],input="#include <drm/drm.h>\n",capture_output=True,text=True)
if probe.returncode:
    print("SKIP: existing native game-menu display fixture requires DRM declarations")
    sys.exit(77)


def records(path):
    data=path.read_bytes();at=0;rows=[]
    while at<len(data):
        x,y,w,h=struct.unpack_from("=iiii",data,at);at+=16
        assert 0<=x<720 and 0<=y<720 and 0<w<=720-x and 0<h<=720-y
        size=w*h*4
        assert at+size<=len(data)
        rows.append((x,y,w,h,data[at:at+size]));at+=size
    return rows


def same_shift(first,second):
    a,b=records(first),records(second)
    assert a and len(a)==len(b)
    for (x,y,w,h,pixels),(xx,yy,ww,hh,other) in zip(a,b):
        assert (x,y+120,w,h)==(xx,yy,ww,hh),(x,y,w,h,xx,yy,ww,hh)
        assert pixels==other,(first.name,x,y,w,h)
    return len(a)


with tempfile.TemporaryDirectory(prefix="bird-square-overlay-") as tmp:
    at=Path(tmp);normal,square=contract(at)
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    (at/"battery").write_text("100\n");(at/"left").write_text("125\n")
    card=at/"card";cardwords=card/"storage/bird-data/Bird/languages";cardwords.mkdir(parents=True)
    for p in words.iterdir():
        if p.is_file():shutil.copy2(p,cardwords/p.name)
    (card/"original-brightness").write_text("64\n")
    wifi=card/"sys/class/net/wlan0/operstate";wifi.parent.mkdir(parents=True);wifi.write_text("up\n")
    before={p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}
    game=(HERE/"game-menu-audit-host.c").read_text().replace(
        '#include "../../../apps/game-menu/game-menu.c"',f'#include "{ROOT/"apps/game-menu/game-menu.c"}"')
    game=replace_once(game,'#include "screen-text-audit.h"','#include "screen-text-audit.h"\n#include <assert.h>\n'
        'static FILE *raster;\n'
        'static void capture_box(struct box b){int rect[]={b.x,b.y,b.w,b.h};'
        'assert(fwrite(rect,1,sizeof(rect),raster)==sizeof(rect));'
        'for(int y=b.y;y<b.y+b.h;y++)assert(fwrite(kit_canvas()+y*KIT_W+b.x,4,b.w,raster)==(size_t)b.w);}\n')
    game=replace_once(game,"    draw();\n    check", "    draw();capture_box(box);\n    check")
    game=replace_once(game,"            draw_switcher((float)other_at,1,1);","            draw_switcher((float)other_at,1,1);capture_box(b);")
    game=replace_once(game,"int main(void){","int main(int argc,char **argv){assert(argc==2);raster=fopen(argv[1],\"wb\");assert(raster);")
    game=replace_once(game,"    return 0;\n}","    assert(!fclose(raster));return 0;\n}")
    (at/"game-fixture.c").write_text(game)
    quick=(HERE/"quick-panel-audit-host.c").read_text().replace(
        '#include "../../../tools/look/film.c"',f'#include "{ROOT/"tools/look/film.c"}"')
    quick=replace_once(quick,'#include "screen-text-audit.h"','#include "screen-text-audit.h"\n#include <assert.h>')
    quick=replace_once(quick,"    if(argc!=2)return 2;","    if(argc!=3)return 2;FILE *out=fopen(argv[2],\"wb\");assert(out);")
    quick=replace_once(quick,"                quick_draw(1);","""                memset(film_screen,0,sizeof(film_screen));
                quick_draw(1);
                int rect[]={left,top,style.width,height};
                assert(fwrite(rect,1,sizeof(rect),out)==sizeof(rect));
                for(int y=top;y<top+height;y++)
                    assert(fwrite(film_screen+((size_t)y*RG34XX_FB_WIDTH+left)*4,4,style.width,out)==(size_t)style.width);""")
    quick=replace_once(quick,"    return 0;\n}","    assert(!fclose(out));return 0;\n}")
    (at/"quick-fixture.c").write_text(quick)
    # The original wide-glyph placement uses the ordinary menu's fixed
    # footer thresholds. Reuse K1's tested geometry in a disposable launcher
    # copy; the quick panel itself needs no different row or font metrics.
    launcher=(ROOT/"launcher/bird-launcher.c").read_text()
    for old,new in (
        ("#define MENU_CONTENT_H 288", "#define MENU_CONTENT_H (288 + ((RG34XX_FB_HEIGHT - 480) / 32) * 32)"),
        ("#define MENU_FOOTER_Y 404", "#define MENU_FOOTER_Y (RG34XX_FB_HEIGHT - 76)"),
        ("#define MENU_STATUS_Y 407", "#define MENU_STATUS_Y (RG34XX_FB_HEIGHT - 73)"),
        ("#define MENU_NOTE2_Y 429", "#define MENU_NOTE2_Y (RG34XX_FB_HEIGHT - 51)"),
        ("#define MENU_HELP_Y 453", "#define MENU_HELP_Y (RG34XX_FB_HEIGHT - 27)"),
    ):
        launcher=replace_once(launcher,old,new)
    (at/"launcher-quick-square.c").write_text(launcher)
    (at/"film-quick-square.c").write_text(replace_once((ROOT/"tools/look/film.c").read_text(),
        '#include "../../launcher/bird-launcher.c"','#include "launcher-quick-square.c"'))
    (at/"quick-proto-fixture.c").write_text(replace_once(quick,
        f'#include "{ROOT/"tools/look/film.c"}"','#include "film-quick-square.c"'))
    kit,kit_proto=kit_source()
    kit_proto=replace_once(kit_proto,"#if KIT_NARROW\n/* Draw in two rows",
                          "#if KIT_NARROW || BIRD_DEVICE_FB_HEIGHT > 480U\n/* Draw in two rows")
    pip=(ROOT/"tools/pip/bird-pip-hints.h").read_text().replace('#include "../../apps/kit/bird-kit-layout.h"','#include "bird-kit-layout.h"')
    assert pip.count("#if KIT_NARROW")==2
    pip_proto=pip.replace("#if KIT_NARROW","#if KIT_NARROW || BIRD_DEVICE_FB_HEIGHT > 480U")
    pip_proto=replace_once(pip_proto,'#include <string.h>','#include <string.h>\nbool kit_hint_two_lines_gap(int,int,int,int,uint32_t,uint32_t,const char *);')
    (at/"pip-fixture.c").write_text(r'''
#include "pip-square.h"
#include <assert.h>
static struct kit_event done(int ms,void *data){(void)ms;(void)data;return (struct kit_event){KIT_QUIT,0};}
static unsigned ink(int start,int end){
    unsigned n=0;
    for(int i=start*KIT_W;i<end*KIT_W;i++)n+=kit_canvas()[i]!=0x101018;
    return n;
}
int main(int argc,char **argv){
    assert(argc==2);
    kit_open_inside(done,NULL);
    pip_hint_picture();
    FILE *out=fopen(argv[1],"wb");assert(out);
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
    assert(!fclose(out));
    unsigned actual=ink(0,KIT_H),expected=0,outside=ink(KIT_H>480&&TEST_SQUARE_PROPOSAL?54:52,KIT_H);
    for(int i=0;i<2;i++){
        kit_fill(0,0,KIT_W,KIT_H,0x101018);
        kit_hint_center(0,KIT_W,100,0xffffff,0x101018,pip_hints[i]);
        expected+=ink(90,135);
    }
    printf("%u %u %u\n",actual,expected,outside);
}
''')
    for h,head in ((480,normal),(720,square)):
        for name,source in (("game",at/"game-fixture.c"),("external",HERE/"external-game-menu-size-host.c"),("quick",at/"quick-fixture.c")):
            exe=at/f"{name}-{h}"
            common=[cc,"-std=gnu11","-O1","-w","-DKIT_TEXT_AUDIT",
                    f'-DBIRD_CONTRACT_HEADER="{head}"',"-I",KIT,"-I",HERE,"-I",ROOT/"tools/system","-I",ROOT/"tools/phone"]
            if name=="quick":
                args=["-DBIRD_MENU_TEXT_AUDIT",source,HERE/"screen-text-audit.c"]
            else:
                args=["-ffunction-sections","-fdata-sections","-Wl,--gc-sections",source,HERE/"screen-text-audit.c",KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"]
            subprocess.run([*common,*args,"-o",exe],check=True)
            if name=="quick":
                subprocess.run([cc,"-I",at,"-I",ROOT/"launcher",*common[1:],"-DBIRD_MENU_TEXT_AUDIT",
                    at/"quick-proto-fixture.c",HERE/"screen-text-audit.c","-o",at/f"quick-proposal-{h}"],check=True)
        for variant in ("baseline","proposal"):
            atkit=at/"kit-square.c";atkit.write_text(kit if variant=="baseline" else kit_proto)
            (at/"pip-square.h").write_text(pip if variant=="baseline" else pip_proto)
            subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                f'-DBIRD_CONTRACT_HEADER="{head}"',f'-DTEST_SQUARE_PROPOSAL={int(variant=="proposal")}',
                "-I",at,"-I",KIT,at/"pip-fixture.c",atkit,KIT/"qrcodegen.c","-o",at/f"pip-{h}-{variant}"],check=True)
    total_game=0
    for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
        env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style"),
            "MENU_BATTERY":str(at/"battery"),"MENU_LEFT":str(at/"left")}
        findings={}
        for h in (480,720):
            for name in ("game","external"):
                raw=at/f"{name}-{h}.raw"
                run=subprocess.run([at/f"{name}-{h}",raw],env=env,check=True,timeout=30,capture_output=True,text=True)
                if name=="game":
                    marks={}
                    for line in run.stdout.splitlines():
                        if not line.startswith("FIND "):continue
                        _,part,state,*counts=line.split();state=int(state)
                        box=cut=0
                        if part=="row":
                            if state==15 or (lang=="ru" and state in (9,10)):cut=1
                            if lang in ("zh","ja","ko") and state in (*range(7),*range(8,15)):
                                box=2 if state in (3,11) else 1
                        values=tuple(map(int,counts))
                        assert all(a<=b for a,b in zip(values,(box,0,0,0,cut))),(lang,h,line)
                        marks[part,state]=values
                    findings[h]=marks
        assert findings[480]==findings[720],lang
        total_game+=same_shift(at/"game-480.raw",at/"game-720.raw")
        a=(at/"external-480.raw").read_bytes();b=(at/"external-720.raw").read_bytes()
        assert len(a)==6*720*480*4 and len(b)==6*720*720*4
        for f in range(6):
            assert a[f*720*480*4:(f+1)*720*480*4]==b[(f*720+120)*720*4:(f*720+600)*720*4],(lang,f)
        pips={}
        for h in (480,720):
            for variant in ("baseline","proposal"):
                raw=at/"pip.raw"
                run=subprocess.run([at/f"pip-{h}-{variant}",raw],env=env,check=True,timeout=20,capture_output=True,text=True)
                data=raw.read_bytes();assert len(data)==h*720*4
                pips[h,variant]=(data,tuple(map(int,run.stdout.split())))
        assert pips[480,"baseline"]==pips[480,"proposal"],lang
        assert pips[480,"baseline"][0]==pips[720,"baseline"][0][:720*480*4],lang
        actual,expected,outside=pips[720,"proposal"][1]
        assert actual==expected and outside==0,(lang,actual,expected,outside)
    quick={}
    for h in (480,720):
        for variant in ("baseline","proposal"):
            name="quick" if variant=="baseline" else "quick-proposal"
            result=subprocess.run([at/f"{name}-{h}",card,at/f"{name}-{h}.raw"],check=True,timeout=60,capture_output=True,text=True)
            matches=[]
            for line in result.stdout.splitlines():
                if not line.startswith("FIND "):continue
                _,lang,mode,row,box,screen,overlap,glyph,cut=line.split()
                assert int(mode)==2 and tuple(map(int,(box,screen,overlap,glyph,cut)))==(0,0,1,0,0),line
                matches.append(line)
            quick[h,variant]=matches
    assert quick[480,"baseline"]==quick[480,"proposal"]==quick[720,"baseline"]==quick[720,"proposal"]
    assert records(at/"quick-480.raw")==records(at/"quick-proposal-480.raw")
    a,b=records(at/"quick-480.raw"),records(at/"quick-720.raw")
    assert a and len(a)==len(b)
    changed=0;largest=0
    for (x,y,w,h,pixels),(xx,yy,ww,hh,other) in zip(a,b):
        assert (x,y+120,w,h)==(xx,yy,ww,hh)
        # Baseline square wide glyphs choose the fixed 480px footer offsets;
        # quantify this difference without weakening the full proposal gate.
        body=(h-44)*w*4
        assert pixels[:body]==other[:body],(x,y,w,h,"quick body differs")
        if pixels[body:]!=other[body:]:
            changed+=1
            largest=max(largest,sum(pixels[i:i+4]!=other[i:i+4] for i in range(body,len(pixels),4)))
    assert changed<=60 and largest<=928
    print(f"Quick-panel baseline footer differs in {changed}/{len(a)} states, max {largest} pixels")
    total_quick=same_shift(at/"quick-480.raw",at/"quick-proposal-720.raw")
    assert {p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}==before
    print(f"PASS {total_game} game menu/switcher box pairs, 60 external menu frames, {total_quick} exact quick panel proposal box pairs, 10 PiP full-ink square hints")
